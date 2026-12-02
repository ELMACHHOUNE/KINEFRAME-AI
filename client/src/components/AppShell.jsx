import { NavLink, Outlet, useNavigate } from "react-router-dom";
import { Film, FolderKanban, LayoutDashboard, Library, LogOut, Moon, Plus, Settings, Sun, Video } from "lucide-react";
import { useAuthStore, useUIStore } from "@/lib/store";
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from "@/components/ui/tooltip";
import { Button } from "@/components/ui/button";
import { CreateProjectDialog } from "@/components/CreateProjectDialog";
import { cn, initials } from "@/lib/utils";

const navItems = [
  { to: "/app/dashboard", label: "Overview", icon: LayoutDashboard },
  { to: "/app/projects", label: "Projects", icon: FolderKanban },
  { to: "/app/renders", label: "Render queue", icon: Video },
  { to: "/app/exports", label: "Exports", icon: Library },
  { to: "/app/settings", label: "Settings", icon: Settings },
];

function NavButton({ item }) {
  const Icon = item.icon;
  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <NavLink
          to={item.to}
          className={({ isActive }) => cn(
            "flex h-9 items-center gap-3 border border-transparent px-3 text-sm text-muted transition-colors hover:bg-elevated hover:text-ink",
            isActive && "border-line bg-elevated text-ink",
          )}
        >
          <Icon size={16} />
          <span className="hidden lg:block">{item.label}</span>
        </NavLink>
      </TooltipTrigger>
      <TooltipContent side="right">{item.label}</TooltipContent>
    </Tooltip>
  );
}

export function AppShell() {
  const navigate = useNavigate();
  const user = useAuthStore((state) => state.user);
  const logout = useAuthStore((state) => state.logout);
  const theme = useUIStore((state) => state.theme);
  const toggleTheme = useUIStore((state) => state.toggleTheme);

  async function signOut() {
    await logout();
    navigate("/", { replace: true });
  }

  return (
    <TooltipProvider delayDuration={150}>
      <div className="flex min-h-screen bg-background text-ink">
        <aside className="hidden w-56 shrink-0 border-r border-line bg-secondary/80 md:flex md:flex-col">
          <div className="flex h-14 items-center gap-2 border-b border-line px-4">
            <div className="flex h-7 w-7 items-center justify-center border border-accent/50 bg-accent/10 text-accentHover">
              <Film size={14} />
            </div>
            <span className="font-display text-sm font-semibold tracking-tight">KINEFRAME AI</span>
          </div>
          <nav className="flex-1 space-y-1 p-2">
            {navItems.map((item) => <NavButton key={item.to} item={item} />)}
          </nav>
          <div className="space-y-2 border-t border-line p-2">
            <CreateProjectDialog trigger={<Button size="sm" className="w-full"><Plus size={14} /> New</Button>} />
            <div className="flex items-center gap-2 p-2">
              <div className="flex h-8 w-8 items-center justify-center border border-line bg-elevated font-mono text-[10px]">{initials(user?.name)}</div>
              <div className="min-w-0 flex-1">
                <p className="truncate text-xs font-medium">{user?.name || "Creator"}</p>
                <p className="truncate text-[10px] text-muted">{user?.email}</p>
              </div>
            </div>
            <button type="button" onClick={toggleTheme} className="tool-button w-full" aria-label="Toggle theme">
              {theme === "dark" ? <Sun size={14} /> : <Moon size={14} />}<span className="hidden lg:inline">{theme === "dark" ? "Light" : "Dark"}</span>
            </button>
            <button type="button" onClick={signOut} className="tool-button w-full hover:text-danger" aria-label="Sign out">
              <LogOut size={14} /><span className="hidden lg:inline">Sign out</span>
            </button>
          </div>
        </aside>
        <div className="min-w-0 flex-1">
          <header className="sticky top-0 z-30 flex h-14 items-center justify-between border-b border-line bg-background/90 px-4 backdrop-blur md:px-6">
            <div className="flex items-center gap-2 md:hidden">
              <Film size={15} className="text-accentHover" />
              <span className="font-display text-sm font-semibold">KINEFRAME AI</span>
            </div>
            <div className="hidden items-center gap-2 text-xs text-muted md:flex">
              <span className="h-1.5 w-1.5 rounded-full bg-success" />
              Local render pipeline ready
            </div>
            <div className="flex items-center gap-2 md:hidden">
              <CreateProjectDialog trigger={<Button size="sm">New</Button>} />
              <button type="button" onClick={signOut} className="tool-button" aria-label="Sign out"><LogOut size={15} /></button>
            </div>
          </header>
          <main className="px-4 py-6 md:px-8"><Outlet /></main>
        </div>
      </div>
    </TooltipProvider>
  );
}
