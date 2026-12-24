"""Strict local research input contracts, schema revision 1."""

import hashlib
import json
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError

from .db import ResearchError

Opaque = Annotated[str, StringConstraints(pattern=r"^id_[0-9a-f]{32}$", min_length=35, max_length=35)]
Digest = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$", min_length=64, max_length=64)]
Oid = Annotated[str, StringConstraints(pattern=r"^(?:[0-9a-f]{40}|[0-9a-f]{64})$")]
Version = Annotated[int, Field(ge=1, le=2147483647)]
Seed = Annotated[int, Field(ge=0, le=2147483647)]
Family = Literal["SG-Detection", "SG-History", "SG-Lifecycle"]
Partition = Literal["train", "validation", "test"]
Category = Literal["provider_token", "database", "password", "key_material", "generic", "other"]
COVERAGE = {
    "SG-Detection": ("positive", "negative"),
    "SG-History": ("exposed", "clean"),
    "SG-Lifecycle": ("active", "inactive"),
}
EXCLUSIONS = {"ambiguous", "excluded"}


class Contract(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", allow_inf_nan=False, hide_input_in_errors=True, protected_namespaces=())


class Registration(Contract):
    family: Family
    version: Version
    contract: Literal[1] = 1
    purpose: Literal["research", "capacity"] = "research"
    source: Literal["synthetic", "sanitized"]
    source_id: Opaque
    approval_id: Opaque | None = None
    policy_hash: Digest


class Annotation(Contract):
    reviewer_id: Opaque
    label: Literal["positive", "negative", "ambiguous", "excluded", "exposed", "clean",
                   "active", "inactive", "unknown", "blocked"]


class Feature(Contract):
    schema_version: Literal[1]
    extractor_hash: Digest
    values: dict


class History(Contract):
    commit_oid: Oid
    line: Version
    scope: Literal["head", "deleted", "branch", "tag", "reflog", "clean"]


class Lifecycle(Contract):
    issuer_group: Opaque
    expected_rotation: Literal["complete", "hold", "not_applicable"]


class Sample(Contract):
    id: Opaque
    repo_group: Opaque
    credential_id: Opaque
    credential_family: Opaque
    fixture_family: Opaque
    location_id: Opaque
    category: Category
    annotation: Annotation
    features: Feature | None = None
    history: History | None = None
    lifecycle: Lifecycle | None = None


class ModelRegistration(Contract):
    id: Opaque
    kind: Literal["logistic", "forest", "xgboost", "other"]
    artifact_hash: Digest
    split_version: Version


class Experiment(Contract):
    id: Opaque
    split_version: Version
    partition: Partition
    task: Literal["classification", "history", "validity", "rotation"]
    scanner_version: Digest
    config_hash: Digest
    model_id: Opaque | None = None
    seed: Seed
    git_commit: Oid
    git_dirty: bool


class Prediction(Contract):
    sample_id: Opaque
    decision: Literal["positive", "negative", "exposed", "clean", "active", "inactive",
                      "unknown", "blocked", "complete", "hold"]
    score: Annotated[float, Field(ge=0, le=1)] | None = None


class RunResult(Contract):
    status: Literal["complete", "failed", "timeout"]
    reason: Literal["timeout", "scanner_error", "resource_limit", "operator_abort", "invalid_output"] | None = None
    wall_ms: Annotated[float, Field(ge=0)]
    peak_bytes: Annotated[int, Field(ge=0, le=2**63 - 1)] | None = None
    predictions: list[Prediction] = Field(default_factory=list)


def parse(model, value):
    try:
        return model.model_validate(value)
    except ValidationError:
        raise ResearchError(f"Invalid {model.__name__} fields") from None


def canonical(value) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def digest(value) -> str:
    return hashlib.sha256(canonical(value).encode("utf-8")).hexdigest()
