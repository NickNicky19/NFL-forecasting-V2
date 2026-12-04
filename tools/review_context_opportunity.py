"""B's deterministic check of frozen O0/O1 points and each arm's ordered Website lists."""

import argparse
from collections import Counter, defaultdict
from datetime import datetime
import gzip
import hashlib
import json
import math
from pathlib import Path
from statistics import mean

from review_native_strength_lists_2026 import signature
from review_w12_strength_selection_outcomes_v1 import finite, policy_from_code, select


def read(path):
    data = path.read_bytes()
    return json.loads(gzip.decompress(data) if path.suffix == ".gz" else data)


def file_hash(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def base_value(prop, season):
    for field in ("forecast_base", "base_used"):
        if field in prop:
            return prop[field]
    if prop.get("source") == "model" and finite(prop.get("proj")):
        return prop["proj"]
    values = prop.get("values") or []
    if prop.get("source") == "average" and len(values) >= 2 and len(values) == prop.get("n"):
        if all(v["s"] == season and finite(v.get("v")) for v in values):
            return mean(v["v"] for v in values)
    return None


def prior(prop, season, week):
    observations = defaultdict(list)
    for x in prop.get("values") or []:
        if x["s"] != season:
            continue
        if x["w"] >= week:
            raise ValueError("Non-prior history")
        if x["w"] > 0 and x.get("opp") and finite(x.get("v")):
            observations[x["w"]].append((x["opp"], x["v"]))
    return {(w, rows[0][0]): rows[0][1] for w, rows in observations.items() if len(rows) == 1}


def reconstruct(board):
    season, week = board["season"], board["week"]
    players = []
    by_defense = defaultdict(list)
    for player in board["players"]:
        if player["pos"] != "QB":
            continue
        props = {q["key"]: q for q in player["props"]}
        yards = prior(props.get("pass_yd", {}), season, week)
        attempts = prior(props.get("pass_att", {}), season, week)
        exposure = {k: (v, attempts[k]) for k, v in yards.items()
                    if k in attempts and attempts[k] >= 0 and int(attempts[k]) == attempts[k]}
        for (w, opponent), (y, a) in exposure.items():
            others = [pair for key, pair in exposure.items() if key != (w, opponent)]
            if not others or sum(o[1] for o in others) == 0:
                continue
            other_y, other_a = zip(*others)
            by_defense[opponent].append(((player["id"], w), mean(other_y), mean(other_a),
                                          sum(other_y) / sum(other_a), y, a))
        players.append((player, props, yards))
    results = {}
    for player, props, yards in players:
        q = props.get("pass_yd", {})
        control = q.get("adj")
        a, y = base_value(props.get("pass_att", {}), season), base_value(q, season)
        average = mean(yards.values()) if yards else 0
        lo, hi = (average * .5, average * 2) if average else (150.5, math.inf)
        cohort = [p for p in by_defense[player["opp"]] if lo <= p[1] <= hi]
        result = dict(control=control, point=control, base=y, attempt_base=a, peers=[list(c[0]) for c in cohort])
        if not finite(control):
            result["state"] = "UNAVAILABLE_CONTROL"
        elif not cohort or not finite(a) or a <= 0 or not finite(y) or y < 0:
            result["state"] = "CONTROL_FALLBACK"
        else:
            workload = y / a * sum(c[5] - c[2] for c in cohort) / (len(cohort) + 8)
            efficiency = a * sum(c[4] - c[5] * c[3] for c in cohort) / (
                sum(c[5] for c in cohort) + 8 * mean(c[2] for c in cohort))
            point = round(max(.75 * y, min(1.25 * y, y + workload + efficiency)), 2)
            result.update(point=point, state="NATIVE_OPPORTUNITY", workload_yards=workload, efficiency_yards=efficiency)
        results[player["game_id"], player["id"]] = result
    return results


def compare_points(expected, frozen):
    delivered = {(x["g"], x["p"]): x for x in frozen}
    if len(delivered) != len(frozen) or delivered.keys() != expected.keys():
        raise ValueError("Different QB populations")
    for key, row in expected.items():
        for field, value in row.items():
            observed = delivered[key][field]
            if type(value) is float:
                if not math.isclose(value, observed, rel_tol=1e-13, abs_tol=1e-12):
                    raise ValueError((key, field))
            elif observed != value:
                raise ValueError((key, field))


def review(report, retained, policy_file, current_board):
    if not __debug__:
        raise RuntimeError("Assertions must be enabled")
    freeze = read(report / "frozen/FREEZE.json")
    for name, digest in freeze["files"].items():
        assert file_hash(report / "frozen" / name) == digest
    policy_raw = policy_file.read_bytes()
    assert hashlib.sha1(b"blob " + str(len(policy_raw)).encode() + b"\0" + policy_raw).hexdigest() == "0d13434c55649ceb6cdaa324362a7e97b33f7421"
    policy = policy_from_code(policy_file)
    locations = {}
    for row in read(retained / "native-sources/READS.json")["files"]:
        locations[row["ref"], row["path"]] = row
    def board_at(ref):
        row = locations[ref, "output/data/week.json"]
        path = retained / "native-sources" / row["name"]
        if not path.exists():
            path = retained / row["name"]
        assert file_hash(path) == row["sha256"]
        return read(path)
    point_groups = defaultdict(list)
    for x in read(report / "frozen/points.json.gz"):
        point_groups[x["origin"]].append(x)
    lists = read(report / "frozen/lists.json.gz")
    history = read(report / "frozen/prefixes.json.gz")
    records = []
    previous = {}
    meta = {b["origin"]: b for b in freeze["boards"]}
    assert point_groups.keys() == meta.keys() == {x["origin"] for x in lists}
    for phase, batches in (("primary", lists), ("prefix", history)):
        for batch in batches:
            w, ref, at = batch["week"], batch["ref"], batch["decision_at"]
            board = board_at(ref)
            expected = reconstruct(board)
            if phase == "primary":
                assert locations[ref, "output/data/week.json"]["sha256"] == meta[batch["origin"]]["source"]["sha256"]
                compare_points(expected, point_groups[batch["origin"]])
            started = {g["id"] for g in board["games"] if g["state"] != "pre" or datetime.fromisoformat(g["kickoff"]) <= datetime.fromisoformat(at)}
            for arm in ("O0", "O1"):
                if arm == "O1":
                    for p in board["players"]:
                        if p["pos"] == "QB":
                            for q in p["props"]:
                                if q["key"] == "pass_yd":
                                    q["adj"] = expected[p["game_id"], p["id"]]["point"]
                fresh = select(board, policy, at)[0]
                for side in ("over", "under"):
                    old = previous.get((w, arm, side), []) if phase == "prefix" else []
                    locked = [x for x in old if x["game_id"] in started]
                    ordered = locked + fresh[side][:12-len(locked)]
                    ordered.sort(key=lambda x: (-abs(x["score"]), x["game_id"], x["player_id"], x["key"]))
                    emitted = batch["picks"][arm][side]
                    assert list(map(signature, ordered)) == list(map(signature, emitted)), (phase, w, ref, arm, side)
                    if phase == "prefix":
                        previous[w, arm, side] = emitted
                    records.append((phase, w, arm, side, len(emitted)))
    packet = read(report / "w13-capture/qb-shadow.json")
    assert file_hash(current_board) == packet["source"]["board_sha256"]
    compare_points(reconstruct(read(current_board)), packet["points"])
    return dict(historical_qb_rows=sum(map(len, point_groups.values())), current_qb_rows=len(packet["points"]),
                historical_states=dict(Counter(x["state"] for rows in point_groups.values() for x in rows)),
                snapshot_lists=sum(x[0] == "primary" for x in records), prefix_lists=sum(x[0] == "prefix" for x in records),
                periods=sorted(b["week"] for b in lists), covered_prefix_updates=len(history))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("report", "retained", "policy", "current_board"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    print(json.dumps(review(args.report, args.retained, args.policy, args.current_board), indent=2))
