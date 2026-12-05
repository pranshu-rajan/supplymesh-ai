import { apiClient } from "@/lib/api";

export interface ForecastPoint {
  forecast_date: string;
  predicted_quantity: number;
  lower_bound: number | null;
  upper_bound: number | null;
}

export interface ForecastPredictResponse {
  product_id: string;
  sku: string;
  product_name: string;
  horizon_days: number;
  model_name: string;
  model_version: string;
  history_basis: string;
  note: string;
  history: Array<{ date: string; observed_quantity: number }>;
  forecasts: ForecastPoint[];
}

export interface DelayPredictResponse {
  shipment_id: string | null;
  predicted_class: number;
  delay_probability: number;
  risk_level: string;
  top_contributing_factors: Array<{ factor: string; value: string; direction: string }>;
  recommended_mitigations: string[];
  model_name: string;
  model_display_name: string;
  model_version: string;
  predicted_at: string;
  explanation_disclaimer: string;
}

export interface ModelSummary {
  id: string;
  model_name: string;
  display_name: string;
  model_type: string;
  version: string;
  dataset_source: string;
  dataset_hash: string;
  training_date: string;
  is_active: boolean;
  validation_metrics: Record<string, unknown>;
  test_metrics: Record<string, unknown>;
}

export const mlService = {
  predictDemand: async (payload: { product_id: string; horizon_days: number }) => {
    const { data } = await apiClient.post<ForecastPredictResponse>("/forecasting/predict", payload);
    return data;
  },
  getForecastHistory: async () => {
    const { data } = await apiClient.get<
      Array<{
        id: string;
        sku: string;
        product_name: string;
        forecast_date: string;
        predicted_quantity: number;
        lower_bound: number | null;
        upper_bound: number | null;
      }>
    >("/forecasting/history");
    return data;
  },
  getForecastModelMetrics: async () => {
    const { data } = await apiClient.get<Record<string, unknown>>("/forecasting/model-metrics");
    return data;
  },
  predictDelay: async (payload: {
    shipment_id?: string;
    shipping_mode?: string;
    scheduled_shipping_days?: number;
    category_name?: string;
    customer_segment?: string;
    order_region?: string;
    market?: string;
    order_quantity?: number;
    order_value?: number;
  }) => {
    const { data } = await apiClient.post<DelayPredictResponse>("/predictions/delay", payload);
    return data;
  },
  getDelayModelMetrics: async () => {
    const { data } = await apiClient.get<Record<string, unknown>>("/predictions/model-metrics");
    return data;
  },
  listModels: async () => {
    const { data } = await apiClient.get<ModelSummary[]>("/models");
    return data;
  },
  getModelMetrics: async (modelId: string) => {
    const { data } = await apiClient.get<Record<string, unknown>>(`/models/${modelId}/metrics`);
    return data;
  },
};
