import { StrictMode, useEffect } from "react";
import { createRoot } from "react-dom/client";
import { App } from "./App";
import { useAuthStore } from "./lib/store";
import "./index.css";

function Root() {
  const bootstrap = useAuthStore((state) => state.bootstrap);
  const initialized = useAuthStore((state) => state.initialized);

  useEffect(() => {
    bootstrap();
  }, [bootstrap]);

  if (!initialized) {
    return <div className="flex min-h-screen items-center justify-center bg-background text-sm text-muted">Preparing workspace...</div>;
  }

  return <App />;
}

createRoot(document.getElementById("root")).render(
  <StrictMode>
    <Root />
  </StrictMode>,
);
