"""Paired repeated RE-06 latency on identical, preconstructed development prefixes."""

from time import perf_counter_ns

import psutil

from backend.research.re06 import baselines, describe, lab_keys, observable_bundle, verify_source
from backend.services.experiment_outputs import new_run_directory, write_json_once
from backend.services.lifecycle_evidence import Policy, reconcile

CONDITIONS = ("active_exposed", "complete", "wrong_owner", "stale", "contradictory", "later_unsupported")
REPETITIONS = 25


def main():
    output = new_run_directory("re06-repeat-timing")
    print(output, flush=True)
    dataset, pinned, _, streams, oracle = verify_source(output)
    keys = lab_keys()
    policy = Policy(require_history=False)
    cases = {}
    for stream in streams:
        condition = oracle[stream["id"]]["scenario_name"]
        if condition in CONDITIONS and condition not in cases:
            incident, stamped = observable_bundle(stream, keys, policy)
            checkpoint = stream["checkpoints"][-1]
            cases[condition] = (incident, tuple(packet for n, packet in stamped if n <= checkpoint["arrival_count"]),
                                checkpoint["at"])
    if set(cases) != set(CONDITIONS):
        raise ValueError("Missing a preregistered timing condition")
    samples = []
    for condition, (incident, events, clock) in cases.items():
        baseline = lambda: baselines(incident, events)
        method = lambda: reconcile(incident, events, policy, clock, keys)
        baseline()
        method()
        for repeat in range(REPETITIONS):
            pair = (("L0-L3 shared baseline function", baseline), ("L4 pure verifier", method))
            for arm, operation in (pair if repeat % 2 == 0 else pair[::-1]):
                begin = perf_counter_ns()
                operation()
                samples.append({"condition": condition, "repeat": repeat + 1, "arm": arm,
                                "nanoseconds": perf_counter_ns() - begin})
    arms = sorted({sample["arm"] for sample in samples})
    write_json_once(output / "paired-timing.json", {"dataset_checksum": dataset["checksum"],
        "split_hash": pinned["split_hash"], "repetitions_per_conditional_pair": REPETITIONS, "samples": samples,
        "post_run_rss_bytes": psutil.Process().memory_info().rss,
        "aggregate_ns": {arm: describe([sample["nanoseconds"] for sample in samples if sample["arm"] == arm])
                         for arm in arms},
        "boundary": "warm preconstructed offline event prefix, no SQLite ingestion or issuer lookup"})


if __name__ == "__main__":
    main()
