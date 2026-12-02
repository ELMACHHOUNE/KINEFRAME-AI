import axios from "axios";
import { clearSessionTokens, getAccessToken, getCsrfToken, setSessionTokens } from "./session";
import { getCookie } from "./utils";

const BASE_URL = "/api/v1";

const refreshClient = axios.create({
  baseURL: BASE_URL,
  withCredentials: true,
  timeout: 20000,
});

export const api = axios.create({
  baseURL: BASE_URL,
  withCredentials: true,
  timeout: 30000,
});

export function csrfHeader() {
  const token = getCsrfToken() || getCookie("kf_csrf");
  return token ? { "X-CSRF-Token": token } : {};
}

let refreshPromise = null;

export async function refreshSession() {
  if (!refreshPromise) {
    refreshPromise = refreshClient
      .post("/auth/refresh", null, { headers: csrfHeader() })
      .then((response) => {
        setSessionTokens(response.data);
        return response.data;
      })
      .finally(() => {
        refreshPromise = null;
      });
  }
  return refreshPromise;
}

api.interceptors.request.use((config) => {
  const token = getAccessToken();
  if (token) config.headers.Authorization = `Bearer ${token}`;
  if (!["get", "head", "options"].includes((config.method || "get").toLowerCase())) {
    Object.assign(config.headers, csrfHeader());
  }
  return config;
});

api.interceptors.response.use(
  (response) => response,
  async (error) => {
    const original = error.config;
    const status = error.response?.status;
    const url = original?.url || "";
    const isAuthEndpoint = ["/auth/login", "/auth/register", "/auth/refresh"].some((path) => url.includes(path));
    if (status === 401 && original && !original._retried && !isAuthEndpoint) {
      original._retried = true;
      try {
        await refreshSession();
        return api(original);
      } catch (refreshError) {
        clearSessionTokens();
        window.dispatchEvent(new CustomEvent("kf:session-expired"));
        return Promise.reject(refreshError);
      }
    }
    return Promise.reject(error);
  },
);

export async function fetchAssetBlob(assetId) {
  const response = await api.get(`/assets/${assetId}/download`, { responseType: "blob" });
  return response.data;
}

export async function waitForJob(jobId, timeoutMs = 120000) {
  const started = Date.now();
  while (Date.now() - started < timeoutMs) {
    const { data } = await api.get(`/jobs/${jobId}`);
    if (["completed", "failed", "cancelled"].includes(data.status)) {
      if (data.status === "failed") throw new Error(data.error || data.message || "Job failed");
      return data;
    }
    await new Promise((resolve) => setTimeout(resolve, 800));
  }
  throw new Error("Job timed out");
}

export async function downloadExport(exportId, filename) {
  const response = await api.get(`/exports/${exportId}/download`, { responseType: "blob" });
  const url = URL.createObjectURL(response.data);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename || "kineframe-export";
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 2000);
}
