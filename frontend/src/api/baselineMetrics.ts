import api from './client';

export type BaselineMetrics = {
  baseline_A_gitleaks_only?: MetricSet;
  baseline_B_gitleaks_plus_ml_filter?: MetricSet;
  test_set_size: number;
  dataset_size?: number;
  split_sizes?: Record<string, number>;
  evaluation_error?: string | null;
  evaluation_valid?: boolean;
  evidence_status?: string;
  validation_warning?: string | null;
};

type MetricSet = {
  tp: number;
  fp: number;
  fn: number;
  tn: number;
  precision: number | null;
  recall: number | null;
  f1: number | null;
  false_positive_rate: number | null;
};

export async function fetchBaselineMetrics(): Promise<BaselineMetrics> {
  try {
    const { data } = await api.get('/metrics/baseline', {
      headers: { 'Cache-Control': 'no-cache' },
    });
    return data;
  } catch {
    return {
      test_set_size: 0,
      dataset_size: 0,
      evaluation_valid: false,
      evaluation_error: 'Baseline metrics are unavailable.',
    };
  }
}
