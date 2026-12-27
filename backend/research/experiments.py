"""Registry and immutable, sanitized evidence for research runs."""

import platform
import sqlite3

from .contracts import Experiment, ModelRegistration, RunResult, canonical, parse
from .db import ResearchError
from .ingest import dataset, utc_now
from .partition import DEVELOPMENT_ALGORITHM, require_training_ready

TASKS = {
    "classification": ("SG-Detection", "positive", "negative"),
    "history": ("SG-History", "exposed", "clean"),
    "validity": ("SG-Lifecycle", "active", "inactive"),
    "rotation": ("SG-Lifecycle", "complete", "hold"),
}


def register_model(db, family, version, value, *, authorized_development=False):
    model = parse(ModelRegistration, value)
    data, _ = require_training_ready(db, family, version, model.split_version,
                                    authorized_development=authorized_development)
    try:
        db.execute("INSERT INTO models VALUES (?,?,?,?,?)",
                   (model.id, model.kind, model.artifact_hash, data["id"], model.split_version))
    except sqlite3.IntegrityError:
        raise ResearchError("Model ID or artifact digest already registered") from None
    return model.model_dump()


def start_run(db, family, version, value):
    run = parse(Experiment, value)
    data = dataset(db, family, version)
    if data["purpose"] != "research" or TASKS[run.task][0] != family:
        raise ResearchError("Experiment task requires an eligible research dataset family")
    split = db.execute("SELECT algorithm FROM splits WHERE dataset_id=? AND version=?",
                       (data["id"], run.split_version)).fetchone()
    if split is None:
        raise ResearchError("Experiment requires a frozen split")
    if split["algorithm"] == DEVELOPMENT_ALGORITHM:
        raise ResearchError("A development freeze does not authorize experiment runs")
    if run.model_id is not None:
        if run.task != "classification":
            raise ResearchError("Registered classification models require a classification task")
        model = db.execute("SELECT * FROM models WHERE id=?", (run.model_id,)).fetchone()
        if not model or (model["dataset_id"], model["split_version"]) != (data["id"], run.split_version):
            raise ResearchError("Model registration must match the dataset and frozen split")
        require_training_ready(db, family, version, run.split_version)
    environment = canonical({"system": platform.system(), "architecture": platform.machine(),
                             "python": platform.python_version(), "sqlite": sqlite3.sqlite_version})
    try:
        db.execute("INSERT INTO runs VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", (
            run.id, data["id"], run.split_version, run.partition, run.task, run.scanner_version, run.model_id,
            run.config_hash, run.git_commit, int(run.git_dirty), run.seed, environment, utc_now(),
        ))
    except sqlite3.IntegrityError:
        raise ResearchError("Experiment identifier already registered") from None
    return evidence(db, run.id)["run"]


def finish_run(db, run_id, value):
    result = parse(RunResult, value)
    if (result.status == "complete") != (result.reason is None):
        raise ResearchError("Failed or timed-out runs require a controlled reason")
    run = db.execute("SELECT * FROM runs WHERE id=?", (run_id,)).fetchone()
    if run is None or db.execute("SELECT 1 FROM run_results WHERE run_id=?", (run_id,)).fetchone():
        raise ResearchError("Experiment is absent or already finalized")
    truth = dict(db.execute(
        """SELECT m.sample_id, CASE WHEN ?='rotation' THEN l.expected_rotation ELSE a.label END
           FROM split_members m JOIN annotations a
           ON (a.dataset_id,a.sample_id)=(m.dataset_id,m.sample_id)
           LEFT JOIN lifecycle_scenarios l ON (l.dataset_id,l.sample_id)=(m.dataset_id,m.sample_id)
           WHERE m.dataset_id=? AND m.split_version=? AND m.partition=?""",
        (run["task"], run["dataset_id"], run["split_version"], run["partition"]),
    ).fetchall())
    truth = {key: label for key, label in truth.items() if label != "not_applicable"}
    actual = {item.sample_id: item.decision for item in result.predictions}
    _, positive, negative = TASKS[run["task"]]
    allowed = {positive, negative} | ({"unknown", "blocked"} if run["task"] == "validity" else set())
    if len(actual) != len(result.predictions) or actual.keys() - truth.keys() or not set(actual.values()) <= allowed:
        raise ResearchError("Duplicate, off-partition or unsupported prediction")
    if result.status == "complete" and actual.keys() != truth.keys():
        raise ResearchError("Completed experiment must account for every eligible case")
    db.executemany("INSERT INTO predictions VALUES (?,?,?,?,?,?,?)", [
        (run_id,run["dataset_id"],run["split_version"],run["partition"],item.sample_id,item.decision,item.score)
        for item in sorted(result.predictions, key=lambda p: p.sample_id)
    ])
    if result.status == "complete":
        if run["task"] == "validity":
            known = {key for key,label in truth.items() if label in {positive,negative}}
            metrics = {
                "known_accuracy": (sum(actual[key] == truth[key] for key in known), len(known)),
                "unknown_rate": (sum(label == "unknown" for label in actual.values()), len(truth)),
                "blocked_rate": (sum(label == "blocked" for label in actual.values()), len(truth)),
            }
        else:
            tp = sum(truth[key]==positive and decision==positive for key,decision in actual.items())
            fp = sum(truth[key]==negative and decision==positive for key,decision in actual.items())
            fn = sum(truth[key]==positive and decision==negative for key,decision in actual.items())
            tn = sum(truth[key]==negative and decision==negative for key,decision in actual.items())
            metrics = {"precision": (tp,tp+fp), "recall": (tp,tp+fn), "f1": (2*tp,2*tp+fp+fn),
                       "fpr": (fp,fp+tn), "fdr": (fp,tp+fp)}
            if run["task"] == "rotation":
                metrics["unsafe_closure_rate"] = (fp, len(truth))
        db.executemany("INSERT INTO metrics(run_id,name,numerator,denominator) VALUES (?,?,?,?)",
                       [(run_id,name,*counts) for name,counts in metrics.items()])
    db.execute("INSERT INTO run_results VALUES (?,?,?,?,?,?)",
               (run_id,utc_now(),result.status,result.reason,result.wall_ms,result.peak_bytes))
    return evidence(db, run_id)


def evidence(db, run_id):
    run = db.execute(
        """SELECT r.*, d.family,d.version,i.checksum AS dataset_hash,s.digest AS split_hash,s.seed AS split_seed
           FROM runs r JOIN datasets d ON r.dataset_id=d.id JOIN imports i ON r.dataset_id=i.dataset_id
           JOIN splits s ON (r.dataset_id,r.split_version)=(s.dataset_id,s.version) WHERE r.id=?""",
        (run_id,),
    ).fetchone()
    if run is None:
        raise ResearchError("Experiment not found")
    result = db.execute("SELECT * FROM run_results WHERE run_id=?", (run_id,)).fetchone()
    return {"run": dict(run), "status": result["status"] if result else "running",
            "result": dict(result) if result else None,
            "predictions": [dict(row) for row in db.execute(
                "SELECT sample_id,decision,score FROM predictions WHERE run_id=? ORDER BY sample_id", (run_id,)
            )],
            "metrics": [dict(row) for row in db.execute(
                "SELECT name,numerator,denominator,value FROM metrics WHERE run_id=? ORDER BY name", (run_id,)
            )]}
