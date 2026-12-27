"""Render the RE-04 manuscript tables from measured development evidence and fixed plans."""

import argparse
from collections import Counter
from pathlib import Path

from backend.research.corpus_conference import read_json
from backend.services.experiment_outputs import write_text_once


def table(columns, rows):
    body = ["| " + " | ".join(columns) + " |", "| " + " | ".join("---" for _ in columns) + " |"]
    body.extend("| " + " | ".join(str(value) for value in row) + " |" for row in rows)
    return "\n".join(body)


def render(ledger, freeze, lifecycle_oracle):
    detection = ledger["SG-Detection"]["expanded"]
    history = ledger["SG-History"]
    life = ledger["SG-Lifecycle"]["v3"]
    scenarios = Counter((item["scenario_family"], item["scenario_name"], item["expected_checkpoint_validity"][-1])
                        for item in lifecycle_oracle)
    parts = freeze["families"]
    sections = [
        ("A. Final development corpus characteristics", table(
            ("Dataset", "Rows in catalog", "Eligible", "Units", "Role"),
            (("SG-Detection v2", detection["rows"], detection["rows"], detection["unique_candidate_ids"],
              "Unique candidates; train and validation"),
             ("SG-History v2", history["planted"]["occurrences"] + history["labeled_public_controls"],
              history["supported"]["occurrences"] + history["labeled_public_controls"], history["repository_histories"],
              "Repository histories; separately counted occurrences"),
             ("SG-Lifecycle v3", life["records"], life["records"], ledger["SG-Lifecycle"]["v3_distinct_originals"],
              "Original credential cases; nested checkpoints")))),
        ("B. Frozen development partitions", table(
            ("Dataset", "Partition", "Rows", "Credential/control IDs", "Fixture families", "Catalog labels"),
            ((family, part, values["records"], values["credential_ids"], values["fixture_families"],
              ", ".join(f"{key} {n}" for key, n in values["labels"].items()))
             for family, frozen in parts.items() for part, values in frozen["partitions"].items()))),
        ("C. Independent evaluation custody", table(("Gate", "Status", "Evidence"),
            (("Shared development membership", "PASS", "SQLite seal and checksum"),
             ("Independent custody and oracle", "HOLD", "Named nominee; access/effective permissions unverified"),
             ("Independent evaluation", "HOLD", "Separate custodian package and future frozen artifacts required")))),
        ("D. Historical occurrence and exclusion denominators", table(("Population", "Occurrences"),
            (("Planted", history["planted"]["occurrences"]), ("Supported", history["supported"]["occurrences"]),
             ("Supported current-source", history["supported"]["current_source_occurrences"]),
             ("Supported history-only", history["supported"]["reachable_history_only_occurrences"]),
             *history["exclusions"].items(), ("Public negative controls", history["labeled_public_controls"])))),
        ("E. Lifecycle coverage", table(("Final observed state", "All cases", "Train", "Validation"),
            ((state, count, ledger["SG-Lifecycle"]["v3_by_partition"]["train"]["case_final_states"][state],
              ledger["SG-Lifecycle"]["v3_by_partition"]["validation"]["case_final_states"][state])
             for state, count in life["case_final_states"].items())) + "\n\n" + table(
                 ("Scenario", "Condition", "Final observed state", "Cases"),
                 ((*key, count) for key, count in sorted(scenarios.items())))),
        ("F. Baseline configurations", table(("Arm", "Pinned or planned comparison"),
            (("B0", "Tracked HEAD snapshot"), ("B1", "Stock Gitleaks 8.18.4"), ("B2", "Offline TruffleHog v3.90.8, availability pending"),
             ("B3", "detect-secrets 1.5.0 snapshot"), ("B4", "Frozen regex/entropy controls"),
             ("B5", "Preserved CP1 reference"), ("P1", "Improved system freeze pending")))),
        ("G. ML comparison", table(("Arm", "Proposed method"),
            (("M0", "Keep all"), ("M1", "Fixed rules"), ("M2", "Standardized logistic regression"),
             ("M3", "Random forest"), ("M4", "XGBoost")))),
        ("H. Lifecycle comparison", table(("Arm", "Proposed evidence condition"),
            (("P0", "Detect only"), ("P1", "Deletion"), ("P2", "Original inactive"), ("P3", "Inactive and linked active successor"),
             ("P4", "Cross-source, time-bounded reconciliation hypothesis")))),
        ("I. Metrics and units", table(("Endpoint", "Denominator", "Clustering unit"),
            (("Detection recall / candidate FDR", "Eligible author positives / adjudicated predictions", "Repository-source family"),
             ("History recall", "Scope-eligible placed occurrences or credential identities", "Git fixture family"),
             ("Exact validity and coverage", "Eligible state decisions / initiated authorized requests", "Issuer-scenario family"),
             ("Unsafe closure / recovery", "Applicable checkpoints / eligible recoverable cases", "Credential nested in issuer family"),
             ("Cost", "Matched fixtures and execution conditions", "Workload; repeated timings nested")))),
        ("J. Threats to validity", table(("Risk", "Control or remaining limitation"),
            (("Synthetic prevalence", "Report controlled distributions and external generalization as unverified"),
             ("Template dependence", "Connected group isolation and independent overlap check pending"),
             ("Coverage restriction", "Report unsupported and common native scope separately"),
             ("Prior exposure", "Known rehearsal remains development; separate independent custody pending"),
             ("Missing reviews", "No human agreement statistic without paired human annotations"),
             ("Large workload representativeness", "Approve workload and provisional resource limits before scoring")))),
    ]
    return ("# RE-04 paper tables A–J\n\nMeasured rows are from the local development freeze. Planned conditions carry no measured comparative outcomes. "
            "[Measured dataset ledger](dataset-reconciliation.md) · [Research protocol](experimental-protocol.md)\n\n"
            + "\n\n".join(f"## {heading}\n\n{body}" for heading, body in sections) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    write_text_once(args.output, render(read_json(args.run / "dataset-reconciliation.json"),
                                       read_json(args.run / "development-freeze.json"),
                                       read_json(args.run / "lifecycle-oracle.json")))


if __name__ == "__main__":
    main()
