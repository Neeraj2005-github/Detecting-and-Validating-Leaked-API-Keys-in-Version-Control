# Metrics Report

This file is a report template for the frozen Week 3 evaluation. Run:

```powershell
pytest --cov=src --cov-report=html --cov-report=term
```

Record the resulting overall and per-secret-type precision, recall, F1, and
finite-candidate FPR here after the dataset manifest is frozen.

## False-positive measures

FDR is `FP / (TP + FP)`, the false-positive share of emitted findings.
FPR is `FP / (FP + TN)` and requires a defined negative population. Unavailable
or zero denominators are reported as undefined.

## Deferred Objectives

O3-O5 are deferred to Semester VIII and are not silently represented by this
baseline evaluation.
