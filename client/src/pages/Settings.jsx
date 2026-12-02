import { Moon, Sun } from "lucide-react";
import { useAuthStore, useUIStore } from "@/lib/store";
import { PageHeader } from "@/components/PageHeader";
import { Button } from "@/components/ui/button";

export function Settings() {
  const user = useAuthStore((state) => state.user);
  const theme = useUIStore((state) => state.theme);
  const setTheme = useUIStore((state) => state.setTheme);

  return (
    <div className="max-w-3xl">
      <PageHeader title="Settings" description="Workspace preferences and account details." />
      <div className="space-y-4">
        <section className="border border-line bg-surface p-5">
          <p className="overline mb-4">Account</p>
          <div className="grid gap-4 sm:grid-cols-2">
            <div><p className="text-xs text-muted">Name</p><p className="mt-1 text-sm">{user?.name}</p></div>
            <div><p className="text-xs text-muted">Email</p><p className="mt-1 text-sm">{user?.email}</p></div>
          </div>
        </section>
        <section className="border border-line bg-surface p-5">
          <p className="overline mb-4">Appearance</p>
          <div className="flex flex-wrap gap-2">
            <Button variant={theme === "dark" ? "primary" : "outline"} size="sm" onClick={() => setTheme("dark")}><Moon size={14} /> Dark</Button>
            <Button variant={theme === "light" ? "primary" : "outline"} size="sm" onClick={() => setTheme("light")}><Sun size={14} /> Light</Button>
          </div>
        </section>
      </div>
    </div>
  );
}
