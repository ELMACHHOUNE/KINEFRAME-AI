import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Ban, RefreshCw, Video } from "lucide-react";
import { toast } from "sonner";
import { api } from "@/lib/api";
import { errorMessage, formatBytes, formatRelative, formatTimecode, statusTone, titleCase } from "@/lib/utils";
import { PageHeader } from "@/components/PageHeader";
import { EmptyState } from "@/components/EmptyState";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Progress } from "@/components/ui/progress";

export function Renders() {
  const queryClient = useQueryClient();
  const { data, isLoading } = useQuery({
    queryKey: ["render-jobs"],
    queryFn: async () => (await api.get("/jobs", { params: { kind: "rendering" } })).data,
    refetchInterval: (query) => (query.state.data?.items || []).some((job) => !["completed", "failed", "cancelled"].includes(job.status)) ? 1500 : false,
  });

  async function cancel(jobId) {
    try { await api.post(`/render-jobs/${jobId}/cancel`); await queryClient.invalidateQueries({ queryKey: ["render-jobs"] }); }
    catch (error) { toast.error(errorMessage(error)); }
  }

  async function retry(jobId) {
    try { await api.post(`/render-jobs/${jobId}/retry`); await queryClient.invalidateQueries({ queryKey: ["render-jobs"] }); }
    catch (error) { toast.error(errorMessage(error)); }
  }

  const jobs = data?.items || [];

  return (
    <div>
      <PageHeader title="Render queue" description="Persistent jobs, actual stages, progress, cancellation acknowledgement, retry, and FFprobe validation." />
      {isLoading ? <p className="text-sm text-muted">Loading jobs...</p> : jobs.length ? (
        <div className="space-y-px border border-line bg-line">
          {jobs.map((job) => (
            <div key={job.id} className="bg-surface p-4">
              <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                <div className="min-w-0">
                  <div className="flex items-center gap-2"><Video size={14} className="text-accentHover" /><p className="truncate text-sm font-medium">{job.message || "Render job"}</p><Badge tone={statusTone(job.status)} status={job.status}>{titleCase(job.status)}</Badge></div>
                  <p className="mt-1 font-mono text-[10px] text-muted">{job.id} ? {job.stage} ? {formatRelative(job.created_at)} ? {job.settings?.format?.toUpperCase() || "MP4"} ? {job.settings?.resolution || "1080p"}</p>
                  {job.error ? <p className="mt-1 text-xs text-danger">{job.error}</p> : null}
                </div>
                <div className="flex items-center gap-2">
                  {!["completed", "failed", "cancelled"].includes(job.status) ? <Button variant="outline" size="sm" onClick={() => cancel(job.id)}><Ban size={13} /> Cancel</Button> : null}
                  {["failed", "cancelled"].includes(job.status) ? <Button variant="outline" size="sm" onClick={() => retry(job.id)}><RefreshCw size={13} /> Retry</Button> : null}
                </div>
              </div>
              <div className="mt-3"><Progress value={job.progress || 0} /></div>
              <p className="mt-1 text-right font-mono text-[10px] text-muted">{Math.round(job.progress || 0)}% ? {job.result_export_id ? `export ${job.result_export_id}` : formatTimecode(job.settings?.duration_frames || 0, job.settings?.fps || 24)}</p>
            </div>
          ))}
        </div>
      ) : <EmptyState icon={<Video size={19} />} title="No render jobs" description="Start a real render from a project. Jobs will appear here with honest stages and persistent state." />}
    </div>
  );
}
