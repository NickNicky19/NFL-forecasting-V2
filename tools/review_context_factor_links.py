"""Session B's offline check of semantic target-to-trace links on one pinned Website board."""

import argparse
from collections import Counter, defaultdict
import gzip
import hashlib
import json
import re
import statistics
import subprocess


def digest(data):
    return hashlib.sha256(data).hexdigest()


def object_digest(value):
    data = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
    return digest(data.encode())


def different_fields(expected, record):
    return [field for field in expected if field not in record or record[field] != expected[field]]


def check(repo, commit):
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise ValueError("A full immutable Git commit is required")

    def blob(path):
        return subprocess.check_output(["git", "-C", repo, "cat-file", "blob", f"{commit}:{path}"])

    board = json.loads(blob("output/data/week.json"))
    descriptor = board["history_admission"]["factor_bundle"]
    body = blob(descriptor["path"])
    decoded = gzip.decompress(body)
    for data, prefix in [(body, ""), (decoded, "raw_")]:
        if len(data) != descriptor[prefix + "bytes"] or digest(data) != descriptor[prefix + "sha256"]:
            raise ValueError("Factor bundle integrity failure")
    bundle = json.loads(decoded)
    traces = dict(zip(bundle["record_sha256"], bundle["records"], strict=True))
    if len(traces) != len(bundle["records"]) or any(object_digest(v) != k for k, v in traces.items()):
        raise ValueError("Invalid trace identity")
    seen = set()
    use_count = Counter()
    comparisons = Counter()
    mismatches = []
    numeric_twins = defaultdict(list)
    mutations = {}
    for player in board["players"]:
        for prop in player.get("props", []):
            if prop.get("mf") is None:
                continue
            key = prop["factor_binding_sha256"]
            binding = bundle["target_bindings"][key]
            if key in seen or object_digest(binding) != key:
                raise ValueError("Duplicate or unbound target")
            seen.add(key)
            history = [row["v"] for row in binding["known_history"]]
            expected = dict(category=prop["key"], opponent=player["opp"], position=player["pos"],
                            target_average=statistics.mean(history) if history else None)
            trace_id = binding["factor_trace_sha256"]
            trace = traces[trace_id]
            numeric_twins[prop["mf"], prop["mf_n"]].append(trace_id)
            use_count[trace_id] += 1
            comparisons.update(expected.keys())
            bad_binding = different_fields(dict(expected, player_id=str(player["id"]), season=board["season"]), binding)
            bad_trace = different_fields(expected, trace)
            if bad_binding or bad_trace:
                mismatches.append(dict(binding=key, target_fields=bad_binding, trace_fields=bad_trace))
            if not mutations:
                for name in expected:
                    wrong = dict(trace)
                    wrong[name] = "other"
                    if name == "target_average":
                        wrong[name] = (expected[name] or 0) + 1
                    mutations[name] = different_fields(expected, wrong) == [name]
    if seen != set(bundle["target_bindings"]):
        raise ValueError("Unaccounted target bindings")
    twin_detected = False
    for group in numeric_twins.values():
        first = traces[group[0]]
        expected = {field: first[field] for field in comparisons}
        if any(different_fields(expected, traces[other]) for other in set(group) - {group[0]}):
            twin_detected = True
            break
    return dict(website_commit=commit, targets=len(seen), unique_referenced_traces=len(use_count),
                field_comparisons=dict(comparisons), mismatches=mismatches,
                detected_single_field_mutations=mutations, detected_distinct_link_with_equal_factor_and_n=twin_detected)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo")
    parser.add_argument("commit")
    args = parser.parse_args()
    result = check(args.repo, args.commit)
    print(json.dumps(result, indent=2))
    raise SystemExit(1 if result["mismatches"] or not all(result["detected_single_field_mutations"].values()) else 0)
