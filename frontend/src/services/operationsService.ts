import { apiClient } from "@/lib/api";
import type {
  CalculatedRecommendation,
  Category,
  DashboardSummary,
  DashboardTrends,
  DeliveryPerformance,
  InventoryItem,
  InventoryMovement,
  InventoryRiskData,
  NearestWarehouse,
  Order,
  PaginatedResponse,
  Product,
  PurchaseOrder,
  ReorderRecommendation,
  Shipment,
  Supplier,
  SupplierRiskScore,
  Warehouse,
  WarehouseStockItem,
} from "@/types/operations";

export const operationsService = {
  // Dashboard
  getDashboardSummary: async (params: Record<string, string | undefined>) => {
    const { data } = await apiClient.get<DashboardSummary>("/dashboard/summary", { params });
    return data;
  },
  getDashboardTrends: async (params: Record<string, string | undefined>) => {
    const { data } = await apiClient.get<DashboardTrends>("/dashboard/trends", { params });
    return data;
  },
  getDeliveryPerformance: async () => {
    const { data } = await apiClient.get<DeliveryPerformance>("/dashboard/delivery-performance");
    return data;
  },
  getInventoryRisk: async () => {
    const { data } = await apiClient.get<InventoryRiskData>("/dashboard/inventory-risk");
    return data;
  },
  getDashboardRecommendations: async () => {
    const { data } = await apiClient.get<CalculatedRecommendation[]>("/dashboard/recommendations");
    return data;
  },

  // Categories & Products
  listCategories: async () => {
    const { data } = await apiClient.get<Category[]>("/categories");
    return data;
  },
  createCategory: async (payload: { name: string; description?: string }) => {
    const { data } = await apiClient.post<Category>("/categories", payload);
    return data;
  },
  listProducts: async (params: Record<string, string | number | boolean | undefined>) => {
    const { data } = await apiClient.get<PaginatedResponse<Product>>("/products", { params });
    return data;
  },
  createProduct: async (payload: {
    sku: string;
    name: string;
    category_id?: string | null;
    unit_price: number;
    unit_cost: number;
    weight_kg?: number;
    volume_m3?: number;
    reorder_level?: number;
    description?: string;
  }) => {
    const { data } = await apiClient.post<Product>("/products", payload);
    return data;
  },
  archiveProduct: async (id: string) => {
    const { data } = await apiClient.delete<Product>(`/products/${id}`);
    return data;
  },
  exportProductsCsv: async () => {
    const { data } = await apiClient.get<string>("/products/export", { responseType: "text" });
    return data;
  },
  importProductsCsv: async (file: File) => {
    const form = new FormData();
    form.append("file", file);
    const { data } = await apiClient.post("/products/import", form, {
      headers: { "Content-Type": "multipart/form-data" },
    });
    return data as {
      total_rows: number;
      processed_rows: number;
      errors: Array<{ row: number; error: string }>;
    };
  },

  // Warehouses
  listWarehouses: async () => {
    const { data } = await apiClient.get<Warehouse[]>("/warehouses");
    return data;
  },
  createWarehouse: async (payload: {
    name: string;
    warehouse_code: string;
    city: string;
    country: string;
    latitude: number;
    longitude: number;
    storage_capacity_m3: number;
  }) => {
    const { data } = await apiClient.post<Warehouse>("/warehouses", payload);
    return data;
  },
  getWarehouseInventory: async (id: string) => {
    const { data } = await apiClient.get<WarehouseStockItem[]>(`/warehouses/${id}/inventory`);
    return data;
  },
  findNearestWarehouses: async (latitude: number, longitude: number, limit = 3) => {
    const { data } = await apiClient.get<NearestWarehouse[]>("/warehouses/nearest", {
      params: { latitude, longitude, limit },
    });
    return data;
  },

  // Suppliers
  listSuppliers: async (params?: Record<string, string | number | undefined>) => {
    const { data } = await apiClient.get<PaginatedResponse<Supplier>>("/suppliers", { params });
    return data;
  },
  getSupplier: async (id: string) => {
    const { data } = await apiClient.get<Supplier>(`/suppliers/${id}`);
    return data;
  },
  getSupplierRiskScore: async (id: string) => {
    const { data } = await apiClient.get<SupplierRiskScore>(`/suppliers/${id}/risk-score`);
    return data;
  },
  createSupplier: async (payload: {
    supplier_code: string;
    name: string;
    region: string;
    expected_lead_time_days: number;
  }) => {
    const { data } = await apiClient.post<Supplier>("/suppliers", payload);
    return data;
  },

  // Inventory
  listInventory: async (params?: Record<string, string | number | boolean | undefined>) => {
    const { data } = await apiClient.get<PaginatedResponse<InventoryItem>>("/inventory", {
      params,
    });
    return data;
  },
  listMovements: async (page = 1) => {
    const { data } = await apiClient.get<PaginatedResponse<InventoryMovement>>(
      "/inventory/movements",
      { params: { page } }
    );
    return data;
  },
  getReorderRecommendations: async () => {
    const { data } = await apiClient.get<ReorderRecommendation[]>(
      "/inventory/reorder-recommendations"
    );
    return data;
  },
  receiveInventory: async (payload: {
    warehouse_id: string;
    product_id: string;
    quantity: number;
  }) => {
    const { data } = await apiClient.post("/inventory/receive", payload);
    return data;
  },
  transferInventory: async (payload: {
    source_warehouse_id: string;
    destination_warehouse_id: string;
    product_id: string;
    quantity: number;
  }) => {
    const { data } = await apiClient.post("/inventory/transfer", payload);
    return data;
  },
  adjustInventory: async (payload: {
    warehouse_id: string;
    product_id: string;
    quantity_delta: number;
    reason: string;
  }) => {
    const { data } = await apiClient.post("/inventory/adjust", payload);
    return data;
  },

  // Purchase Orders
  listPurchaseOrders: async (page = 1) => {
    const { data } = await apiClient.get<PaginatedResponse<PurchaseOrder>>("/purchase-orders", {
      params: { page },
    });
    return data;
  },
  getPurchaseOrder: async (id: string) => {
    const { data } = await apiClient.get<PurchaseOrder>(`/purchase-orders/${id}`);
    return data;
  },
  createPurchaseOrder: async (payload: {
    supplier_id: string;
    warehouse_id: string;
    purchase_order_number: string;
    items: Array<{ product_id: string; ordered_quantity: number; unit_cost: number }>;
  }) => {
    const { data } = await apiClient.post<PurchaseOrder>("/purchase-orders", payload);
    return data;
  },
  receivePurchaseOrder: async (
    poId: string,
    items: Array<{ purchase_order_item_id: string; received_quantity: number }>
  ) => {
    const { data } = await apiClient.post<PurchaseOrder>(`/purchase-orders/${poId}/receive`, {
      items,
    });
    return data;
  },

  // Orders
  listOrders: async (params?: Record<string, string | number | undefined>) => {
    const { data } = await apiClient.get<PaginatedResponse<Order>>("/orders", { params });
    return data;
  },
  getOrder: async (id: string) => {
    const { data } = await apiClient.get<Order>(`/orders/${id}`);
    return data;
  },
  createOrder: async (payload: {
    order_number: string;
    warehouse_id?: string | null;
    reserve_stock?: boolean;
    items: Array<{ product_id: string; quantity: number }>;
  }) => {
    const { data } = await apiClient.post<Order>("/orders", payload);
    return data;
  },
  allocateOrder: async (id: string, warehouse_id: string) => {
    const { data } = await apiClient.post<Order>(`/orders/${id}/allocate`, { warehouse_id });
    return data;
  },
  updateOrderStatus: async (id: string, status: string) => {
    const { data } = await apiClient.patch<Order>(`/orders/${id}/status`, { status });
    return data;
  },
  cancelOrder: async (id: string) => {
    const { data } = await apiClient.post<Order>(`/orders/${id}/cancel`);
    return data;
  },
  exportOrdersCsv: async () => {
    const { data } = await apiClient.get<string>("/orders/export", { responseType: "text" });
    return data;
  },

  // Shipments
  listShipments: async (params?: Record<string, string | number | undefined>) => {
    const { data } = await apiClient.get<PaginatedResponse<Shipment>>("/shipments", { params });
    return data;
  },
  getShipment: async (id: string) => {
    const { data } = await apiClient.get<Shipment>(`/shipments/${id}`);
    return data;
  },
  createShipment: async (payload: {
    order_id: string;
    warehouse_id: string;
    tracking_number: string;
    shipping_mode: string;
    shipping_cost: number;
  }) => {
    const { data } = await apiClient.post<Shipment>("/shipments", payload);
    return data;
  },
  updateShipmentStatus: async (id: string, status: string) => {
    const { data } = await apiClient.patch<Shipment>(`/shipments/${id}/status`, { status });
    return data;
  },
  addShipmentEvent: async (
    id: string,
    payload: { event_type: string; data_source: "user_entered" | "simulated"; description?: string }
  ) => {
    const { data } = await apiClient.post(`/shipments/${id}/events`, payload);
    return data;
  },
};
