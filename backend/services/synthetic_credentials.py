"""Owner-side credential state for the isolated capstone fixture."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from typing import Literal

Validity = Literal["active", "inactive", "unknown"]


@dataclass(frozen=True)
class CredentialStatus:
    validity: Validity
    reason: str


class SyntheticCredentialRegistry:
    """An in-process issuer that accepts only opaque fixture IDs."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        self.connection = connection
        self.connection.execute(
            """
            CREATE TABLE credential (
                id TEXT PRIMARY KEY,
                active INTEGER NOT NULL CHECK (active IN (0, 1)),
                replaces TEXT UNIQUE REFERENCES credential(id)
            )
            """
        )
        self.connection.execute("PRAGMA foreign_keys = ON")

    def seed(self, credential_id: str, *, active: bool) -> None:
        with self.connection:
            self.connection.execute(
                "INSERT INTO credential VALUES (?, ?, NULL)", (credential_id, active)
            )

    def check(self, credential_id: str, *, timeout: bool = False) -> CredentialStatus:
        """Read issuer state without presenting the detected credential."""
        try:
            if timeout:
                raise TimeoutError
            row = self.connection.execute(
                "SELECT active FROM credential WHERE id = ?", (credential_id,)
            ).fetchone()
        except TimeoutError:
            return CredentialStatus("unknown", "issuer_timeout")
        except sqlite3.Error:
            return CredentialStatus("unknown", "issuer_unavailable")
        if row is None:
            return CredentialStatus("unknown", "credential_unregistered")
        return CredentialStatus("active" if row[0] else "inactive", "issuer_record")

    def rotate(self, old_id: str, replacement_id: str) -> None:
        """Create the linked replacement and retire the old ID atomically."""
        with self.connection:
            retired = self.connection.execute(
                "UPDATE credential SET active = 0 WHERE id = ? AND active = 1 AND replaces IS NULL",
                (old_id,),
            )
            if retired.rowcount != 1:
                raise ValueError("expected_active_original")
            self.connection.execute(
                "INSERT INTO credential VALUES (?, 1, ?)", (replacement_id, old_id)
            )

    def check_rotation(self, old_id: str, replacement_id: str) -> str:
        try:
            row = self.connection.execute(
                """SELECT original.active, replacement.active, replacement.replaces
                   FROM credential AS original
                   LEFT JOIN credential AS replacement ON replacement.id = ?
                   WHERE original.id = ?""",
                (replacement_id, old_id),
            ).fetchone()
        except sqlite3.Error:
            return "issuer_unavailable"
        if row is None:
            return "credential_unregistered"
        original_active, replacement_active, replaces = row
        if original_active:
            return "original_still_active"
        if replacement_active != 1:
            return "replacement_not_confirmed_active"
        return "rotation_verified" if replaces == old_id else "replacement_not_linked"
