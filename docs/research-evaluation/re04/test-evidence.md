# RE-04 regression evidence

The full applicable backend run passed **218 tests** with zero failures, errors or skips in 397.72 s. Nine RE-04 cases cover frozen membership, leakage, custody and lifecycle boundaries.
[Backend log](../../../runtime/experiments/v1/re04-verification-20261227T150027417064Z-kmryajgj/backend.log) ? [JUnit](../../../runtime/experiments/v1/re04-verification-20261227T150027417064Z-kmryajgj/backend.xml) ? [Machine-readable checks](../../../runtime/experiments/v1/re04-verification-20261227T150027417064Z-kmryajgj/test-result.json)

Three exclusions preserve the no-fitting restriction.

- `tests/test_ml_filter.py::test_train_script_generates_model_and_metrics` ? Its shared fixture fits the legacy model.
- `tests/test_ml_filter.py::test_evaluate_main_generates_report_and_metrics` ? The evaluation invokes the same model-fitting fixture.
- `tests/test_phase_c_supply_chain.py::test_offline_model_training_smoke` ? The test performs direct model fitting.

The suite emitted a multipart dependency deprecation and a compatibility warning when loading the existing serialized XGBoost reference. No shared frontend functionality changed, so the frontend suite and build are outside this run.
