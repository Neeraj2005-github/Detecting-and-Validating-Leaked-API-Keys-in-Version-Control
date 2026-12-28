"""Reconcile de-duplicated pip-audit IDs with GitHub severity metadata."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
from importlib import metadata
import json
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from backend.services.experiment_outputs import write_json_once

EXPOSURE = {
    "certifi": "requests TLS CA bundle; external HTTPS tooling and audit; workbench issuer is local SQLite",
    "filelock": "virtualenv and python-discovery developer tooling; outside workbench request handling",
    "pillow": "matplotlib and reportlab rendering; supported research uses generated plots, not repository image decoding",
    "pip": "dependency installation and release tooling; outside serving and credential verification",
    "urllib3": "requests HTTP transport; selected workbench uses local Git and SQLite, no external issuer calls",
}


def read_audit(path):
    data = path.read_bytes()
    text = data.decode("utf-16" if data.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8-sig")
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return json.loads(next(line for line in text.splitlines() if line.startswith('{"dependencies":')))


def severity_records(packages):
    items = []
    errors = {}
    for package in packages:
        params = urlencode({"ecosystem": "pip", "affects": f"{package['name']}@{package['version']}", "per_page": 100})
        request = Request("https://api.github.com/advisories?" + params,
                          headers={"Accept": "application/vnd.github+json", "User-Agent": "SecretGuard-RE07-Dependency-Audit"})
        try:
            with urlopen(request, timeout=15) as response:
                records = json.load(response)
        except (OSError, ValueError) as error:
            errors[package["name"]] = error.code if isinstance(error, HTTPError) else type(error).__name__
            continue
        for item in records:
            items.append({"ghsa": item["ghsa_id"], "cve": item.get("cve_id"), "severity": item.get("severity"),
                          "source": item.get("html_url"), "affected_ranges": sorted({entry["vulnerable_version_range"]
                              for entry in item["vulnerabilities"] if entry["package"]["name"].lower() == package["name"]})})
    return items, errors


def osv_record(item):
    advisory_id, aliases = item
    candidates = [alias for alias in aliases if alias.startswith("GHSA-")] + [advisory_id]
    for alias in candidates:
        try:
            with urlopen("https://api.osv.dev/v1/vulns/" + alias, timeout=8) as response:
                raw = json.load(response)
        except (OSError, ValueError):
            continue
        statement = raw.get("database_specific", {}).get("severity")
        if statement:
            return {"severity": statement.lower(), "source": "https://osv.dev/vulnerability/" + alias,
                    "affected_ranges": [], "severity_vectors": raw.get("severity", [])}
        vectors = raw.get("severity", [])
        if vectors:
            try:
                from cvss import CVSS3, CVSS4
            except ImportError:
                continue

            for vector in vectors:
                score = vector.get("score", "")
                try:
                    if score.startswith("CVSS:3"):
                        severity = CVSS3(score).severities()[0]
                    elif score.startswith("CVSS:4"):
                        severity = CVSS4(score).severities()[0]
                    else:
                        continue
                    return {"severity": severity.lower(), "source": "https://osv.dev/vulnerability/" + alias,
                            "affected_ranges": [], "severity_vectors": vectors}
                except ValueError:
                    continue
    return {}


def dependency_chains():
    from packaging.requirements import Requirement

    parents = {}
    for distribution in metadata.distributions():
        for requirement in distribution.requires or ():
            dependency = Requirement(requirement)
            if dependency.marker is not None and not dependency.marker.evaluate({"extra": ""}):
                continue
            parents.setdefault(dependency.name.lower(), set()).add(distribution.metadata["Name"])
    return parents


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pip_audit", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    affected = [record for record in read_audit(args.pip_audit)["dependencies"] if record["vulns"]]
    records, errors = severity_records(affected)
    by_id = {key: record for record in records for key in (record["ghsa"], record["cve"]) if key}
    unresolved = {record["id"]: record["aliases"] for package in affected for record in package["vulns"]
                  if not any(key in by_id for key in (record["id"], *record["aliases"]))}
    with ThreadPoolExecutor(max_workers=8) as executor:
        by_id.update(zip(unresolved, executor.map(osv_record, unresolved.items()), strict=True))
    parents = dependency_chains()
    all_rows = []
    for package in affected:
        name = package["name"]
        for vuln in {record["id"]: record for record in package["vulns"]}.values():
            ids = [vuln["id"], *vuln["aliases"]]
            observed = next((by_id[item] for item in ids if item in by_id), {})
            all_rows.append({"advisory_id": vuln["id"], "affected_installed_version": package["version"], "package": name,
                "installed_dependency_parents": sorted(parents.get(name, ())), "severity": observed.get("severity", "unverified"),
                "published_affected_ranges": observed.get("affected_ranges", []), "fixed_versions": vuln["fix_versions"],
                "aliases": vuln["aliases"], "runtime_exposure": EXPOSURE.get(name, "requires package-specific review"),
                "severity_source": observed.get("source"),
                "severity_vectors": [entry["score"] for entry in observed.get("severity_vectors", [])],
                "advisory_source": f"https://osv.dev/vulnerability/{vuln['id']}"})
    args.output.mkdir(parents=True, exist_ok=True)
    write_json_once(args.output / "advisory-reconciliation.json", {"raw_records": sum(len(r["vulns"]) for r in affected),
        "distinct_installed_advisories": len(all_rows), "severity_lookup_errors": errors,
        "severity_verified": sum(row["severity"] != "unverified" for row in all_rows), "advisories": all_rows})
    with (args.output / "advisory-reconciliation.csv").open("x", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(all_rows[0]))
        writer.writeheader()
        writer.writerows({key: "; ".join(value) if isinstance(value, list) else value for key, value in row.items()}
                         for row in all_rows)


if __name__ == "__main__":
    main()
