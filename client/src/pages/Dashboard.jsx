import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { ArrowRight, CheckCircle2, Clapperboard, Clock3, FolderKanban, HardDrive, Sparkles, Video } from "lucide-react";
import { api } from "@/lib/api";
import { useAuthStore } from "@/lib/store";
import { formatBytes, formatRelative, statusTone, titleCase } from "@/lib/utils";
import { PageHeader } from "@/components/PageHeader";
import { ProjectCard } from "@/components/ProjectCard";
import { CreateProjectDialog } from "@/components/CreateProjectDialog";
import { EmptyState } from "@/components/EmptyState";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";

export function Dashboard() {
  const user = useAuthStore((state) => state.user);
  const { data, isLoading } = useQuery({
    queryKey: ["dashboard"],
    queryFn: async () => (await api.get("/dashboard/summary")).data,
  });

  const stats = [
    { label: "Projects", value: data?.project_count ?? 0, icon: FolderKanban },
    { label: "Completed videos", value: data?.rendered_count ?? 0, icon: CheckCircle2 },
    { label: "Active jobs", value: data?.active_jobs ?? 0, icon: Clock3 },
    { label: "Storage", value: formatBytes(data?.storage_bytes ?? 0), icon: HardDrive },
  ];

  return (
    <div>
      <PageHeader
        overline="Cinematic workspace"
        title={`Welcome back, ${user?.name?.split(" ")[0] || "Creator"}`}
        description="Review real project activity, continue editing panels and shots, and render downloadable animatics."
        actions={<CreateProjectDialog />}
      />

      <div className="mb-6 grid grid-cols-2 gap-px border border-line bg-line md:grid-cols-4">
        {stats.map((item) => {
          const Icon = item.icon;
          return (
            <div key={item.label} className="bg-surface p-4">
              <div className="mb-3 flex items-center justify-between text-muted"><span className="text-xs">{item.label}</span><Icon size={15} /></div>
              <p className="font-mono text-2xl text-ink">{isLoading ? "?" : item.value}</p>
            </div>
          );
        })}
      </div>

      <div className="grid gap-6 xl:grid-cols-[1fr_320px]">
        <section>
          <div className="mb-4 flex items-center justify-between">
            <div><p className="overline">Recent work</p><h2 className="mt-1 font-display text-lg font-semibold">Recent projects</h2></div>
            <Button asChild variant="ghost" size="sm"><Link to="/app/projects">View all <ArrowRight size={14} /></Link></Button>
          </div>
          {isLoading ? (
            <div className="grid gap-4 md:grid-cols-2"><Skeleton className="aspect-video" /><Skeleton className="aspect-video" /></div>
          ) : data?.recent_projects?.length ? (
            <div className="grid gap-4 md:grid-cols-2">{data.recent_projects.map((project) => <ProjectCard key={project.id} project={project} />)}</div>
          ) : (
            <EmptyState icon={<Sparkles size={19} />} title="No projects yet" description="Create a blank project or start with a real seeded demo storyboard." action={<CreateProjectDialog trigger={<Button variant="secondary">Create project</Button>} />} />
          )}
        </section>

        <aside className="space-y-4">
          <section className="border border-line bg-surface p-4">
            <div className="mb-4 flex items-center justify-between"><p className="overline">Render queue</p><Button asChild variant="ghost" size="sm"><Link to="/app/renders">Open <ArrowRight size={13} /></Link></Button></div>
            {data?.recent_exports?.length ? (
              <div className="space-y-3">
                {data.recent_exports.slice(0, 4).map((item) => (
                  <div key={item.id || item.filename} className="border border-line bg-background/50 p-3">
                    <p className="truncate text-xs font-medium">{item.filename || titleCase(item.kind || "export")}</p>
                    <p className="mt-1 font-mono text-[10px] text-muted">{formatRelative(item.created_at)}</p>
                  </div>
                ))}
              </div>
            ) : <p className="border border-dashed border-line p-4 text-xs text-muted">No rendered exports yet. Complete a real FFmpeg render to populate this list.</p>}
          </section>

          <section className="border border-line bg-surface p-4">
            <div className="mb-4 flex items-center justify-between"><p className="overline">Pipeline</p><Clapperboard size={15} className="text-muted" /></div>
            <div className="space-y-3">
              {["Upload and detect", "Analyze and review", "Generate timeline", "Render and export"].map((step, index) => (
                <div key={step} className="flex items-center gap-3 text-xs"><span className="flex h-5 w-5 items-center justify-center border border-line font-mono text-[9px] text-muted">{index + 1}</span><span>{step}</span></div>
              ))}
            </div>
          </section>

          <section className="border border-line bg-secondary p-4">
            <Video size={17} className="mb-3 text-cyan" /><h3 className="font-display text-sm font-semibold">Rendering is real</h3>
            <p className="mt-1 text-xs leading-5 text-muted">No fake progress. Jobs persist stages, FFprobe validation, cancellation, retry, and authenticated downloads.</p>
          </section>
        </aside>
      </div>
    </div>
  );
}
