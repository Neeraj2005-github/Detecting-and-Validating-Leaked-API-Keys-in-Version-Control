"""Versioned research connection and transaction boundaries."""

from contextlib import contextmanager
from pathlib import Path
import sqlite3

APP_ID = 0x53475244
SCHEMA_VERSION = 1
DEFAULT_DB = Path(__file__).resolve().parents[2] / "runtime" / "research.sqlite3"


class ResearchError(ValueError):
    """Safe validation failure suitable for operator output."""


@contextmanager
def connect(path: Path):
    path = path.resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path, isolation_level=None, timeout=30)
    db.row_factory = sqlite3.Row
    try:
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("BEGIN IMMEDIATE")
        marker = db.execute("PRAGMA application_id").fetchone()[0]
        version = db.execute("PRAGMA user_version").fetchone()[0]
        if marker == 0 and version == 0 and not db.execute("SELECT 1 FROM sqlite_schema LIMIT 1").fetchone():
            schema = Path(__file__).with_name("schema_v1.sql").read_text(encoding="ascii")
            for statement in schema.split(";"):
                if statement.strip():
                    db.execute(statement)
            for row in db.execute("SELECT name FROM sqlite_schema WHERE type='table'").fetchall():
                table = row["name"]
                for action in ("UPDATE", "DELETE"):
                    db.execute(
                        f"CREATE TRIGGER {table}_no_{action.lower()} BEFORE {action} ON {table} "
                        "BEGIN SELECT RAISE(ABORT, 'research evidence is append-only'); END"
                    )
            for table in ("repository_groups", "samples", "annotations", "feature_vectors",
                          "history_scenarios", "lifecycle_scenarios"):
                db.execute(
                    f"CREATE TRIGGER {table}_sealed BEFORE INSERT ON {table} "
                    "WHEN EXISTS(SELECT 1 FROM imports WHERE dataset_id=NEW.dataset_id) "
                    "BEGIN SELECT RAISE(ABORT, 'dataset version is sealed'); END"
                )
            for table in ("predictions", "metrics"):
                db.execute(
                    f"CREATE TRIGGER {table}_sealed BEFORE INSERT ON {table} "
                    "WHEN EXISTS(SELECT 1 FROM run_results WHERE run_id=NEW.run_id) "
                    "BEGIN SELECT RAISE(ABORT, 'experiment is finalized'); END"
                )
            db.execute(f"PRAGMA application_id={APP_ID}")
            db.execute(f"PRAGMA user_version={SCHEMA_VERSION}")
        elif marker != APP_ID or version != SCHEMA_VERSION:
            raise ResearchError("Unrecognized research database or unsupported schema version")
        yield db
        db.commit()
    except BaseException:
        db.rollback()
        raise
    finally:
        db.close()
