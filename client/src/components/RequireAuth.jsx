import { Navigate, Outlet, useLocation } from "react-router-dom";
import { useAuthStore } from "@/lib/store";

export function RequireAuth() {
  const user = useAuthStore((state) => state.user);
  const initialized = useAuthStore((state) => state.initialized);
  const location = useLocation();

  if (!initialized) {
    return <div className="flex min-h-screen items-center justify-center bg-background text-sm text-muted">Loading session...</div>;
  }
  if (!user) {
    return <Navigate to="/login" replace state={{ from: location }} />;
  }
  return <Outlet />;
}
