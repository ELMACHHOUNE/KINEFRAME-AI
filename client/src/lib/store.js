import { create } from "zustand";
import { api, refreshSession } from "./api";
import { clearSessionTokens, setSessionTokens } from "./session";

function applyTheme(theme) {
  if (typeof document !== "undefined") {
    document.documentElement.dataset.theme = theme;
  }
}

export const useAuthStore = create((set, get) => ({
  user: null,
  status: "idle",
  initialized: false,
  async bootstrap() {
    if (get().initialized) return;
    set({ status: "loading" });
    try {
      await refreshSession();
      const { data } = await api.get("/auth/me");
      set({ user: data, status: "authenticated", initialized: true });
    } catch {
      clearSessionTokens();
      set({ user: null, status: "anonymous", initialized: true });
    }
  },
  async login(email, password) {
    set({ status: "loading" });
    try {
      const { data } = await api.post("/auth/login", { email, password });
      setSessionTokens(data);
      set({ user: data.user, status: "authenticated", initialized: true });
      return data.user;
    } catch (error) {
      set({ status: "anonymous" });
      throw error;
    }
  },
  async register(name, email, password) {
    set({ status: "loading" });
    try {
      const { data } = await api.post("/auth/register", { name, email, password });
      setSessionTokens(data);
      set({ user: data.user, status: "authenticated", initialized: true });
      return data.user;
    } catch (error) {
      set({ status: "anonymous" });
      throw error;
    }
  },
  async logout() {
    try {
      await api.post("/auth/logout");
    } catch {
      // Local state still has to be cleared if the session already expired.
    }
    clearSessionTokens();
    set({ user: null, status: "anonymous", initialized: true });
  },
  setUser(user) {
    set({ user });
  },
  expire() {
    clearSessionTokens();
    set({ user: null, status: "anonymous", initialized: true });
  },
}));

export const useUIStore = create((set, get) => ({
  theme: typeof localStorage !== "undefined" ? localStorage.getItem("kf-theme") || "dark" : "dark",
  setTheme(theme) {
    localStorage.setItem("kf-theme", theme);
    applyTheme(theme);
    set({ theme });
  },
  toggleTheme() {
    get().setTheme(get().theme === "dark" ? "light" : "dark");
  },
}));

if (typeof window !== "undefined") {
  window.addEventListener("kf:session-expired", () => useAuthStore.getState().expire());
  applyTheme(useUIStore.getState().theme);
}
