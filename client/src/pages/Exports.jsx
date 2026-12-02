import { useQuery } from "@tanstack/react-query";
import { Download, Library } from "lucide-react";
import { toast } from "sonner";
import { api, downloadExport } from "@/lib/api";
import { errorMessage, formatBytes, formatRelative, titleCase } from "@/lib/utils";
import { PageHeader } from "@/components/PageHeader";
import { EmptyState } from "@/components/EmptyState";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";

export function Exports() {
  const { data, isLoading } = useQuery({ queryKey: ["exports"], queryFn: async () => (await api.get("/exports", { params: { page_size: 100 } })).data });
  const exports = data?.items || [];

  async function download(item) {
    try { await downloadExport(item.id, item.filename); }
    catch (error) { toast.error(errorMessage(error, "Could not download export")); }
  }

  return (
    <div>
      <PageHeader title="Export library" description="Real generated MP4/WebM files and production deliverables, authenticated and downloadable." />
      {isLoading ? <p className="text-sm text-muted">Loading exports...</p> : exports.length ? (
        <div className="border border-line bg-surface">
          {exports.map((item) => (
            <div key={item.id} className="flex flex-col gap-3 border-b border-line p-4 last:border-b-0 sm:flex-row sm:items-center sm:justify-between">
              <div className="min-w-0">
                <div className="flex items-center gap-2"><p className="truncate text-sm font-medium">{item.filename}</p><Badge>{titleCase(item.kind)}</Badge></div>
                <p className="mt-1 font-mono text-[10px] text-muted">{formatBytes(item.size_bytes)} ? {item.width && item.height ? `${item.width}x${item.height}` : "document"} ? {formatRelative(item.created_at)}</p>
              </div>
              <Button variant="secondary" size="sm" onClick={() => download(item)}><Download size={14} /> Download</Button>
            </div>
          ))}
        </div>
      ) : <EmptyState icon={<Library size={19} />} title="No exports yet" description="Render an animatic or create a production deliverable from a project." />}
    </div>
  );
}
