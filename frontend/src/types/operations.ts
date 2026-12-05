export interface PaginatedResponse<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface Category {
  id: string;
  organization_id: string;
  name: string;
  description: string | null;
}

export interface Product {
  id: string;
  organization_id: string;
  category_id: string | null;
  category_name: string | null;
  sku: string;
  name: string;
  description: string | null;
  unit_price: string;
  unit_cost: string;
  weight_kg: string;
  volume_m3: string;
  reorder_level: number;
  is_active: boolean;
  data_source: string;
  created_at: string;
  updated_at: string;
}

export interface Warehouse {
  id: string;
  organization_id: string;
  name: string;
  warehouse_code: string;
  city: string;
  country: string;
  latitude: number;
  longitude: number;
  storage_capacity_m3: string;
  operating_status: string;
  used_volume_m3: string;
  utilization_pct: number;
  total_units_on_hand: number;
  low_stock_count: number;
  data_source: string;
  created_at: string;
}

export interface NearestWarehouse {
  warehouse_id: string;
  name: string;
  warehouse_code: string;
  city: string;
  country: string;
  latitude: number;
  longitude: number;
  distance_km: number;
  distance_method: string;
  operating_status: string;
}

export interface WarehouseStockItem {
  product_id: string;
  sku: string;
  product_name: string;
  quantity_on_hand: number;
  quantity_reserved: number;
  available_stock: number;
  reorder_level: number;
  is_low_stock: boolean;
}

export interface Supplier {
  id: string;
  organization_id: string;
  supplier_code: string;
  name: string;
  region: string;
  expected_lead_time_days: number;
  status: string;
  data_source: string;
  latest_reliability_score: number | null;
  has_sufficient_history: boolean;
  created_at: string;
  updated_at: string;
}

export interface SupplierRiskScore {
  supplier_id: string;
  supplier_name: string;
  reliability_score: number | null;
  risk_tier: string;
  has_sufficient_history: boolean;
  confidence_note: string;
  weights_used: Record<string, number>;
  breakdown: Record<string, number> | null;
  alternative_suppliers: Array<Record<string, string | number>>;
}

export interface InventoryItem {
  id: string;
  warehouse_id: string;
  warehouse_name: string;
  warehouse_code: string;
  product_id: string;
  sku: string;
  product_name: string;
  quantity_on_hand: number;
  quantity_reserved: number;
  available_stock: number;
  incoming_quantity: number;
  inventory_position: number;
  reorder_point: number;
  safety_stock: number;
  eoq: number | null;
  is_low_stock: boolean;
  is_overstock: boolean;
  projected_stockout_date: string | null;
  assumptions: Record<string, string | number>;
  updated_at: string;
}

export interface InventoryMovement {
  id: string;
  warehouse_id: string;
  product_id: string;
  sku: string | null;
  product_name: string | null;
  warehouse_name: string | null;
  movement_type: string;
  quantity: number;
  reference_type: string | null;
  created_at: string;
}

export interface ReorderRecommendation {
  warehouse_id: string;
  warehouse_name: string;
  product_id: string;
  sku: string;
  product_name: string;
  available_stock: number;
  incoming_quantity: number;
  inventory_position: number;
  reorder_point: number;
  safety_stock: number;
  eoq: number | null;
  suggested_purchase_quantity: number;
  projected_stockout_date: string | null;
  preferred_supplier_id: string | null;
  preferred_supplier_name: string | null;
  requires_manager_approval: boolean;
  assumptions: Record<string, string | number>;
}

export interface PurchaseOrderItem {
  id: string;
  product_id: string;
  sku: string;
  product_name: string;
  ordered_quantity: number;
  received_quantity: number;
  unit_cost: string;
}

export interface PurchaseOrder {
  id: string;
  supplier_id: string;
  supplier_name: string;
  warehouse_id: string;
  warehouse_name: string;
  purchase_order_number: string;
  order_date: string;
  expected_arrival_date: string | null;
  status: string;
  total_cost: string;
  currency: string;
  items: PurchaseOrderItem[];
}

export interface OrderItem {
  id: string;
  product_id: string;
  sku: string;
  product_name: string;
  quantity: number;
  unit_price: string;
  discount: string;
  line_total: string;
}

export interface Order {
  id: string;
  warehouse_id: string | null;
  warehouse_name: string | null;
  order_number: string;
  order_date: string;
  promised_delivery_date: string | null;
  status: string;
  total_amount: string;
  currency: string;
  is_stock_reserved: boolean;
  data_source: string;
  items: OrderItem[];
}

export interface ShipmentEvent {
  id: string;
  shipment_id: string;
  event_type: string;
  event_timestamp: string;
  latitude: string | null;
  longitude: string | null;
  data_source: string;
  description: string | null;
}

export interface Shipment {
  id: string;
  order_id: string;
  order_number: string | null;
  warehouse_id: string;
  warehouse_name: string | null;
  tracking_number: string;
  shipping_mode: string;
  scheduled_dispatch_date: string | null;
  actual_dispatch_date: string | null;
  estimated_delivery_date: string | null;
  actual_delivery_date: string | null;
  shipping_cost: string;
  distance_km: string | null;
  status: string;
  data_source: string;
  events: ShipmentEvent[];
}

export interface DashboardSummary {
  total_orders: number;
  total_revenue: number;
  gross_profit: number;
  active_shipments: number;
  on_time_delivery_rate: number | null;
  delayed_delivery_rate: number | null;
  at_risk_shipments: number;
  total_inventory_value: number;
  products_below_reorder_level: number;
  projected_stockouts: number;
  avg_supplier_lead_time: number | null;
  avg_shipping_cost: number | null;
  inventory_turnover: number | null;
  kpi_formulas: Record<string, string>;
  data_notes: string[];
}

export interface DashboardTrends {
  revenue_series: Array<{ period: string; revenue: number; orders_count: number }>;
  demand_series: Array<{ period: string; observed_demand: number; forecast_demand: number | null }>;
}

export interface DeliveryPerformance {
  delivery_status_breakdown: Array<{ status: string; count: number }>;
  warehouse_comparison: Array<{
    warehouse_id: string;
    warehouse_name: string;
    units_on_hand: number;
    units_reserved: number;
    inventory_value: number;
  }>;
  supplier_rankings: Array<{
    supplier_id: string;
    supplier_name: string;
    region: string;
    reliability_score: number | null;
    expected_lead_time_days: number;
  }>;
}

export interface InventoryRiskData {
  risk_distribution: Array<{ bucket: string; count: number }>;
  top_selling_products: Array<{
    product_id: string;
    sku: string;
    name: string;
    units_sold: number;
    revenue: number;
  }>;
  recent_orders: Array<{
    id: string;
    order_number: string;
    status: string;
    total_amount: number;
    order_date: string;
  }>;
  recent_alerts: Array<{
    id: string;
    title: string;
    severity: string;
    status: string;
    created_at: string;
  }>;
}

export interface CalculatedRecommendation {
  recommendation_type: string;
  priority: string;
  title: string;
  evidence: string;
  suggested_action: string;
  target_date: string | null;
}
