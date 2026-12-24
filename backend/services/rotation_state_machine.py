"""Deterministic offline credential rotation state machine."""

from __future__ import annotations

import sqlite3
import time
from contextlib import closing
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from backend.services.artifact_store import save_cp1_artifact
from backend.services.synthetic_credentials import SyntheticCredentialRegistry

STATES = ("DETECTED", "EXPOSED_IN_HISTORY", "VALIDITY_UNKNOWN", "STILL_VALID", "ROTATED_UNVERIFIED", "VERIFIED_REVOKED")
ALLOWED_TRANSITIONS = {
    "DETECTED": {"EXPOSED_IN_HISTORY", "VALIDITY_UNKNOWN"},
    "EXPOSED_IN_HISTORY": {"VALIDITY_UNKNOWN", "STILL_VALID", "ROTATED_UNVERIFIED"},
    "VALIDITY_UNKNOWN": {"STILL_VALID", "ROTATED_UNVERIFIED"},
    "STILL_VALID": {"ROTATED_UNVERIFIED"},
    "ROTATED_UNVERIFIED": {"VERIFIED_REVOKED"},
    "VERIFIED_REVOKED": set(),
}


@dataclass
class RotationStateMachine:
    credential_id: str
    transitions: list[dict[str, Any]] = field(default_factory=list)
    state: str = "DETECTED"
    started_ns: int = field(default_factory=time.perf_counter_ns)

    def transition(self, state: str, detail: str) -> None:
        if state not in STATES:
            raise ValueError("UNKNOWN_LIFECYCLE_STATE")
        if state not in ALLOWED_TRANSITIONS[self.state]:
            raise ValueError(f"FORBIDDEN_TRANSITION:{self.state}->{state}")
        self.state = state
        self.transitions.append({"state": state, "timestamp": datetime.now(timezone.utc).isoformat(), "detail": detail})

    def _transition(self, state: str, detail: str) -> None:
        self.transition(state, detail)

    def run(self, *, force_failure: bool = False) -> dict[str, Any]:
        try:
            self.transitions.append({
                "state": "DETECTED",
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "detail": "synthetic finding accepted",
            })
            self._transition("EXPOSED_IN_HISTORY", "source removal does not remove history")
            self._transition("VALIDITY_UNKNOWN", "provider validity is not checked")
            if force_failure:
                raise RuntimeError("deterministic rotation failure requested")
            with closing(sqlite3.connect(":memory:")) as connection:
                issuer = SyntheticCredentialRegistry(connection)
                issuer.seed(self.credential_id, active=True)
                if issuer.check(self.credential_id).validity != "active":
                    raise RuntimeError("synthetic original was not confirmed active")
                self._transition("STILL_VALID", "synthetic validation reports active")
                replacement = f"{self.credential_id}:replacement"
                issuer.rotate(self.credential_id, replacement)
                self._transition("ROTATED_UNVERIFIED", "issuer created a linked replacement")
                if issuer.check_rotation(self.credential_id, replacement) != "rotation_verified":
                    raise RuntimeError("synthetic issuer did not confirm the replacement")
                self._transition("VERIFIED_REVOKED", "issuer confirmed retirement and linked replacement")
        except (sqlite3.Error, RuntimeError, ValueError) as exc:
            self.transitions.append({
                "state": self.state,
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "detail": f"verification failed: {type(exc).__name__}",
            })
        payload = {"credential_id": self.credential_id, "state": self.state, "transitions": self.transitions, "mttr_ms": (time.perf_counter_ns() - self.started_ns) / 1_000_000, "sandbox": "sqlite-in-memory-offline"}
        save_cp1_artifact("rotation_state_machine", payload, Path(__file__).resolve().parents[2] / "artifacts" / "rotation_state_machine.json")
        return payload


def rotate(credential_id: str, *, force_failure: bool = False) -> dict[str, Any]:
    return RotationStateMachine(credential_id).run(force_failure=force_failure)
