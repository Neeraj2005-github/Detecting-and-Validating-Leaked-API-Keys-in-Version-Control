# Reproduction

From the repository root run the local development harness and paper exporter in the existing Python environment.

    python -m backend.research.re06
    python -m scripts.re06_paper <re06-eglr-run-directory>
    python -m scripts.re06_timing
    python -m pytest -q -p no:cacheprovider --junitxml <new-verification-directory>/backend.xml

The runner verifies the frozen RE-04 catalog and v3 stream, oracle and membership SHA-256 values. It copies the catalog to a unique versioned output and registers the supplemental development cases and experiment receipt. The read path has no independent test partition. Configuration, policy, code revision, clock, seed, predicted states, detailed errors, timing, output digests and journal tips stay in that run directory. Model fitting is outside this harness. Pure EGLR, the issuer adapter and verified journaling are the integration interfaces.

Use the canonical decisions and counts for reproduction. Wall time and SQLite physical bytes vary. Lab source keys are newly provisioned and never released, so rejected-packet digests and signed journal bytes may differ while policy decisions remain identical. [Methodology](methodology.md) · [Measured evidence](evidence.json)
