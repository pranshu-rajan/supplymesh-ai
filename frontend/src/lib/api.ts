import axios, { type AxiosError, type InternalAxiosRequestConfig } from "axios";

const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL?.toString() || "http://localhost:8000/api/v1";

export const BACKEND_ROOT_URL = API_BASE_URL.replace(/\/api\/v1\/?$/, "");

type ColdStartListener = (waking: boolean) => void;
const listeners = new Set<ColdStartListener>();
export const coldStartEvents = {
  subscribe(fn: ColdStartListener) {
    listeners.add(fn);
    return () => {
      listeners.delete(fn);
    };
  },
  emit(waking: boolean) {
    listeners.forEach((fn) => fn(waking));
  },
};

const ACCESS_TOKEN_KEY = "supplymesh_access_token";
const REFRESH_TOKEN_KEY = "supplymesh_refresh_token";
const ORG_ID_KEY = "supplymesh_org_id";

export const tokenStorage = {
  getAccessToken: () => localStorage.getItem(ACCESS_TOKEN_KEY),
  getRefreshToken: () => localStorage.getItem(REFRESH_TOKEN_KEY),
  getOrgId: () => localStorage.getItem(ORG_ID_KEY),
  setTokens: (access: string, refresh: string) => {
    localStorage.setItem(ACCESS_TOKEN_KEY, access);
    localStorage.setItem(REFRESH_TOKEN_KEY, refresh);
  },
  setOrgId: (orgId: string | null) => {
    if (orgId) {
      localStorage.setItem(ORG_ID_KEY, orgId);
    } else {
      localStorage.removeItem(ORG_ID_KEY);
    }
  },
  clear: () => {
    localStorage.removeItem(ACCESS_TOKEN_KEY);
    localStorage.removeItem(REFRESH_TOKEN_KEY);
    localStorage.removeItem(ORG_ID_KEY);
  },
};

export const apiClient = axios.create({
  baseURL: API_BASE_URL,
  timeout: 35000,
  headers: {
    "Content-Type": "application/json",
  },
});

let activeSlowTimer: number | undefined;
let pendingRequests = 0;

function trackRequestStart() {
  pendingRequests += 1;
  if (pendingRequests === 1 && typeof window !== "undefined") {
    activeSlowTimer = window.setTimeout(() => coldStartEvents.emit(true), 3500);
  }
}

function trackRequestEnd() {
  pendingRequests = Math.max(0, pendingRequests - 1);
  if (pendingRequests === 0) {
    if (activeSlowTimer !== undefined && typeof window !== "undefined") {
      window.clearTimeout(activeSlowTimer);
    }
    coldStartEvents.emit(false);
  }
}

apiClient.interceptors.request.use((config: InternalAxiosRequestConfig) => {
  trackRequestStart();
  const token = tokenStorage.getAccessToken();
  const orgId = tokenStorage.getOrgId();
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  if (orgId) {
    config.headers["X-Organization-Id"] = orgId;
  }
  return config;
});

let refreshPromise: Promise<string | null> | null = null;

async function attemptTokenRefresh(): Promise<string | null> {
  const refresh = tokenStorage.getRefreshToken();
  if (!refresh) return null;
  try {
    const resp = await axios.post<{ access_token: string; refresh_token: string }>(
      `${API_BASE_URL}/auth/refresh`,
      { refresh_token: refresh },
      { timeout: 15000 }
    );
    tokenStorage.setTokens(resp.data.access_token, resp.data.refresh_token);
    return resp.data.access_token;
  } catch {
    tokenStorage.clear();
    return null;
  }
}

apiClient.interceptors.response.use(
  (response) => {
    trackRequestEnd();
    return response;
  },
  async (error: AxiosError) => {
    trackRequestEnd();
    const originalRequest = error.config as
      (InternalAxiosRequestConfig & { _retry?: boolean; _coldRetry?: number }) | undefined;

    // Retry transient 502/503/network cold-start errors once on idempotent GETs
    const statusCode = error.response?.status;
    if (
      originalRequest &&
      originalRequest.method?.toLowerCase() === "get" &&
      (statusCode === 502 || statusCode === 503 || !error.response) &&
      (originalRequest._coldRetry ?? 0) < 1
    ) {
      originalRequest._coldRetry = (originalRequest._coldRetry ?? 0) + 1;
      coldStartEvents.emit(true);
      await new Promise((resolve) => setTimeout(resolve, 2500));
      return apiClient(originalRequest);
    }

    if (
      error.response?.status === 401 &&
      originalRequest &&
      !originalRequest._retry &&
      !originalRequest.url?.includes("/auth/login") &&
      !originalRequest.url?.includes("/auth/refresh")
    ) {
      originalRequest._retry = true;
      if (!refreshPromise) {
        refreshPromise = attemptTokenRefresh().finally(() => {
          refreshPromise = null;
        });
      }
      const newAccess = await refreshPromise;
      if (newAccess) {
        originalRequest.headers.Authorization = `Bearer ${newAccess}`;
        return apiClient(originalRequest);
      }
    }
    return Promise.reject(error);
  }
);

export interface HealthStatus {
  status: string;
  service: string;
  environment: string;
}

export async function fetchBackendHealth(): Promise<HealthStatus> {
  const response = await axios.get<HealthStatus>(`${BACKEND_ROOT_URL}/health`, {
    timeout: 15000,
  });
  return response.data;
}

export function extractApiError(
  error: unknown,
  fallback = "An unexpected error occurred."
): string {
  if (axios.isAxiosError(error)) {
    const data = error.response?.data as
      { detail?: string; error?: { message?: string } } | undefined;
    if (typeof data?.detail === "string") return data.detail;
    if (typeof data?.error?.message === "string") return data.error.message;
  }
  return fallback;
}
