"""Measure corpus coverage and propose grouped partitions without freezing them."""

from collections import Counter, defaultdict

from .contracts import COVERAGE, EXCLUSIONS, digest
from .corpus_identity import rng_for
from .db import ResearchError
from .features import FEATURE_NAMES
from .partition import GROUP_FIELDS, PARTITIONS, _components

TARGETS = dict(zip(PARTITIONS, (0.70, 0.15, 0.15), strict=True))


def distribution(rows, key):
    return dict(sorted(Counter(key(row) for row in rows).items()))


def related_counts(values):
    histogram = Counter(values)
    return {"groups": len(histogram), "non_singleton_groups": sum(n > 1 for n in histogram.values()),
            "records_in_shared_groups": sum(n for n in histogram.values() if n > 1),
            "records_beyond_first": sum(n - 1 for n in histogram.values())}


def propose(family, rows, evidence, *, enhanced=False):
    details = {item["id"]: item for item in evidence}
    if len(details) != len(rows) or set(details) != {row["id"] for row in rows}:
        raise ResearchError("Provenance must correspond one-to-one with the corpus")
    normalized = [{**row, "issuer_group": row.get("lifecycle", {}).get("issuer_group"),
                   "label": row["annotation"]["label"]} for row in rows]
    fields = GROUP_FIELDS
    if enhanced:
        fields += ("near_duplicate_group", "paired_template", "feature_signature")
        for row in normalized:
            metadata = details[row["id"]]
            row.update(near_duplicate_group=metadata["near_duplicate_group"],
                       paired_template=metadata.get("paired_template"),
                       feature_signature=digest(row["features"]["values"]) if family == "SG-Detection" else None)
    groups = _components(normalized, fields)
    eligible = sum(row["label"] not in EXCLUSIONS for row in normalized)
    required = set(COVERAGE[family])
    eligible_groups = [
        [row for row in group if row["label"] not in EXCLUSIONS] for group in groups
    ]
    eligible_groups = [group for group in eligible_groups if group]
    rng_for("partition proposal", family).shuffle(eligible_groups)
    eligible_groups.sort(key=len, reverse=True)
    counts = {part: Counter() for part in PARTITIONS}
    membership = {}
    component_counts = Counter()

    def place(part, group):
        membership.update((row["id"], part) for row in group)
        counts[part].update(row["label"] for row in group)
        component_counts[part] += 1

    mixed = [group for group in eligible_groups if required <= {row["label"] for row in group}]
    if not enhanced and len(mixed) < len(PARTITIONS):
        raise ResearchError("Too few isolated corpus components contain required classes")
    for part in PARTITIONS:
        starter_size = eligible * TARGETS[part] / 2
        if mixed:
            group = min(mixed, key=lambda current: abs(len(current) - starter_size))
            mixed.remove(group)
            eligible_groups.remove(group)
            place(part, group)
        else:
            for label in sorted(required):
                options = [group for group in eligible_groups if any(row["label"] == label for row in group)]
                if not options:
                    raise ResearchError("Too few isolated corpus components contain required classes")
                group = min(options, key=lambda current: abs(len(current) - starter_size / len(required)))
                eligible_groups.remove(group)
                place(part, group)
    for group in eligible_groups:
        def cost(part):
            target = eligible * TARGETS[part]
            current = counts[part].total()
            return (current + len(group) - target) ** 2 - (current - target) ** 2

        place(min(PARTITIONS, key=cost), group)
    joined = defaultdict(set)
    for row in normalized:
        if row["id"] in membership:
            for field in fields:
                if row[field] is not None:
                    joined[(field, row[field])].add(membership[row["id"]])
            related = details[row["id"]]["near_duplicate_group"]
            joined[("near_duplicate_group", related)].add(membership[row["id"]])
    if (len(membership) != eligible or any(len(parts) != 1 for parts in joined.values())
            or any(not required <= counts[part].keys() for part in PARTITIONS)):
        raise ResearchError("Corpus partition proposal violates coverage or grouping")
    return membership, {
        "status": "PROPOSED", "target_fractions": TARGETS, "group_leaks": 0,
        "excluded": len(rows) - eligible, "membership_digest": digest(membership),
        "partitions": {
            part: {"records": counts[part].total(), "fraction": round(counts[part].total() / eligible, 5),
                   "labels": dict(counts[part]), "components": component_counts[part]}
            for part in PARTITIONS
        },
    }


def audit_detection(rows, evidence, membership=None):
    joined = list(zip(rows, evidence, strict=True))
    observations = {
        "path": lambda x: x[1]["path"],
        "context": lambda x: x[1]["scenario_family"],
        "language": lambda x: x[1]["language"],
        "extension": lambda x: x[1]["extension"],
        "assignment_name": lambda x: x[1]["assignment_name"],
        "encoded": lambda x: str(x[1]["encoded"]),
        "prefix_bucket": lambda x: x[1]["prefix_bucket"],
    }
    feature_names = FEATURE_NAMES
    for index, name in enumerate(feature_names):
        width = (0.5, 0.1, 8, 0.1, 0.1, 0.1, 0.1, 0.1, 1, 1, 0.1, 1, 1, 8)[index]

        def feature_bucket(x, feature=name, bin_width=width):
            return str(int(x[0]["features"]["values"][feature] / bin_width) * bin_width)

        observations[name] = feature_bucket
    distributions = {}
    labels = ("positive", "negative")
    cohorts = {label: [x for x in joined if x[0]["annotation"]["label"] == label] for label in labels}
    mirror = [x for x in cohorts["negative"] if x[1]["negative_kind"] == "unissued_lookalike"]
    for name, extract in observations.items():
        counts = {label: Counter(map(extract, cohorts[label])) for label in labels}
        overlap = counts["positive"].keys() & counts["negative"].keys()
        mirrored = Counter(map(extract, mirror))
        # Aggregate rare lexical buckets to keep public summaries free of individual fragments.
        public_counts = {label: dict(sorted(count.items())) for label, count in counts.items()}
        if name == "prefix_bucket":
            public_counts = {label: {"distinct": len(count), "with_at_least_5": sum(n >= 5 for n in count.values())}
                             for label, count in counts.items()}
        distributions[name] = {
            "counts": public_counts, "bins_shared": len(overlap),
            "share_in_shared_bins": {label: round(sum(counts[label][k] for k in overlap) / len(cohorts[label]), 5)
                                     for label in labels},
            "positive_mirrored_distribution_overlap": round(sum(
                min(counts["positive"][k] / len(cohorts["positive"]), mirrored[k] / len(mirror))
                for k in counts["positive"].keys() | mirrored.keys()), 5),
        }
    if any(distributions[name]["positive_mirrored_distribution_overlap"] != 1
           for name in ("path", "language", "context", "assignment_name", "encoded", "prefix_bucket")):
        raise ResearchError("Class-conditioned detection layout or lexical prefix shortcut")
    encoded_vectors = Counter(digest(row["features"]["values"]) for row in rows)
    labels_by_vector = defaultdict(set)
    partitions_by_vector = defaultdict(set)
    for row in rows:
        vector = digest(row["features"]["values"])
        labels_by_vector[vector].add(row["annotation"]["label"])
        if membership is not None:
            partitions_by_vector[vector].add(membership[row["id"]])
    mixed = {key for key, values in labels_by_vector.items() if len(values) > 1}
    return {
        "negative_categories": distribution(cohorts["negative"], lambda x: x[1]["negative_kind"]),
        "credential_categories_by_label": {label: distribution(cohort, lambda x: x[0]["category"])
                                           for label, cohort in cohorts.items()},
        "observables": distributions,
        "feature_ranges": {
            label: {name: [min(x[0]["features"]["values"][name] for x in cohort),
                           max(x[0]["features"]["values"][name] for x in cohort)]
                    for name in feature_names}
            for label, cohort in cohorts.items()
        },
        "exact_source_value_duplicates": 0,
        "exact_feature_vectors": related_counts(digest(row["features"]["values"]) for row in rows),
        "mixed_label_exact_feature_groups": len(mixed),
        "records_in_mixed_label_exact_feature_groups": sum(encoded_vectors[key] for key in mixed),
        "exact_feature_groups_across_proposed_partitions": (
            sum(len(parts) > 1 for parts in partitions_by_vector.values()) if membership is not None else None
        ),
    }


def summarize(family, rows, evidence):
    labels = distribution(rows, lambda row: row["annotation"]["label"])
    return {
        "family": family, "total_records": len(rows), "unique_records": len({row["id"] for row in rows}),
        "exact_record_duplicates": len(rows) - len({digest(row) for row in rows}),
        "labels": labels, "usable": len(rows) - sum(labels.get(label, 0) for label in EXCLUSIONS),
        "record_category": distribution(rows, lambda row: row["category"]),
        "unique_credential_or_control_identities": len({row["credential_id"] for row in rows}),
        "repository_groups": len({row["repo_group"] for row in rows}),
        "generation_families": len({item["generation_family"] for item in evidence}),
        "records_by_scenario_family": distribution(evidence, lambda item: item["scenario_family"]),
        "related_recipe_groups": related_counts(item["near_duplicate_group"] for item in evidence),
        "row_manifest_digest": digest(rows), "provenance_digest": digest(evidence),
        "externally_independent_evaluation_units": 0,
    }
