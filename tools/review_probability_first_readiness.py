"""Session B, outcome-blind roster checks and labelled support counts. No forecasts or fits."""
import argparse
import bisect
import gzip
import hashlib
import json
import math
import time
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path


def body(path, expected=None):
    raw = path.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    if expected is not None and digest != expected:
        raise ValueError(f"Body digest differs: {path.name}")
    decoded = gzip.decompress(raw) if path.suffix == ".gz" else raw
    return json.loads(decoded), {"bytes": len(raw), "sha256": digest}


def check(value, message):
    if not value:
        raise ValueError(message)


def common(rows):
    return [r for r in rows if r["lane"] == "COMMON" and r["tier"] == "ORIGINAL_INPUT"]


def key(r):
    return (r["origin"], r["g"], r["p"], r["k"])


def supported(rows, n, games):
    return len(rows) >= n and len({r["g"] for r in rows}) >= games


def known(r):
    return r["participation"] == "played" and r["actual"] is not None


def stamp(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def review(panel_file, native, board_directory):
    panel, panel_binding = body(panel_file, "7fb3cf7c6b5ee8e693f77113acf126e9a163dd4383523e904df473d01feb9829")
    bindings = {panel_file.name: panel_binding}
    opened = {}
    for name, manifest in panel["source"].items():
        rows, binding = body(native / name, manifest["sha256"])
        check(binding["bytes"] == manifest["bytes"], "Website length mismatch")
        bindings[name] = binding
        opened[name] = common(rows)
    points = opened["points.json.gz"]
    grades = opened["graded-cases.json.gz"]
    before = {key(r): r for r in points}
    check(len(before) == len(points) == len(grades), "Nonunique forecast rows or changed denominator")
    check(len({(r["week"], r["g"], r["p"], r["k"]) for r in grades}) == len(grades), "Duplicate weekly target")
    for r in grades:
        check(all(r[k] == v for k, v in before[key(r)].items()), "Forecast-to-grade fields changed")
        check(r["state"] == "PARITY_PASS" and r["period"] == "player_game", "Unexpected input state")
        check(all(math.isfinite(r["points"][s]) for s in ("0", "0.5", "1")), "Missing center")
        check(r["actual"] is None or known(r), "Known outcome without qualified appearance")
    boards, bindings["boards.json"] = body(native / "boards.json", "a1234644954e9f788ab5487d71480e9057ff27f75772dfe8220bd1e9c8c69d9b")
    origins = {}
    for meta in common(boards):
        week = meta["week"]
        check(week not in origins, "Duplicate common weekly snapshot")
        board, binding = body(board_directory / f"board{week}", meta["source"]["sha256"])
        cutoff = stamp(meta["decision_at"])
        age = (cutoff - stamp(board["generated_at"])).total_seconds()
        check(0 <= age <= 86400 and cutoff == min(stamp(g["kickoff"]) for g in board["games"]) - timedelta(minutes=30), "Common board time mismatch")
        lookup = {(str(p["game_id"]), str(p["id"]), prop["key"]): (p, prop)
                  for p in board["players"] for prop in p.get("props", [])}
        check(len(lookup) == sum(len(p.get("props", [])) for p in board["players"]), "Duplicate source player/game/stat")
        for r in points:
            if r["week"] != week:
                continue
            player, prop = lookup[r["g"], r["p"], r["k"]]
            check(r["origin"] == meta["origin"] and r["model"] == meta["model"], "Origin or model mismatch")
            check((r["team"], r["opp"], r["pos"]) == (player["team"], player["opp"], player["pos"]), "Role mismatch")
            if r["book"] in {"dk", "sleeper"}:
                check((prop["line_from"], prop["line"]) == (r["book"], r["line"]), "Selected offer changed")
        origins[week] = dict(model=meta["model"], origin=meta["origin"], cutoff=meta["decision_at"],
                             board_age_seconds=age, quote_clock=meta["quote_clock"], persistence=meta["server_persistence"],
                             source=meta["source"], bytes=binding["bytes"], policy=meta["selection"])
    check(sorted(origins) == list(range(6, 13)), "Missing/duplicate weekly origin")
    groups = defaultdict(Counter)
    training = defaultdict(list)
    w8 = defaultdict(list)
    evaluation = defaultdict(list)
    direct = defaultdict(list)
    ratio = Counter()
    for r in grades:
        w, category, source = r["week"], r["k"], r["source"]
        c = groups[w, category]
        c["board"] += 1
        if w in (6, 7) and known(r):
            training[category, source].append(r)
        if r["book"] == "ours":
            continue
        check(r["book"] in {"dk", "sleeper"} and abs(Decimal(str(r["line"]))) % 1 == Decimal("0.5"), "Unexpected offer")
        c.update(["external_line", r["book"], r["classification"], source, "halfpoint"])
        c["known_played" if known(r) else {"played": "unknown", "unresolved": "unknown", "dnp": "dnp"}[r["participation"]]] += 1
        pair = r["other_quotes"].get("sleeper") or {}
        if pair.get("line") == r["line"] and all(isinstance(pair.get(k), (int, float)) for k in ("over", "under")):
            c["same_book_raw_pair" if r["book"] == "sleeper" else "different_book_raw_pair"] += 1
        if w == 8 and known(r):
            w8[category].append(r)
        if w in (6, 7) and known(r) and category == "rec":
            gap = (r["points"]["1"] - r["line"]) / 1.2
            direct[bisect.bisect_right([-1, -.35, .35, 1], gap)].append(r)
        if w >= 9:
            evaluation[category].append(r)
            flags = [0.4 <= r["points"][s] / r["line"] <= 2.5 for s in ("0", "0.5", "1")]
            if len(set(flags)) > 1:
                ratio[w] += 1
    total = Counter()
    for cell in panel["by_category_week"]:
        counter = groups[cell["week"], cell["category"]]
        expected = Counter({k: v for k, v in cell.items() if k not in {"week", "category"}})
        check(counter == expected, f"Category/week mismatch: {cell}")
        total.update(counter)
    check(len(groups) == len(panel["by_category_week"]) == 70 and total == Counter(panel["total"]), "Panel total mismatch")
    support = []
    banks = []
    sources = sorted({r["source"] for r in points})
    for category in sorted(evaluation):
        valid_sources = set()
        for source in sources:
            rows = training[category, source]
            ok = supported(rows, 30, 5)
            if ok:
                valid_sources.add(source)
            banks.append(dict(category=category, source=source, known=len(rows), games=len({r["g"] for r in rows}), qualifies=ok))
        cal = [r for r in w8[category] if r["source"] in valid_sources]
        wins = sum(r["actual"] > r["line"] for r in cal)
        ok = supported(cal, 40, 8) and min(wins, len(cal)-wins) >= 5
        ev = evaluation[category]
        ready = [r for r in ev if r["source"] in valid_sources]
        support.append(dict(category=category, W8_known=len(cal), games=len({r["g"] for r in cal}), overs=wins,
                            unders=len(cal)-wins, intercept_support=ok, heldout_offers=len(ev),
                            heldout_known=sum(map(known, ev)), heldout_dnp=sum(r["participation"]=="dnp" for r in ev),
                            raw_supported=len(ready), calibration_fallback_support=0 if ok else len(ready),
                            known_supported=sum(map(known, ready)), heldout_games=len({r["g"] for r in ev})))
    return dict(bindings=bindings, origins=origins, roster_input_total=dict(total), weekly=[
        dict(week=w, **dict(sum((c for (wk, _), c in groups.items() if wk == w), Counter()))) for w in origins],
        category_week_cells_reconciled=len(groups), training_support_per_strength=banks,
        W8_support_and_W9_12_eligibility_per_strength=support, W6_7_direct_rec_bin_support=[
            dict(bin=i, n=len(direct[i]), games=len({r["g"] for r in direct[i]}), qualifies=supported(direct[i], 10, 3))
            for i in range(5)], W9_12_ratio_gate_disagreements_before_other_filters=dict(ratio),
        external_unknown_substates=dict(Counter(r["participation"] for r in grades if r["book"] != "ours" and not known(r) and r["participation"] != "dnp")),
        outcome_version_counts=dict(Counter(r["outcome_source"] for r in grades)),
        unique_players_eval=len({r["p"] for rows in evaluation.values() for r in rows}),
        distinct_player_games_eval=len({(r["p"], r["g"]) for rows in evaluation.values() for r in rows}),
        distinct_games_eval=len({r["g"] for rows in evaluation.values() for r in rows}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("panel", "native", "boards", "result"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    cpu, wall = time.process_time(), time.perf_counter()
    result = review(args.panel, args.native, args.boards)
    result["worker_seconds_before_output_write"] = {"cpu": time.process_time()-cpu, "wall": time.perf_counter()-wall}
    args.result.write_text(json.dumps(result, indent=2) + "\n")
