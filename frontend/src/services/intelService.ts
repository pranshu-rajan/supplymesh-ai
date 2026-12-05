import { apiClient } from "@/lib/api";

export interface IntelCapabilities {
  groq_configured: boolean;
  groq_model: string;
  tavily_configured: boolean;
  openrouteservice_configured: boolean;
  zero_key_apis: string[];
}

export interface WeatherRisk {
  status: string;
  source: string;
  attribution: string;
  latitude: number;
  longitude: number;
  condition: string;
  temperature_c: number | null;
  wind_speed_kmh: number | null;
  wind_gusts_kmh: number | null;
  precipitation_mm: number | null;
  max_3d_precip_prob_pct: number | null;
  severity: string;
  advisory: string;
}

export interface WarehouseWeatherItem {
  warehouse_id: string;
  warehouse_code: string;
  warehouse_name: string;
  city: string;
  country: string;
  weather: WeatherRisk;
}

export interface DisruptionIntelResponse {
  status: string;
  provider: string;
  query: string;
  articles: Array<{
    title: string;
    url: string;
    source: string;
    published_at: string;
    country: string;
    snippet: string | null;
  }>;
  timeline: Array<{ date: string; volume_pct: number }>;
  error?: string | null;
}

export interface FxRatesResponse {
  status: string;
  source: string;
  base: string;
  date: string | null;
  rates: Record<string, number>;
  error?: string | null;
}

export interface GeocodeResult {
  label: string;
  city: string;
  country: string;
  latitude: number;
  longitude: number;
}

export interface CopilotAskResponse {
  answer: string;
  provider: string;
  model: string;
  grounded_sources: string[];
  citations: Array<{
    label: string;
    source_type: string;
    route?: string | null;
    url?: string | null;
  }>;
  warning: string | null;
}

export const intelService = {
  getCapabilities: async () => {
    const { data } = await apiClient.get<IntelCapabilities>("/intel/capabilities");
    return data;
  },
  getWarehousesWeather: async () => {
    const { data } = await apiClient.get<WarehouseWeatherItem[]>("/intel/warehouses-weather");
    return data;
  },
  getPointWeather: async (latitude: number, longitude: number) => {
    const { data } = await apiClient.get<WeatherRisk>("/intel/weather", {
      params: { latitude, longitude },
    });
    return data;
  },
  getDisruptions: async (query: string, useTavily = false) => {
    const { data } = await apiClient.get<DisruptionIntelResponse>("/intel/disruptions", {
      params: { query, use_tavily: useTavily },
    });
    return data;
  },
  getFxRates: async (baseCurrency?: string) => {
    const { data } = await apiClient.get<FxRatesResponse>("/intel/fx", {
      params: baseCurrency ? { base_currency: baseCurrency } : undefined,
    });
    return data;
  },
  geocode: async (q: string) => {
    const { data } = await apiClient.get<{
      status: string;
      source: string;
      results: GeocodeResult[];
    }>("/intel/geocode", { params: { q } });
    return data;
  },
  askCopilot: async (payload: {
    question: string;
    include_web_intel: boolean;
    include_weather: boolean;
    conversation_history: Array<{ role: string; content: string }>;
  }) => {
    const { data } = await apiClient.post<CopilotAskResponse>("/copilot/ask", payload);
    return data;
  },
};
