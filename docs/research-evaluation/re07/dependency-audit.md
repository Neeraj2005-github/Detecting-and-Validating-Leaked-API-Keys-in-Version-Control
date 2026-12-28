# Dependency security audit

The Windows development environment was audited with pip-audit 2.10.1, pip check, npm 11.6.0 and both npm lockfiles. Git and Gitleaks versions are recorded with the environment. The first registry attempt from the restricted context was blocked. The approved network-capable re-run received advisories from PyPI and npm.

| Python distribution | Installed version | Advisory records | Distinct IDs | Published fixed version used for follow-up |
|---|---:|---:|---:|---|
| certifi | 2026.7.22 | 2 | 1 | 2026.10.19, following the supplier's bundled CA guidance |
| filelock | 4.2.4 | 30 | 30 | 4.3.0, for development environment tooling |
| Pillow | 12.3.0 | 43 | 43 | 13.0.0 |
| pip | 24.2 | 12 | 6 | 26.2 for build tooling |
| urllib3 | 2.7.0 | 3 | 3 | 2.8.0 |

The reported total is 90 advisory records with 83 distinct IDs across five installed distributions. The pip-audit output does not supply a normalized severity field. Use the advisory IDs in the raw report for individual severity adjudication. The package manager and the `virtualenv` locking dependency are environment tools. The loopback workbench's credential assessment uses in-process SQLite without provider traffic. Python plotting and legacy features have wider dependency surfaces and need the same release review. The root npm audit reported one high-severity transitive DOMPurify package through jsPDF. [Public DOMPurify advisory](https://github.com/advisories/GHSA-hrxw-jjj6-2g2j)

[Installed package inventory](../../../runtime/experiments/v1/re07-dependencies-20261228T041420345592Z-9lx2rfxv/python-packages.json) · [Approved Python advisory output](../../../runtime/experiments/v1/re07-dependency-online-20261228T043022241916Z-q2hro_vu/pip-audit.log) · [Approved npm output](../../../runtime/experiments/v1/re07-dependency-online-20261228T043022241916Z-q2hro_vu/root-npm-audit.log)
