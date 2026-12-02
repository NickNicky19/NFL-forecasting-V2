"""Verify successor grades against the prior audited native case contract and frozen O0/O1 rows."""
import argparse
from collections import Counter, defaultdict
from datetime import datetime
import json
import math
from pathlib import Path
import random
from statistics import mean

from review_context_opportunity import file_hash, read
from review_native_strength_lists_2026 import settle, signature
from review_provider_strength_2026 import canonical_grader
from review_w12_strength_selection_outcomes_v1 import policy_from_code, select


def equal(a, b):
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(equal(v, b[k]) for k, v in a.items())
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(equal(x, y) for x, y in zip(a, b))
    if type(a) in (float, int) and type(b) in (float, int):
        return math.isclose(a, b, rel_tol=1e-12, abs_tol=1e-12)
    return a == b


def decision(point, line, margin, outcome):
    if point is None:
        return ["unavailable", "unavailable"]
    gap = point - line
    if abs(gap) <= margin:
        return ["abstain", "abstain"]
    side = "over" if gap > 0 else "under"
    return [side, settle(side, line, outcome)]


def paired(rows, product):
    numerator, denominator = Counter(), Counter()
    for r in rows:
        if None in (r["O0"], r["O1"], r["actual"]):
            continue
        if product == "MAE":
            effect = abs(r["O1"] - r["actual"]) - abs(r["O0"] - r["actual"])
        else:
            if not r["decisions"]:
                continue
            a, b = (r["decisions"][arm][product][1] for arm in ("O0", "O1"))
            if not {a, b} <= {"hit", "miss"}:
                continue
            effect = int(b == "hit") - int(a == "hit")
        numerator[r["g"]] += effect
        denominator[r["g"]] += 1
    games = list(denominator)
    n = denominator.total()
    interval = None
    if len(games) > 1:
        if any(numerator.values()):
            rng = random.Random(20261202)
            draws = []
            for _ in range(1000):
                selected = rng.choices(games, k=len(games))
                draws.append(sum(numerator[g] for g in selected) / sum(denominator[g] for g in selected))
            draws.sort()
            interval = [draws[24], draws[974]]
        else:
            interval = [0, 0]
    return dict(n=n, games=len(games), delta=numerator.total()/n if n else None, interval=interval)


def review(report, retained, current_board, policy_file):
    if not __debug__:
        raise RuntimeError("Assertions must be enabled")
    grades = report / "grades"
    for name, digest in read(grades / "GRADES.json")["files"].items():
        assert file_hash(grades / name) == digest
    scorer, _ = canonical_grader(retained)
    legacy = read(retained / "native/graded-cases.json.gz")
    def key(row):
        return row["origin"], row["g"], row["p"], row["k"]
    accepted = {key(v): v for v in legacy if v["tier"] == "ORIGINAL_INPUT" and v["lane"] == "COMMON"}
    frozen = read(report / "frozen/points.json.gz")
    qbs = {(v["origin"], v["g"], v["p"], "pass_yd"): v for v in frozen}
    rows = read(grades / "case-grades.json.gz")
    origin_rows = {key(v): v for v in rows}
    assert len(rows) == len(origin_rows) and set(origin_rows) == set(accepted) | set(qbs)
    truth = {}
    for r in legacy:
        t = (r["g"], r["p"], r["k"])
        y = "dnp" if r["participation"] == "dnp" else r["actual"]
        assert truth.setdefault(t, y) == y
    for b in read(retained / "native/sequential-grades.json.gz")["batches"]:
        for sides in b["picks"].values():
            for picks in sides.values():
                for p in picks:
                    t = (p["game_id"], p["player_id"], p["key"])
                    y = "dnp" if p["result"] == "dnp" else p["actual"]
                    assert truth.setdefault(t, y) == y
    groups = defaultdict(list)
    for v in rows:
        k = key(v)
        p = accepted.get(k)
        q = qbs.get(k)
        if p:
            for field in ("week", "pos", "model", "line", "book", "classification", "participation", "actual"):
                assert v[field] == p[field]
            assert v["O0"] == p["original"]
        else:
            assert v["O0"] is None and v["O1"] is None
            bound = truth.get(k[1:])
            assert v["actual"] == (None if bound == "dnp" else bound)
            if bound is not None:
                assert v["participation"] == ("dnp" if bound == "dnp" else "played")
        assert v["O1"] == (q["point"] if q else v["O0"])
        assert v["attribution"] == (q["state"] if q else "UNCHANGED_REFERENCE")
        src = q["base_source"] if q else p["source"]
        stratum = "provider" if "provider" in src else "fallback" if "average" in src or "history" in src else "unavailable"
        assert v["base_stratum"] == stratum
        if v["book"] in ("dk", "sleeper") and type(v["line"]) in (float, int):
            for arm in ("O0", "O1"):
                for product, cut in (("strict", 0), ("margin", scorer.CATEGORIES[v["k"]]["lean"])):
                    assert v["decisions"][arm][product] == decision(v[arm], v["line"], cut, truth[k[1:]])
        else:
            assert v["decisions"] == {}
        w = v["week"]
        era = "W6-7" if w < 8 else "W8" if w == 8 else "W9-12"
        for label in (str(w), era):
            for basis in ("combined", stratum):
                groups[label, v["k"], basis].append(v)
    metrics = read(grades / "metrics.json.gz")
    assert len(groups) == len(metrics) == len({(v["period"],v["category"],v["base"]) for v in metrics})
    for v in metrics:
        group = groups[v["period"], v["category"], v["base"]]
        for arm in ("O0", "O1"):
            errors = [r[arm]-r["actual"] for r in group if r[arm] is not None and r["actual"] is not None]
            counts = Counter("missing_forecast" if r[arm] is None else "known" if r["actual"] is not None
                             else "dnp" if r["participation"] == "dnp" else "unknown" for r in group)
            signs = dict(above=sum(x>0 for x in errors), below=sum(x<0 for x in errors), exact=errors.count(0))
            d = v[arm]
            assert (d["rows"], d["games"], d["coverage"]) == (len(group), len({r["g"] for r in group}), dict(counts))
            assert d["attribution"] == ({"reference":len(group)} if arm == "O0" else dict(Counter(r["attribution"] for r in group)))
            assert equal([d["mae"],d["rmse"],d["bias"]], [mean(map(abs,errors)),math.sqrt(mean(x*x for x in errors)),mean(errors)] if errors else [None]*3)
            assert d["sign_count"] == signs and equal(d["sign_percent"],{k:100*x/len(errors) if errors else None for k,x in signs.items()})
            for product in ("strict","margin"):
                tally=defaultdict(Counter)
                for r in group:
                    if r["decisions"]:
                        side, outcome = r["decisions"][arm][product]
                        tally[side][outcome] += 1
                assert all(dict(tally[side]) == vals for side,vals in d["offers"][product].items())
        for product in ("MAE","strict","margin"):
            assert equal(paired(group,product),v["paired"][product]), (v["period"],v["category"],v["base"],product)
    sources = {row["ref"]:row for row in read(retained/"native-sources/READS.json")["files"] if row["path"]=="output/data/week.json"}
    bets = {}
    legs = 0
    for phase, fname, orig in (("board","lists-graded","lists"),("prefix","sequential-graded","prefixes")):
        fixed = read(report/f"frozen/{orig}.json.gz")
        bodies = read(grades/f"{fname}.json.gz")
        prev = {}
        for b, f in zip(bodies,fixed,strict=True):
            assert all(b[k]==v for k,v in f.items() if k!="picks")
            if phase=="prefix":
                path=retained/"native-sources"/sources[b["ref"]]["name"]
                if not path.exists(): path=retained/sources[b["ref"]]["name"]
                assert file_hash(path)==sources[b["ref"]]["sha256"]
                board=read(path)
                started={g["id"] for g in board["games"] if g["state"]!="pre" or datetime.fromisoformat(g["kickoff"])<=datetime.fromisoformat(b["decision_at"])}
                players={p["id"]:prev.get(b["week"],{}).get(p["id"],p) if p["game_id"] in started else p for p in board["players"]}
                prev[b["week"]]=players
            for arm in ("O0","O1"):
                for side in ("over","under"):
                    picks=b["picks"][arm][side]
                    for q,p in zip(picks,f["picks"][arm][side],strict=True):
                        assert all(q[k]==v for k,v in p.items())
                        t=(q["game_id"],q["player_id"],q["key"])
                        y=truth[t]
                        assert q["actual"]==(None if y=="dnp" else y)
                        bet=(*t,q["line_from"],q["line"],side)
                        settlement=settle(side,q["line"],y)
                        assert q["result"]==bets.setdefault(bet,settlement)==settlement
                        if phase=="board":
                            row=origin_rows.get((b["origin"],*t))
                            control=row["O0"] if row and (row["book"],row["line"])==(q["line_from"],q["line"]) else None
                        else:
                            prop=next((r for r in players[t[1]]["props"] if r["key"]==t[2]),{})
                            control=prop.get("adj") if (prop.get("line_from"),prop.get("line"))==(q["line_from"],q["line"]) else None
                        assert q["control_margin_same_offer"]==decision(control,q["line"],scorer.CATEGORIES[t[2]]["lean"],y)
                        legs+=1
                    ds=b["results"][arm][side]
                    assert ds["outcomes"]==dict(Counter(q["result"] for q in picks)) and ds["selected"]==len(picks)
                    assert ds["by_category"]==dict(Counter(q["key"] for q in picks))
                    identity=lambda q:(q["game_id"],q["player_id"],q["key"],q["line_from"],q["line"],side)
                    left=set(map(identity,picks));right=set(map(identity,b["picks"]["O0"][side]))
                    assert (ds["shared"],ds["replacements"])==(len(left&right),len(left-right))
                six=[q["result"] for q in b["picks"][arm]["under"][:6]]
                ticket="NO_TICKET" if len(six)<6 else "FAIL" if "miss" in six else "ALL_HIT" if six==["hit"]*6 else "INDETERMINATE"
                assert b["results"][arm]["first_six"]==dict(ordered_legs=six,ticket=ticket)
    selections=read(grades/"selections.json")
    weekly=read(grades/"lists-graded.json.gz")
    for panel in selections:
        subset=[b for b in weekly if b["week"] in panel["weeks"]]
        for arm in ("O0","O1"):
            for side in ("over","under"):
                assert panel[arm][side]==dict(Counter(q["result"] for b in subset for q in b["picks"][arm][side]))
            assert panel[arm]["tickets"]==dict(Counter(b["results"][arm]["first_six"]["ticket"] for b in subset))
        for product in ("over","under","ticket"):
            bounds=None
            if len(subset)>1:
                diffs=[]
                rng=random.Random(20261202)
                for _ in range(1000):
                    sample=rng.choices(subset,k=len(subset))
                    rates=[]
                    for arm in ("O0","O1"):
                        if product=="ticket":
                            rates.append(mean(b["results"][arm]["first_six"]["ticket"]=="ALL_HIT" for b in sample))
                        else:
                            grade=Counter(q["result"] for b in sample for q in b["picks"][arm][product])
                            rates.append(grade["hit"]/(grade["hit"]+grade["miss"]))
                    diffs.append(rates[1]-rates[0])
                diffs.sort();bounds=[diffs[24],diffs[974]]
            assert equal(panel["paired_week_intervals"][product],bounds)
    board=read(current_board)
    current=report/"w13-companions"
    for name, digest in read(current/"RECEIPT.json")["files"].items():
        assert file_hash(current/name)==digest
    packet=read(report/"w13-capture/qb-shadow.json")
    assert file_hash(current_board)==packet["source"]["board_sha256"]
    companion=read(current/"selections.json.gz")
    assert companion["point_packet_sha256"]==file_hash(report/"w13-capture/qb-shadow.json")
    current_points={(r["g"],r["p"]):r["point"] for r in packet["points"]}
    policy=policy_from_code(policy_file)
    for arm, spec in companion["arms"].items():
        b=read(current_board)
        if arm=="O1":
            for p in b["players"]:
                for q in p["props"]:
                    if q["key"]=="pass_yd" and p["pos"]=="QB":q["adj"]=current_points[p["game_id"],p["id"]]
        rebuilt=select(b,policy,companion["issued_at"])[0]
        for side in ("over","under"):
            assert list(map(signature,rebuilt[side]))==list(map(signature,spec["picks"][side]))
        assert spec["first_six_under"]==spec["picks"]["under"][:6]
    restrictions=read(report/"w13-capture/context.json.gz")["restrictions"]
    people={(p["game_id"],p["id"]):p for p in board["players"]}
    rel=read(current/"relations.json.gz")
    assert rel["context_sha256"]==file_hash(report/"w13-capture/context.json.gz")
    relations=rel["relations"]
    assert {(x["game_id"],x["target"]) for x in relations}==set(current_points)
    total=Counter()
    for x in relations:
        target=people[x["game_id"],x["target"]]
        expected={}
        for i,r in enumerate(restrictions):
            if (r["game_id"],r["team"])!=(x["game_id"],target["team"]):
                continue
            assert (r["team"],r["position"]) == (people[r["game_id"],r["player_id"]]["team"],people[r["game_id"],r["player_id"]]["pos"])
            label="own_player" if r["player_id"]==x["target"] else "teammate_quarterback" if r["position"]=="QB" else "teammate"
            expected[i]=(r["player_id"],label)
        got={a["restriction_index"]:(a["injured_player"],a["relation"]) for a in x["facts"]}
        assert len(got)==len(x["facts"]) and got==expected
        total.update(t[1] for t in got.values())
    return dict(grade_rows=len(rows),metrics_panels=len(metrics),game_cluster_records=3*len(metrics),
                weekly_cluster_records=3*len(selections),historical_ranked_leg_views=legs,distinct_statistical_bets=len(bets),
                historical_ticket_prefixes=2*(len(weekly)+len(read(grades/"sequential-graded.json.gz"))),
                current_companion_issued=companion["issued_at"],current_companion_lists=4,
                current_relationships=dict(total),late_shadow_grades=0)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("report","retained","current_board","policy"):
        parser.add_argument(name,type=Path)
    a=parser.parse_args()
    print(json.dumps(review(a.report,a.retained,a.current_board,a.policy),indent=2))
