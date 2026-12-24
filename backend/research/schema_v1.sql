CREATE TABLE datasets (
    id INTEGER PRIMARY KEY,
    family TEXT NOT NULL CHECK (family IN ('SG-Detection','SG-History','SG-Lifecycle')),
    version INTEGER NOT NULL CHECK (version > 0),
    contract INTEGER NOT NULL CHECK (contract = 1),
    purpose TEXT NOT NULL CHECK (purpose IN ('research','capacity')),
    UNIQUE (family, version)
) STRICT;
CREATE TABLE provenance (
    dataset_id INTEGER PRIMARY KEY REFERENCES datasets(id),
    source TEXT NOT NULL CHECK (source IN ('synthetic','sanitized')),
    source_id TEXT NOT NULL,
    approval_id TEXT,
    policy_hash TEXT NOT NULL CHECK (length(policy_hash) = 64),
    CHECK (source = 'synthetic' OR approval_id IS NOT NULL)
) STRICT;
CREATE TABLE imports (
    dataset_id INTEGER PRIMARY KEY REFERENCES datasets(id),
    checksum TEXT NOT NULL CHECK (length(checksum) = 64),
    sample_count INTEGER NOT NULL CHECK (sample_count > 0),
    imported_at TEXT NOT NULL
) STRICT;
CREATE TABLE repository_groups (
    dataset_id INTEGER NOT NULL REFERENCES datasets(id),
    id TEXT NOT NULL,
    PRIMARY KEY (dataset_id, id)
) STRICT;
CREATE TABLE samples (
    dataset_id INTEGER NOT NULL,
    id TEXT NOT NULL,
    repo_group TEXT NOT NULL,
    credential_id TEXT NOT NULL,
    credential_family TEXT NOT NULL,
    fixture_family TEXT NOT NULL,
    location_id TEXT NOT NULL,
    category TEXT NOT NULL,
    PRIMARY KEY (dataset_id, id),
    UNIQUE (dataset_id, repo_group, location_id),
    FOREIGN KEY (dataset_id, repo_group) REFERENCES repository_groups(dataset_id, id)
) STRICT;
CREATE INDEX samples_identity ON samples(dataset_id, credential_id);
CREATE INDEX samples_family ON samples(dataset_id, fixture_family);
CREATE TABLE annotations (
    dataset_id INTEGER NOT NULL,
    sample_id TEXT NOT NULL,
    reviewer_id TEXT NOT NULL,
    label TEXT NOT NULL CHECK (label IN ('positive','negative','ambiguous','excluded','exposed','clean','active','inactive','unknown','blocked')),
    PRIMARY KEY (dataset_id, sample_id),
    FOREIGN KEY (dataset_id, sample_id) REFERENCES samples(dataset_id, id)
) STRICT;
CREATE TABLE feature_vectors (
    dataset_id INTEGER NOT NULL,
    sample_id TEXT NOT NULL,
    schema_version INTEGER NOT NULL CHECK (schema_version = 1),
    extractor_hash TEXT NOT NULL CHECK (length(extractor_hash) = 64),
    vector TEXT NOT NULL CHECK (json_valid(vector) AND json_array_length(vector) = 14),
    PRIMARY KEY (dataset_id, sample_id),
    FOREIGN KEY (dataset_id, sample_id) REFERENCES samples(dataset_id, id)
) STRICT;
CREATE TABLE history_scenarios (
    dataset_id INTEGER NOT NULL,
    sample_id TEXT NOT NULL,
    commit_oid TEXT NOT NULL CHECK (length(commit_oid) IN (40,64)),
    line INTEGER NOT NULL CHECK (line > 0),
    scope TEXT NOT NULL CHECK (scope IN ('head','deleted','branch','tag','reflog','clean')),
    PRIMARY KEY (dataset_id, sample_id),
    FOREIGN KEY (dataset_id, sample_id) REFERENCES samples(dataset_id, id)
) STRICT;
CREATE TABLE lifecycle_scenarios (
    dataset_id INTEGER NOT NULL,
    sample_id TEXT NOT NULL,
    issuer_group TEXT NOT NULL,
    expected_rotation TEXT NOT NULL CHECK (expected_rotation IN ('complete','hold','not_applicable')),
    PRIMARY KEY (dataset_id, sample_id),
    FOREIGN KEY (dataset_id, sample_id) REFERENCES samples(dataset_id, id)
) STRICT;
CREATE TABLE splits (
    dataset_id INTEGER NOT NULL REFERENCES imports(dataset_id),
    version INTEGER NOT NULL CHECK (version > 0),
    algorithm TEXT NOT NULL,
    seed INTEGER NOT NULL CHECK (seed >= 0),
    dataset_hash TEXT NOT NULL,
    digest TEXT NOT NULL CHECK (length(digest) = 64),
    PRIMARY KEY (dataset_id, version)
) STRICT;
CREATE TABLE split_members (
    dataset_id INTEGER NOT NULL,
    split_version INTEGER NOT NULL,
    sample_id TEXT NOT NULL,
    component TEXT NOT NULL,
    partition TEXT NOT NULL CHECK (partition IN ('train','validation','test')),
    PRIMARY KEY (dataset_id, split_version, sample_id),
    UNIQUE (dataset_id, split_version, sample_id, partition),
    FOREIGN KEY (dataset_id, split_version) REFERENCES splits(dataset_id, version),
    FOREIGN KEY (dataset_id, sample_id) REFERENCES samples(dataset_id, id)
) STRICT;
CREATE INDEX split_by_partition ON split_members(dataset_id, split_version, partition);
CREATE TABLE models (
    id TEXT PRIMARY KEY NOT NULL,
    kind TEXT NOT NULL CHECK (kind IN ('logistic','forest','xgboost','other')),
    artifact_hash TEXT NOT NULL UNIQUE CHECK (length(artifact_hash) = 64),
    dataset_id INTEGER NOT NULL,
    split_version INTEGER NOT NULL,
    FOREIGN KEY (dataset_id, split_version) REFERENCES splits(dataset_id, version)
) STRICT;
CREATE TABLE runs (
    id TEXT PRIMARY KEY NOT NULL,
    dataset_id INTEGER NOT NULL,
    split_version INTEGER NOT NULL,
    partition TEXT NOT NULL CHECK (partition IN ('train','validation','test')),
    task TEXT NOT NULL CHECK (task IN ('classification','history','validity','rotation')),
    scanner_version TEXT NOT NULL CHECK (length(scanner_version) = 64),
    model_id TEXT REFERENCES models(id),
    config_hash TEXT NOT NULL CHECK (length(config_hash) = 64),
    git_commit TEXT NOT NULL,
    git_dirty INTEGER NOT NULL CHECK (git_dirty IN (0,1)),
    seed INTEGER NOT NULL CHECK (seed >= 0),
    environment TEXT NOT NULL CHECK (json_valid(environment)),
    started_at TEXT NOT NULL,
    UNIQUE (id,dataset_id,split_version,partition),
    FOREIGN KEY (dataset_id, split_version) REFERENCES splits(dataset_id, version)
) STRICT;
CREATE TABLE run_results (
    run_id TEXT PRIMARY KEY NOT NULL REFERENCES runs(id),
    finished_at TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('complete','failed','timeout')),
    reason TEXT,
    wall_ms REAL NOT NULL CHECK (wall_ms >= 0),
    peak_bytes INTEGER CHECK (peak_bytes >= 0),
    CHECK ((status = 'complete') = (reason IS NULL))
) STRICT;
CREATE TABLE predictions (
    run_id TEXT NOT NULL,
    dataset_id INTEGER NOT NULL,
    split_version INTEGER NOT NULL,
    partition TEXT NOT NULL,
    sample_id TEXT NOT NULL,
    decision TEXT NOT NULL CHECK (decision IN ('positive','negative','exposed','clean','active','inactive','unknown','blocked','complete','hold')),
    score REAL CHECK (score BETWEEN 0 AND 1),
    PRIMARY KEY (run_id, sample_id),
    FOREIGN KEY (run_id,dataset_id,split_version,partition)
        REFERENCES runs(id,dataset_id,split_version,partition),
    FOREIGN KEY (dataset_id,split_version,sample_id,partition)
        REFERENCES split_members(dataset_id,split_version,sample_id,partition)
) STRICT;
CREATE TABLE metrics (
    run_id TEXT NOT NULL REFERENCES runs(id),
    name TEXT NOT NULL,
    numerator INTEGER NOT NULL CHECK (numerator >= 0),
    denominator INTEGER NOT NULL CHECK (denominator >= numerator),
    value REAL GENERATED ALWAYS AS (1.0*numerator / NULLIF(denominator,0)) STORED,
    PRIMARY KEY (run_id, name)
) STRICT;
