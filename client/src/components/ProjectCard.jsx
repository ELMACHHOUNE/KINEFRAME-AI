import { Link } from "react-router-dom";
import { ArrowRight, Clapperboard, Frame } from "lucide-react";
import { AssetImage } from "@/components/AssetImage";
import { Badge } from "@/components/ui/badge";
import { formatDuration, formatRelative, statusTone, titleCase } from "@/lib/utils";

export function ProjectCard({ project }) {
  return (
    <Link
      to={`/app/projects/${project.id}`}
      className="group border border-line bg-surface/80 transition-colors hover:border-muted/60 hover:bg-elevated/80"
    >
      <div className="relative aspect-video overflow-hidden border-b border-line bg-secondary">
        {project.cover_asset_id ? (
          <AssetImage assetId={project.cover_asset_id} alt={`Cover for ${project.title}`} />
        ) : (
          <div className="scanline surface-grid flex h-full w-full items-center justify-center">
            <Frame size={28} className="text-line" />
          </div>
        )}
        <div className="absolute inset-x-0 bottom-0 h-16 bg-gradient-to-t from-black/70 to-transparent" />
        <div className="absolute bottom-2 right-2">
          <Badge status={project.status} tone={statusTone(project.status)}>{titleCase(project.status || "draft")}</Badge>
        </div>
      </div>
      <div className="p-4">
        <div className="flex items-start justify-between gap-3">
          <h3 className="font-display font-semibold leading-snug group-hover:text-accentHover">{project.title}</h3>
          <ArrowRight size={15} className="mt-1 shrink-0 text-muted transition-transform group-hover:translate-x-0.5 group-hover:text-ink" />
        </div>
        {project.description ? <p className="mt-1 line-clamp-2 text-xs text-muted">{project.description}</p> : null}
        <div className="mt-4 flex items-center gap-4 border-t border-line pt-3 font-mono text-[10px] uppercase tracking-wider text-muted">
          <span>{project.panel_count || 0} panels</span>
          <span>{project.shot_count || 0} shots</span>
          <span>{formatDuration(project.total_frames || 0, project.settings?.fps || 24)}</span>
          <span className="ml-auto">{formatRelative(project.updated_at)}</span>
        </div>
        <div className="mt-3 flex items-center gap-1.5 text-[11px] text-muted">
          <Clapperboard size={12} /> {project.settings?.aspect_ratio || "16:9"} ? {project.settings?.resolution || "1080p"}
        </div>
      </div>
    </Link>
  );
}
