import axios from "axios";

export const api = axios.create({
  baseURL: import.meta.env.VITE_API_URL || "",
  timeout: 20000,
});

api.interceptors.request.use((config) => {
  const token = localStorage.getItem("healthlens_token");
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

export function errorMessage(error, fallback) {
  return error?.response?.data?.message || fallback;
}

export function localDateISO(date = new Date()) {
  const month = String(date.getMonth() + 1).padStart(2, "0");
  const day = String(date.getDate()).padStart(2, "0");
  return `${date.getFullYear()}-${month}-${day}`;
}

export async function fetchServiceHealth() {
  const { data } = await api.get("/api/health");
  return data;
}
