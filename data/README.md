# Data

This directory is reserved for local datasets and dataset inputs that are intentionally kept separate from application code. Do not add generated evaluation output or credentials here.

The current dataset format and synthetic repository workflow are documented in `docs/eval/dataset_manifest.md` and `docs/WORKFLOW_M3_TO_M4.md`.

## Dataset sizes

- `real_repo_20_labels.csv` contains 24 labeled benchmark rows. Its repository
  names are synthetic identifiers; it is not a download of public repositories.
- `synthetic_800_labels.csv` contains 800 generated benchmark rows for
  larger-scale local experimentation. It is synthetic and must not be described
  as real-world evidence.
- `synthetic_800_frozen_test_split.json` freezes group-level test boundaries
  for the 800-row benchmark.

SecretBench is a possible external benchmark source: its README reports
97,479 manually labeled candidates from 818 public repositories, including
15,084 true secrets. It is MIT licensed, but access to its repository and file
contents requires a data-protection agreement. This project has not fetched,
vendored, or trained on those protected contents.
