import { apiClient } from "@/lib/api";
import type { PaginatedResponse } from "@/types/operations";

export interface RiskAlertItem {
  id: string;
  alert_type: string;
  severity: string;
  entity_type: string;
  entity_id: string;
  title: string;
  description: string;
  evidence: Record<string, unknown>;
  recommendation: string;
  status: string;
  assigned_user_id: string | null;
  created_at: string;
  resolved_at: string | null;
}

export interface RecommendationItem {
  id: string;
  recommendation_type: string;
  entity_type: string;
  entity_id: string;
  priority: string;
  explanation: string;
  evidence: Record<string, unknown>;
  estimated_impact: Record<string, unknown>;
  status: string;
  approved_by: string | null;
  created_at: string;
}

export interface SimulationResult {
  id: string | null;
  scenario_name: string;
  scenario_type: string;
  parameters: Record<string, unknown>;
  baseline: Record<string, unknown>;
  results: {
    data_nature: string;
    baseline_cost: number;
    scenario_cost: number;
    estimated_cost_increase: number;
    affected_order_count: number;
    potential_stockouts: number;
    estimated_delay_impact_days: number;
    alternative_suppliers: Array<{ id: string; name: string; region: string; lead_time: number }>;
    alternative_warehouses: Array<{ id: string; code: string; name: string; city: string }>;
    recommended_actions: string[];
  };
  created_at?: string;
}

export const intelligenceService = {
  // Supplier Weights
  getSupplierWeights: async () => {
    const { data } = await apiClient.get<Record<string, number>>("/suppliers/weights");
    return data;
  },
  updateSupplierWeights: async (weights: Record<string, number>) => {
    const { data } = await apiClient.put<Record<string, number>>("/suppliers/weights", weights);
    return data;
  },

  // Risk Center
  scanRisks: async () => {
    const { data } = await apiClient.post<{ new_alerts_created: number }>("/risks/scan");
    return data;
  },
  listRisks: async (params?: Record<string, string | number | undefined>) => {
    const { data } = await apiClient.get<PaginatedResponse<RiskAlertItem>>("/risks", { params });
    return data;
  },
  getRiskSummary: async () => {
    const { data } = await apiClient.get<{
      open_by_severity: Record<string, number>;
      by_status: Record<string, number>;
    }>("/risks/summary");
    return data;
  },
  updateRiskStatus: async (alertId: string, status: string) => {
    const { data } = await apiClient.patch(`/risks/${alertId}/status`, { status });
    return data;
  },

  // Recommendations
  generateRecommendations: async () => {
    const { data } = await apiClient.post<{ created: number }>("/recommendations/generate");
    return data;
  },
  listRecommendations: async (params?: Record<string, string | number | undefined>) => {
    const { data } = await apiClient.get<PaginatedResponse<RecommendationItem>>(
      "/recommendations",
      { params }
    );
    return data;
  },
  approveRecommendation: async (id: string) => {
    const { data } = await apiClient.post<{
      id: string;
      status: string;
      draft_purchase_order: string | null;
    }>(`/recommendations/${id}/approve`);
    return data;
  },
  rejectRecommendation: async (id: string) => {
    const { data } = await apiClient.post<{ id: string; status: string }>(
      `/recommendations/${id}/reject`
    );
    return data;
  },

  // What-If Simulator
  runSimulation: async (payload: {
    scenario_name: string;
    scenario_type: string;
    parameters: Record<string, unknown>;
  }) => {
    const { data } = await apiClient.post<SimulationResult>("/simulations", payload);
    return data;
  },
  listSimulations: async () => {
    const { data } = await apiClient.get<SimulationResult[]>("/simulations");
    return data;
  },

  // Reports & Audit Logs
  fetchReportJson: async (reportType: string, params?: Record<string, string | undefined>) => {
    const { data } = await apiClient.get<{
      report_type: string;
      data_label: string;
      row_count: number;
      rows: Array<Record<string, unknown>>;
    }>(`/reports/${reportType}`, { params: { ...params, format: "json" } });
    return data;
  },
  exportReportCsv: async (reportType: string, params?: Record<string, string | undefined>) => {
    const { data } = await apiClient.get<string>(`/reports/${reportType}`, {
      params: { ...params, format: "csv" },
      responseType: "text",
    });
    return data;
  },
  listAuditLogs: async (page = 1) => {
    const { data } = await apiClient.get<
      PaginatedResponse<{
        id: string;
        action: string;
        entity_type: string;
        entity_id: string | null;
        actor_email: string | null;
        metadata: Record<string, unknown>;
        created_at: string;
      }>
    >("/audit-logs", { params: { page } });
    return data;
  },
};
