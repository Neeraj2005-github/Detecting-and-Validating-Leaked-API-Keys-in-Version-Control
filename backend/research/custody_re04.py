"""Custodian-side local boundary check and minimal public integrity receipt contract."""

import argparse
import json
import os
from pathlib import Path
import stat
from typing import Literal

from .contracts import Contract, Digest, Opaque, parse
from .db import ResearchError


class PublicCustodyReceipt(Contract):
    schema_version: Literal[1]
    release_id: Opaque
    workload_commitment: Digest
    protocol_digest: Digest
    # No paths, seeds, source rows, labels, class counts, or case-level results.
    access_attestation_id: Opaque


def check_directory_boundary(shared, private):
    shared = shared.resolve(strict=True)
    private = private.resolve(strict=True)
    if not shared.is_dir() or not private.is_dir():
        raise ResearchError("Custody boundary requires existing directories")
    if private.is_relative_to(shared) or shared.is_relative_to(private):
        raise ResearchError("Custody directory must be separate from the shared development workspace")
    status = {"separate_resolved_roots": True, "effective_access_independently_verified": False}
    if os.name == "posix":
        mode = private.stat()
        if mode.st_uid != os.geteuid() or stat.S_IMODE(mode.st_mode) & 0o077:
            raise ResearchError("Custody directory must be owned by the operator and private to its owner")
        status["owner_and_mode"] = "checked"
    else:
        status["owner_and_mode"] = "verify Windows ACL and negative access probe under a developer principal"
    return status


def verify_public_receipt(value):
    return parse(PublicCustodyReceipt, value).model_dump()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    directory = actions.add_parser("boundary")
    directory.add_argument("shared", type=Path)
    directory.add_argument("private", type=Path)
    receipt = actions.add_parser("receipt")
    receipt.add_argument("file", type=Path)
    options = parser.parse_args()
    if options.action == "boundary":
        result = check_directory_boundary(options.shared, options.private)
    else:
        receipt = verify_public_receipt(json.loads(options.file.read_text(encoding="utf-8")))
        result = {"receipt_schema_valid": True, "release_id": receipt["release_id"],
                  "identity_and_approval_verified": False}
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
