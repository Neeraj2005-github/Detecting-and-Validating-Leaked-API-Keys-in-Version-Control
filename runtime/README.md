# Runtime data

This directory contains local development databases and other runtime output. SQLite files are ignored by Git:

- `*.sqlite3`
- `*.sqlite`
- `*.db`

Use an explicit `DATABASE_URL` when starting the API, for example `sqlite:///./runtime/shd-local.sqlite3`. Do not place production credentials or shared persistent data here.

Experiment outputs are stored in ignored, uniquely named directories below
`runtime/experiments/v1/`. Set `SHD_EXPERIMENT_ROOT` to place that versioned
tree in a different evidence location. The packaged files in `artifacts/`
are historical snapshots. Export new CLI evidence to an unused path.
