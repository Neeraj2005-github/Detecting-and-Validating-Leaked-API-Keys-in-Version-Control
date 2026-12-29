# Authorized reproduction guide

Use an authorized local repository checkout and the recorded artifacts. The reported evidence comes from the RE-08 sealed same-team synthetic run and the RE-09 analyses. Versioned data, oracles, models, configs and scoring code are referenced in the [experiment manifest](experiment-manifest.json). This academic package does not duplicate protected or unnecessary operational credentials or private files.

## Verify release and frozen evidence

From the repository root, use your configured CPython 3.12 analysis environment:

```powershell
python -m scripts.re07_release verify --commit 35f6e45c9b4b0e5493088f86aa6b535d90897d9c
python -c "from scripts.re07_measure import verify_upstream; r=verify_upstream(); assert r['total_files']==389 and not r['changes']; print(r)"
```

Confirm the RE-08 and RE-09 manifests and the final corrections commit `d618cf0` are accessible before scoring. The manifests list per-file checksums and approved versions. The final correction review replayed metrics from raw predictions and independently checked stored journal transitions without running scanners or models. For this verification, copy the reviewer script to a new writable evidence directory, keep the repository root as the working directory, and invoke the copied script. It writes a new sibling output. Its result contains the current revision, so compare metric and integrity fields if verifying from a later commit. [Original replay and preservation record](../../re09/final-review/preservation-receipt.json)

```powershell
$reviewRoot = 'runtime/experiments/v1/re09-critical-review-20261229T043625419992Z-kjcgjeg2'
New-Item -ItemType Directory -Path 'runtime/reproduction-review'
Copy-Item -LiteralPath "$reviewRoot/review_crosscheck.py" 'runtime/reproduction-review/review_crosscheck.py'
python runtime/reproduction-review/review_crosscheck.py
```

Check 56/56, 48/56 and 49/56 historical occurrence hits for P1, frozen CP1 and Gitleaks; 63/70 and 7/70 controls for P1 and Gitleaks; RF 787/896 recall versus 815/896 for rules; and L4/L3 incomplete initial accepts 0/220 and 106/220. The journal replay should preserve the 20/20 required evaluated withdrawal reopenings. Compare the paired outcome fields rather than raw timing bytes.

## Repeat controlled experiments in a fresh directory

Running new experiments is optional for publication-package verification. Use a fresh path for every stage. Keep the original sealed runs unchanged. Match the [RE-07 Windows analysis constraints](../../re07/python-workbench-win-py312.lock.txt) for workbench/analysis verification and the separate [research model constraints](../../re07/python-research-models-win-py312.lock.txt) when loading the frozen artifacts. The recorded RE-08 model environment includes NumPy 2.4.2, scikit-learn 1.8.0, XGBoost 3.4.0 and joblib 1.5.3. The analysis environment used Python 3.12.7, NumPy 1.26.4 and scikit-learn 1.5.2. The [RE-08 baseline configuration](../../re08/baseline-configurations.md) defines pinned Git, tool paths, scan scope, native support and safe flags.

```text
python -m backend.research.re08 prepare <new-run-directory>
python -m backend.research.re08 predict <new-sealed-run>
<matched-model-python> -m scripts.re08_predict_models <new-sealed-run>/candidate-inputs.json <new-sealed-run>/model-inference-config.json <pinned-model-directory> <new-sealed-run>/model-predictions.json
<matched-model-python> -m scripts.re08_predict_models <new-sealed-run>/candidate-inputs.json <new-sealed-run>/model-inference-config.json <pinned-model-directory> <new-sealed-run>/model-predictions-repeat.json
python -m backend.research.re08 summarize <new-sealed-run>
python -m scripts.re08_paper <new-sealed-run> <new-report-directory>
```

For the RE-09 supported analysis and controlled diagnostics, use its manifest and entry points. `backend.research.re09` verifies dependencies and writes a fresh run. `scripts.re09_publish` rebuilds figures in a new publication directory. See the documented optional CP1 miss probe and regression command. Do not install another model or optimize thresholds against the sealed data. [RE-08 run manifest](../../re08/reproducibility-manifest.json) · [RE-09 run manifest](../../re09/reproducibility-manifest.json)

## Rebuild the academic source

Use TeX Live with IEEEtran, pdfLaTeX, BibTeX, PSNFSS, LaTeX graphics and hyperref installed. From `conference-paper/`, run `pdflatex manuscript`, `bibtex manuscript`, `pdflatex manuscript` twice. Repeat the four commands with `final-capstone-report` from `capstone-report/`. It uses `../conference-paper/references.bib` and the adjacent vector assets. From `poster/` run `pdflatex research-poster`. Keep the TeX build logs and intermediates in scratch when reproducing.

The editable deck is a PowerPoint file with embedded text, diagram/bar shapes and speaker notes. Its companion `build-deck.mjs` takes an installed Artifact Tool module path and fresh output path. It uses the adjacent speaker notes. If the PDF module's bundled fonts are unavailable, the script exports PDF-ready 2x rendered slide PNGs, which were packaged into a 16:9 PDF for this delivery. Figure SVG, PDF, CSV and JSON copies in the conference package retain the frozen scientific source data.

## Restrictions

No real-provider calls or external benchmark data were used. The credentials and provider-like strings in frozen lab fixtures are authorized inert/synthetic research inputs. Preserve separation of issuer, workbench and catalog. A rerun of the original study requires authorized access to the retained inputs, pinned software and safe local lab configuration. It does not establish independent validation, production qualification or university approval.
