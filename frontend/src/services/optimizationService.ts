import { apiClient } from "@/lib/api";

export interface Vehicle {
  id: string;
  vehicle_code: string;
  vehicle_type: string;
  capacity_kg: number;
  capacity_m3: number;
  fuel_efficiency_km_per_litre: number;
  cost_per_km: number;
  status: string;
  data_source: string;
}

export interface RouteStopPayload {
  stop_id: string;
  label: string;
  latitude: number;
  longitude: number;
  demand_kg: number;
  time_window_start_min?: number;
  time_window_end_min?: number;
}

export interface RouteMetricsSummary {
  method: string;
  solver_status: string;
  distance_source: string;
  total_distance_km: number;
  estimated_travel_time_min: number;
  estimated_fuel_litres: number;
  estimated_cost: number;
  vehicles_used: number;
  avg_vehicle_utilization_pct: number;
  unassigned_stop_ids: string[];
  routes: Array<{
    vehicle_id: string;
    vehicle_code: string;
    stops: Array<{
      stop_id: string;
      label: string;
      latitude: number;
      longitude: number;
      demand_kg: number;
      distance_from_previous_km: number;
    }>;
    route_distance_km: number;
    route_duration_min: number;
    road_geometry?: [number, number][];
    road_distance_km?: number;
    road_duration_min?: number;
    load_kg: number;
    capacity_kg: number;
    utilization_pct: number;
    estimated_cost: number;
    estimated_fuel_litres: number;
  }>;
  message: string;
}

export interface RouteOptimizeResponse {
  route_plan_id: string | null;
  warehouse_id: string;
  warehouse_name: string;
  depot_latitude: number;
  depot_longitude: number;
  baseline: RouteMetricsSummary;
  optimized: RouteMetricsSummary;
  distance_savings_pct: number;
  cost_savings_pct: number;
  distance_disclaimer: string;
}

export interface AllocationResultOut {
  method: string;
  order_splitting_allowed: boolean;
  requested_quantity: number;
  allocated_quantity: number;
  unfulfilled_quantity: number;
  estimated_total_cost: number;
  assignments: Array<{
    warehouse_id: string;
    warehouse_code: string;
    warehouse_name: string;
    allocated_quantity: number;
    distance_km: number;
    unit_cost: number;
    total_cost: number;
  }>;
  reasoning: string;
}

export interface WarehouseAllocationResponse {
  product_id: string;
  sku: string;
  product_name: string;
  greedy_baseline: AllocationResultOut;
  optimized_milp: AllocationResultOut;
  cost_savings: number;
}

export const optimizationService = {
  listVehicles: async () => {
    const { data } = await apiClient.get<Vehicle[]>("/vehicles");
    return data;
  },
  optimizeRoutes: async (payload: {
    warehouse_id: string;
    stops: RouteStopPayload[];
    use_time_windows?: boolean;
    blocked_stop_pairs?: Array<[number, number]>;
    save_plan?: boolean;
  }) => {
    const { data } = await apiClient.post<RouteOptimizeResponse>("/optimization/routes", payload);
    return data;
  },
  compareShortestPath: async (payload: {
    algorithm: "dijkstra" | "astar" | "both";
    origin: string;
    destination: string;
    nodes: Array<{ node_id: string; latitude: number; longitude: number }>;
    edges: Array<{ source: string; target: string; distance_km?: number }>;
    blocked_edges?: Array<[string, string]>;
  }) => {
    const { data } = await apiClient.post<{
      results: Array<{
        algorithm: string;
        found: boolean;
        path: string[];
        total_distance_km: number | null;
        nodes_explored: number;
        distance_source: string;
        message: string;
      }>;
    }>("/optimization/shortest-path", payload);
    return data;
  },
  allocateWarehouse: async (payload: {
    product_id: string;
    requested_quantity: number;
    dest_latitude: number;
    dest_longitude: number;
    allow_splitting: boolean;
  }) => {
    const { data } = await apiClient.post<WarehouseAllocationResponse>(
      "/optimization/warehouse-allocation",
      payload
    );
    return data;
  },
};
