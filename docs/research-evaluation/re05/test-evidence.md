# RE-05 regression evidence

The complete backend suite passed **227 tests** with zero failures, setup errors, skips or deselections. All three previously deselected model-fitting tests ran and passed. The legacy smoke assertion now checks the artifacts produced by that invocation in its unique run directory. The backend reported one existing multipart deprecation warning.

- `test_train_script_generates_model_and_metrics`
- `test_evaluate_main_generates_report_and_metrics`
- `test_offline_model_training_smoke`

The frontend passed **three tests** and the production build succeeded with the existing chunk-size warning. The build output went to an isolated verification directory.

[Backend log](../../../runtime/experiments/v1/re05-backend-final-20261227T154310858041Z-j43x85q4/backend.log) ? [JUnit evidence](../../../runtime/experiments/v1/re05-backend-final-20261227T154310858041Z-j43x85q4/backend.xml) ? [Frontend tests](../../../runtime/experiments/v1/re05-verification-20261227T152801286628Z-8t0oo31w/frontend.log) ? [Production build](../../../runtime/experiments/v1/re05-verification-20261227T152801286628Z-8t0oo31w/frontend-build.log)
