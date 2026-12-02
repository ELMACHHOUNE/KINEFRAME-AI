import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Search, Sparkles } from "lucide-react";
import { api } from "@/lib/api";
import { PageHeader } from "@/components/PageHeader";
import { ProjectCard } from "@/components/ProjectCard";
import { CreateProjectDialog } from "@/components/CreateProjectDialog";
import { EmptyState } from "@/components/EmptyState";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";

export function Projects() {
  const [query, setQuery] = useState("");
  const { data, isLoading } = useQuery({
    queryKey: ["projects"],
    queryFn: async () => (await api.get("/projects", { params: { page_size: 100 } })).data,
  });

  const projects = useMemo(() => {
    const q = query.trim().toLowerCase();
    return (data?.items || []).filter((project) => !q || project.title.toLowerCase().includes(q) || (project.description || "").toLowerCase().includes(q));
  }, [data, query]);

  return (
    <div>
      <PageHeader title="Projects" description="Search, resume, and render your real storyboard projects." actions={<CreateProjectDialog />} />
      <div className="mb-5 flex max-w-md items-center gap-2 border border-line bg-surface px-3">
        <Search size={15} className="text-muted" />
        <Input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Search projects" className="border-0 bg-transparent focus:bg-transparent" />
      </div>
      {isLoading ? (
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3"><Skeleton className="aspect-video" /><Skeleton className="aspect-video" /><Skeleton className="aspect-video" /></div>
      ) : projects.length ? (
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">{projects.map((project) => <ProjectCard key={project.id} project={project} />)}</div>
      ) : (
        <EmptyState icon={<Sparkles size={19} />} title={query ? "No matching projects" : "No projects yet"} description={query ? "Try a different search." : "Create a blank project or seed a real demo storyboard."} action={!query ? <CreateProjectDialog trigger={<Button variant="secondary">Create project</Button>} /> : null} />
      )}
    </div>
  );
}
