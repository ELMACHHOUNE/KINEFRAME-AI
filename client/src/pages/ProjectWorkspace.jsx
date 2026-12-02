import { useEffect, useMemo, useRef, useState } from "react";
import { Link, Navigate, useParams } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowLeft, Brain, Camera, Clapperboard, Download, Frame, Maximize2, Pause, Play, ScanLine,
  SkipBack, SkipForward, Sparkles, Upload, Video, X,
} from "lucide-react";
import { toast } from "sonner";
import { api, downloadExport, waitForJob } from "@/lib/api";
import { cameraStyle, clipAtFrame, interpolateCamera } from "@/lib/camera";
import { useAssetUrl } from "@/hooks/useAssetUrl";
import { errorMessage, formatDuration, formatTimecode, titleCase } from "@/lib/utils";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Progress } from "@/components/ui/progress";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { EmptyState } from "@/components/EmptyState";
import { ShotInspector } from "@/components/ShotInspector";
import { PageHeader } from "@/components/PageHeader";

async function safeGet(url, fallback = null) {
  try {
    const { data } = await api.get(url);
    return data;
  } catch (error) {
    if (error?.response?.status === 404) return fallback;
    throw error;
  }
}

function PanelImage({ assetId, style, className = "" }) {
  const url = useAssetUrl(assetId);
  if (!url) return <div className={`bg-elevated ${className}`} style={style} />;
  return <img src={url} alt="" className={`h-full w-full object-contain ${className}`} style={style} draggable={false} />;
}

function PanelButton({ panel, shot, selected, onSelect }) {
  return (
    <button
      type="button"
      onClick={() => onSelect(panel.id)}
      className={`group relative aspect-video w-full overflow-hidden border text-left transition-colors ${selected ? "border-accent" : "border-line hover:border-muted/60"}`}
      aria-label={`Select panel ${panel.order + 1}`}
    >
      <PanelImage assetId={panel.thumbnail_asset_id || panel.asset_id} />
      <span className="absolute left-1.5 top-1.5 bg-black/65 px-1.5 py-0.5 font-mono text-[9px] text-ink">{String(panel.order + 1).padStart(2, "0")}</span>
      {shot?.review_status === "accepted" ? <span className="absolute right-1.5 top-1.5 h-1.5 w-1.5 rounded-full bg-success" /> : null}
      <span className="absolute inset-x-0 bottom-0 bg-gradient-to-t from-black/80 to-transparent px-2 pb-1.5 pt-5 text-[10px] text-muted">{titleCase(shot?.camera_movement || "pending")}</span>
    </button>
  );
}

function Preview({ project, timeline, shots, panels, selectedPanelId, frame, original, setOriginal }) {
  const fps = timeline?.fps || project?.settings?.fps || 24;
  const clips = timeline?.tracks?.find((track) => track.type === "video")?.clips || [];
  const activeClip = clipAtFrame(timeline, frame) || clips[0];
  const activeShot = shots.find((shot) => shot.id === activeClip?.shot_id);
  const panelId = activeClip?.panel_id || activeShot?.panel_id || selectedPanelId;
  const panel = panels.find((item) => item.id === panelId) || panels[0];
  const localFrame = Math.max(0, frame - (activeClip?.start_frame || 0));
  const keyframes = activeShot?.camera_keyframes || activeClip?.camera_keyframes || [];
  const camera = interpolateCamera(keyframes, localFrame);
  const assetId = panel?.asset_id;
  const imageStyle = original ? { transform: "none" } : cameraStyle(camera, localFrame);

  return (
    <section className="flex min-h-[420px] flex-col border border-line bg-secondary">
      <div className="flex items-center justify-between border-b border-line px-3 py-2">
        <div className="flex items-center gap-2"><Camera size={13} className="text-muted" /><span className="text-xs font-medium">Cinematic preview</span>{activeShot ? <Badge>{titleCase(activeShot.camera_movement || "static")}</Badge> : null}</div>
        <div className="flex items-center gap-1">
          <button type="button" className="tool-button" onClick={() => setOriginal((value) => !value)}>{original ? "Original" : "Animated"}</button>
          <button type="button" className="tool-button" aria-label="Fit preview"><Maximize2 size={14} /></button>
        </div>
      </div>
      <div className="scanline relative flex flex-1 items-center justify-center overflow-hidden bg-black">
        <div className="absolute inset-0 surface-grid opacity-20" />
        <div className="relative aspect-video w-full max-w-5xl overflow-hidden border border-line/50 bg-black">
          {assetId ? <PanelImage assetId={assetId} style={imageStyle} className="absolute inset-0 h-full w-full" /> : <div className="flex h-full items-center justify-center"><Frame size={34} className="text-line" /></div>}
          <div className="pointer-events-none absolute inset-[7%] border border-cyan/20" />
          <div className="pointer-events-none absolute left-1/2 top-0 h-full w-px bg-cyan/10" />
          <div className="pointer-events-none absolute left-0 top-1/2 h-px w-full bg-cyan/10" />
        </div>
        <div className="absolute bottom-3 right-3 bg-black/65 px-2 py-1 font-mono text-[10px] text-ink">{formatTimecode(frame, fps)}</div>
      </div>
    </section>
  );
}

function TimelineStrip({ timeline, shots, panels, frame, setFrame, selectedPanelId, onSelectPanel }) {
  const fps = timeline?.fps || 24;
  const total = timeline?.total_frames || 1;
  const clips = [...(timeline?.tracks?.find((track) => track.type === "video")?.clips || [])].sort((a, b) => a.start_frame - b.start_frame);

  return (
    <section className="border border-line bg-secondary p-3">
      <div className="mb-2 flex items-center justify-between"><p className="overline">Timeline</p><p className="font-mono text-[10px] text-muted">{formatTimecode(frame, fps)} / {formatTimecode(total, fps)} ? {fps} fps</p></div>
      <input aria-label="Playhead" type="range" min={0} max={total} value={Math.min(frame, total)} onChange={(event) => setFrame(Number(event.target.value))} className="mb-3 h-1 w-full accent-accent" />
      <div className="flex gap-px overflow-x-auto border border-line bg-line">
        {clips.length ? clips.map((clip) => {
          const shot = shots.find((item) => item.id === clip.shot_id);
          const panel = panels.find((item) => item.id === clip.panel_id || item.id === shot?.panel_id);
          return (
            <button key={clip.id} type="button" onClick={() => { setFrame(clip.start_frame); if (panel) onSelectPanel(panel.id); }}
              style={{ flexGrow: clip.duration_frames, flexBasis: `${Math.max(8, (clip.duration_frames / total) * 100)}%` }}
              className={`min-w-28 border-r border-line bg-surface p-2 text-left transition-colors hover:bg-elevated ${panel?.id === selectedPanelId ? "ring-1 ring-accent" : ""}`}>
              <p className="truncate text-[11px] font-medium">{clip.name || shot?.name || "Shot"}</p>
              <p className="mt-1 font-mono text-[9px] text-muted">{formatTimecode(clip.start_frame, fps)} ? {clip.duration_frames}f</p>
              {clip.transition_out?.duration_frames ? <p className="mt-1 truncate font-mono text-[9px] text-cyan">{titleCase(clip.transition_out.type)} {clip.transition_out.duration_frames}f</p> : null}
            </button>
          );
        }) : <div className="min-w-40 bg-surface p-4 text-xs text-muted">Generate a timeline to populate clips.</div>}
      </div>
    </section>
  );
}

export function ProjectWorkspace() {
  const { projectId } = useParams();
  const queryClient = useQueryClient();
  const [selectedPanelId, setSelectedPanelId] = useState(null);
  const [frame, setFrame] = useState(0);
  const [isPlaying, setIsPlaying] = useState(false);
  const [original, setOriginal] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [processing, setProcessing] = useState(null);
  const [startingRender, setStartingRender] = useState(false);
  const [renderJobId, setRenderJobId] = useState(null);
  const [renderSettings, setRenderSettings] = useState({ format: "mp4", resolution: "720p", quality: "draft", aspect_ratio: "16:9", fps: 24 });
  const fileInput = useRef(null);
  const rafRef = useRef(null);
  const lastTickRef = useRef(0);

  const projectQuery = useQuery({ queryKey: ["project", projectId], queryFn: () => safeGet(`/projects/${projectId}`) });
  const storyboardsQuery = useQuery({ queryKey: ["storyboards", projectId], queryFn: async () => (await api.get(`/projects/${projectId}/storyboards`)).data });
  const panelsQuery = useQuery({ queryKey: ["panels", projectId], queryFn: async () => (await api.get(`/projects/${projectId}/panels`, { params: { page_size: 1000 } })).data });
  const shotsQuery = useQuery({ queryKey: ["shots", projectId], queryFn: async () => (await api.get(`/projects/${projectId}/shots`)).data });
  const timelineQuery = useQuery({ queryKey: ["timeline", projectId], queryFn: () => safeGet(`/projects/${projectId}/timeline`) });
  const analysesQuery = useQuery({ queryKey: ["analyses", projectId], queryFn: async () => (await api.get(`/projects/${projectId}/analyses`)).data });
  const exportsQuery = useQuery({ queryKey: ["exports", projectId], queryFn: async () => (await api.get(`/projects/${projectId}/exports`)).data });
  const renderJobQuery = useQuery({
    queryKey: ["render-job", renderJobId],
    enabled: Boolean(renderJobId),
    queryFn: async () => (await api.get(`/render-jobs/${renderJobId}`)).data,
    refetchInterval: (query) => ["completed", "failed", "cancelled"].includes(query.state.data?.status) ? false : 1000,
  });

  const project = projectQuery.data;
  const storyboards = storyboardsQuery.data?.items || [];
  const panels = useMemo(() => [...(panelsQuery.data?.items || [])].sort((a, b) => a.order - b.order), [panelsQuery.data]);
  const shots = shotsQuery.data || [];
  const timeline = timelineQuery.data;
  const analyses = analysesQuery.data || [];
  const exports = exportsQuery.data?.items || [];
  const renderJob = renderJobQuery.data;
  const fps = timeline?.fps || project?.settings?.fps || 24;
  const totalFrames = timeline?.total_frames || 1;
  const selectedPanel = panels.find((panel) => panel.id === selectedPanelId) || panels[0];
  const selectedShot = shots.find((shot) => shot.panel_id === selectedPanel?.id);
  const selectedAnalysis = analyses.find((analysis) => analysis.panel_id === selectedPanel?.id);

  useEffect(() => {
    if (!selectedPanelId && panels[0]?.id) setSelectedPanelId(panels[0].id);
  }, [panels, selectedPanelId]);

  useEffect(() => {
    if (renderJob?.status === "completed") {
      queryClient.invalidateQueries({ queryKey: ["exports", projectId] });
      queryClient.invalidateQueries({ queryKey: ["project", projectId] });
    }
  }, [renderJob?.status, projectId, queryClient]);

  useEffect(() => {
    if (!isPlaying) {
      cancelAnimationFrame(rafRef.current);
      return undefined;
    }
    const tick = (now) => {
      if (now - lastTickRef.current >= 1000 / fps) {
        lastTickRef.current = now;
        setFrame((current) => (current + 1 >= totalFrames ? 0 : current + 1));
      }
      rafRef.current = requestAnimationFrame(tick);
    };
    rafRef.current = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(rafRef.current);
  }, [isPlaying, fps, totalFrames]);

  async function invalidateAll() {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ["project", projectId] }),
      queryClient.invalidateQueries({ queryKey: ["panels", projectId] }),
      queryClient.invalidateQueries({ queryKey: ["storyboards", projectId] }),
      queryClient.invalidateQueries({ queryKey: ["shots", projectId] }),
      queryClient.invalidateQueries({ queryKey: ["timeline", projectId] }),
      queryClient.invalidateQueries({ queryKey: ["analyses", projectId] }),
      queryClient.invalidateQueries({ queryKey: ["exports", projectId] }),
    ]);
  }

  async function uploadStoryboard(file) {
    if (!file) return;
    setUploading(true);
    try {
      const form = new FormData();
      form.append("files", file);
      form.append("mode", "multi");
      form.append("auto_detect", "true");
      const { data } = await api.post(`/projects/${projectId}/storyboards/upload`, form);
      setProcessing("Detecting panels...");
      await Promise.all((data.job_ids || []).map((jobId) => waitForJob(jobId)));
      toast.success("Storyboard uploaded and panels detected");
      await invalidateAll();
    } catch (error) {
      toast.error(errorMessage(error, "Upload or panel detection failed"));
    } finally {
      setUploading(false);
      setProcessing(null);
      if (fileInput.current) fileInput.current.value = "";
    }
  }

  async function analyzeAll() {
    setProcessing("Analyzing cinematic intent...");
    try {
      const { data } = await api.post(`/projects/${projectId}/analyze`, { force: false, provider: "rule_based" });
      await waitForJob(data.job_id);
      toast.success("Cinematic analysis complete");
      await invalidateAll();
    } catch (error) {
      toast.error(errorMessage(error, "Analysis failed"));
    } finally {
      setProcessing(null);
    }
  }

  async function generateTimeline() {
    setProcessing("Generating timeline...");
    try {
      await api.post(`/projects/${projectId}/generate-timeline`, { pacing: project?.settings?.pacing || "cinematic", direction: "ltr" });
      toast.success("Timeline generated");
      await invalidateAll();
    } catch (error) {
      toast.error(errorMessage(error, "Could not generate timeline"));
    } finally {
      setProcessing(null);
    }
  }

  async function updateShot(shotId, patch) {
    try {
      await api.patch(`/shots/${shotId}`, patch);
      await invalidateAll();
      toast.success("Shot saved");
    } catch (error) {
      toast.error(errorMessage(error, "Could not save shot"));
      throw error;
    }
  }

  async function analyzePanel(panelId) {
    try {
      const { data } = await api.post(`/panels/${panelId}/analyze`, { force: true, provider: "rule_based" });
      await waitForJob(data.job_id);
      await invalidateAll();
      toast.success("Panel re-analyzed");
    } catch (error) {
      toast.error(errorMessage(error, "Panel analysis failed"));
    }
  }

  async function suggestCamera(shotId) {
    try {
      const { data } = await api.post(`/shots/${shotId}/suggest-camera`);
      toast.success(`Suggested movement: ${titleCase(data.camera_movement?.type || "static")}`);
    } catch (error) {
      toast.error(errorMessage(error, "No suggestion available"));
    }
  }

  async function suggestDuration(shotId) {
    try {
      const { data } = await api.post(`/shots/${shotId}/suggest-duration`);
      toast.success(`Suggested duration: ${data.duration_frames} frames`);
    } catch (error) {
      toast.error(errorMessage(error, "No duration suggestion available"));
    }
  }

  async function renderProject() {
    setStartingRender(true);
    try {
      const { data } = await api.post(`/projects/${projectId}/render`, { settings: { ...renderSettings, aspect_ratio: project?.settings?.aspect_ratio || renderSettings.aspect_ratio } });
      setRenderJobId(data.id);
      toast.success("Render queued");
    } catch (error) {
      toast.error(errorMessage(error, "Could not start render"));
    } finally {
      setStartingRender(false);
    }
  }

  async function cancelRender() {
    if (!renderJobId) return;
    try { await api.post(`/render-jobs/${renderJobId}/cancel`); await queryClient.invalidateQueries({ queryKey: ["render-job", renderJobId] }); }
    catch (error) { toast.error(errorMessage(error)); }
  }

  async function downloadRender(item) {
    try { await downloadExport(item.id, item.filename); }
    catch (error) { toast.error(errorMessage(error, "Could not download render")); }
  }

  if (projectQuery.isLoading) return <div className="flex min-h-[60vh] items-center justify-center text-sm text-muted">Loading project...</div>;
  if (!project) return <Navigate to="/app/projects" replace />;

  return (
    <div>
      <PageHeader
        overline={<span><Link to="/app/projects" className="hover:text-ink">Projects</Link> / {project.status}</span>}
        title={project.title}
        description={project.description || "No description"}
        actions={<><Button asChild variant="outline" size="sm"><Link to="/app/projects"><ArrowLeft size={14} /> Back</Link></Button><Button variant="secondary" size="sm" onClick={analyzeAll} disabled={!panels.length || Boolean(processing)}><Brain size={14} /> Analyze</Button><Button variant="secondary" size="sm" onClick={generateTimeline} disabled={!panels.length || Boolean(processing)}><Clapperboard size={14} /> Build timeline</Button><Button size="sm" onClick={renderProject} disabled={!timeline?.total_frames || startingRender}><Video size={14} /> {startingRender ? "Queuing..." : "Render"}</Button></>}
      />

      {processing ? <div className="mb-4 border border-accent/30 bg-accent/10 px-4 py-2 text-sm text-accentHover">{processing}</div> : null}

      <div className="mb-5 flex flex-wrap items-center gap-2 border border-line bg-surface p-3">
        <input ref={fileInput} type="file" accept="image/jpeg,image/png,image/webp,application/pdf" className="hidden" onChange={(event) => uploadStoryboard(event.target.files?.[0])} />
        <Button variant="secondary" size="sm" onClick={() => fileInput.current?.click()} disabled={uploading}><Upload size={14} /> {uploading ? "Processing..." : "Import storyboard"}</Button>
        <Badge>{storyboards.length} storyboards</Badge><Badge>{panels.length} panels</Badge><Badge>{shots.length} shots</Badge><Badge>{formatDuration(timeline?.total_frames || 0, fps)}</Badge>
        <span className="ml-auto font-mono text-[10px] text-muted">{project.settings?.aspect_ratio} ? {project.settings?.resolution} ? {fps} fps</span>
      </div>

      <Tabs defaultValue="editor" className="space-y-5">
        <TabsList><TabsTrigger value="editor">Cinematic editor</TabsTrigger><TabsTrigger value="analysis">AI analysis</TabsTrigger><TabsTrigger value="deliver">Render & export</TabsTrigger></TabsList>

        <TabsContent value="editor" className="space-y-4">
          <div className="grid gap-4 xl:grid-cols-[240px_minmax(0,1fr)_320px]">
            <aside className="border border-line bg-secondary p-3">
              <div className="mb-3 flex items-center justify-between"><p className="overline">Storyboard</p><ScanLine size={14} className="text-muted" /></div>
              {panels.length ? <div className="space-y-2">{panels.map((panel) => <PanelButton key={panel.id} panel={panel} shot={shots.find((shot) => shot.panel_id === panel.id)} selected={panel.id === selectedPanel?.id} onSelect={setSelectedPanelId} />)}</div> : <EmptyState icon={<Frame size={18} />} title="No panels" description="Import a storyboard to detect real panels." />}
            </aside>

            <div className="space-y-4">
              <Preview project={project} timeline={timeline} shots={shots} panels={panels} selectedPanelId={selectedPanel?.id} frame={frame} original={original} setOriginal={setOriginal} />
              <div className="flex flex-wrap items-center justify-center gap-2 border border-line bg-surface p-2">
                <button type="button" className="tool-button" onClick={() => setFrame(0)} aria-label="Go to start"><SkipBack size={15} /></button>
                <button type="button" className="tool-button" onClick={() => setFrame((current) => Math.max(0, current - 1))} aria-label="Previous frame">?</button>
                <button type="button" className={`tool-button ${isPlaying ? "text-accentHover" : ""}`} onClick={() => setIsPlaying((value) => !value)} aria-label={isPlaying ? "Pause" : "Play"}>{isPlaying ? <Pause size={17} /> : <Play size={17} />}</button>
                <button type="button" className="tool-button" onClick={() => setFrame((current) => Math.min(totalFrames, current + 1))} aria-label="Next frame">?</button>
                <button type="button" className="tool-button" onClick={() => setFrame(totalFrames)} aria-label="Go to end"><SkipForward size={15} /></button>
                <span className="mx-2 h-4 w-px bg-line" />
                <span className="font-mono text-xs">{formatTimecode(frame, fps)}</span>
              </div>
              <TimelineStrip timeline={timeline} shots={shots} panels={panels} frame={frame} setFrame={setFrame} selectedPanelId={selectedPanel?.id} onSelectPanel={setSelectedPanelId} />
            </div>

            <aside className="border border-line bg-secondary p-4">
              {selectedShot ? <ShotInspector key={selectedShot.id} shot={selectedShot} onSave={updateShot} onAnalyzePanel={analyzePanel} onSuggestCamera={suggestCamera} onSuggestDuration={suggestDuration} /> : <EmptyState icon={<Sparkles size={18} />} title="No shot selected" description="Analyze panels to generate editable shots." />}
            </aside>
          </div>
        </TabsContent>

        <TabsContent value="analysis" className="space-y-4">
          {selectedPanel ? (
            <div className="border border-line bg-surface p-5">
              <div className="mb-5 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between"><div><p className="overline">Observed artwork vs AI recommendation</p><h2 className="mt-1 font-display text-lg font-semibold">Panel {selectedPanel.order + 1}</h2></div><Button variant="secondary" size="sm" onClick={() => analyzePanel(selectedPanel.id)}><Brain size={14} /> Re-analyze</Button></div>
              <div className="grid gap-4 md:grid-cols-2">
                <div className="aspect-video overflow-hidden border border-line bg-black"><PanelImage assetId={selectedPanel.asset_id} className="object-contain" /></div>
                <div className="space-y-3 text-sm">
                  <Badge status={selectedPanel.analysis_status}>{titleCase(selectedPanel.analysis_status || "pending")}</Badge>
                  <p className="text-muted">{selectedAnalysis?.result?.observations?.description || selectedShot?.description || "No analysis record yet."}</p>
                  <div className="grid grid-cols-2 gap-2 border border-line p-3 text-xs"><span className="text-muted">Shot size</span><span>{titleCase(selectedAnalysis?.result?.cinematography?.shot_size || selectedShot?.shot_size || "unknown")}</span><span className="text-muted">Camera angle</span><span>{titleCase(selectedAnalysis?.result?.cinematography?.camera_angle || selectedShot?.camera_angle || "unknown")}</span><span className="text-muted">Movement</span><span>{titleCase(selectedAnalysis?.result?.recommendation?.camera_movement?.type || selectedShot?.camera_movement || "unknown")}</span><span className="text-muted">Confidence</span><span>{Math.round((selectedAnalysis?.result?.semantic_confidence ?? selectedShot?.confidence ?? 0) * 100)}%</span></div>
                  <p className="text-xs text-muted">Uncertainty: {selectedAnalysis?.result?.uncertainty?.reason || "No structured uncertainty record."}</p>
                </div>
              </div>
            </div>
          ) : <EmptyState icon={<Brain size={18} />} title="No panel selected" />}
        </TabsContent>

        <TabsContent value="deliver" className="grid gap-5 xl:grid-cols-[360px_1fr]">
          <section className="border border-line bg-surface p-5">
            <p className="overline mb-4">Render settings</p>
            <div className="space-y-3">
              <label className="block text-xs text-muted">Format<select className="field mt-1" value={renderSettings.format} onChange={(event) => setRenderSettings((current) => ({ ...current, format: event.target.value }))}><option value="mp4">MP4 ? H.264</option><option value="webm">WebM ? VP9</option></select></label>
              <label className="block text-xs text-muted">Resolution<select className="field mt-1" value={renderSettings.resolution} onChange={(event) => setRenderSettings((current) => ({ ...current, resolution: event.target.value }))}><option value="720p">720p draft</option><option value="1080p">1080p</option><option value="4k">4K</option></select></label>
              <label className="block text-xs text-muted">Quality<select className="field mt-1" value={renderSettings.quality} onChange={(event) => setRenderSettings((current) => ({ ...current, quality: event.target.value }))}><option value="draft">Draft</option><option value="standard">Standard</option><option value="high">High</option></select></label>
              <Button className="w-full" onClick={renderProject} disabled={!timeline?.total_frames || startingRender}><Video size={14} /> Render animatic</Button>
            </div>
            {renderJob ? <div className="mt-5 border border-line bg-background/50 p-3"><div className="flex items-center justify-between gap-2"><Badge status={renderJob.status}>{titleCase(renderJob.status)}</Badge><span className="font-mono text-[10px] text-muted">{renderJob.stage}</span></div><p className="mt-2 text-xs text-muted">{renderJob.message}</p><Progress className="mt-3" value={renderJob.progress || 0} /><div className="mt-3 flex justify-between"><span className="font-mono text-[10px] text-muted">{Math.round(renderJob.progress || 0)}%</span>{!["completed", "failed", "cancelled"].includes(renderJob.status) ? <Button size="sm" variant="outline" onClick={cancelRender}><X size={12} /> Cancel</Button> : null}</div>{renderJob.error ? <p className="mt-2 text-xs text-danger">{renderJob.error}</p> : null}</div> : null}
          </section>

          <section className="border border-line bg-surface p-5">
            <div className="mb-4 flex items-center justify-between"><p className="overline">Real exports</p><Badge>{exports.length}</Badge></div>
            {exports.length ? <div className="space-y-2">{exports.map((item) => <div key={item.id} className="flex items-center justify-between gap-3 border border-line bg-background/50 p-3"><div className="min-w-0"><p className="truncate text-sm">{item.filename}</p><p className="font-mono text-[10px] text-muted">{titleCase(item.kind)} ? {item.size_bytes} bytes</p></div><Button size="sm" variant="secondary" onClick={() => downloadRender(item)}><Download size={13} /> Download</Button></div>)}</div> : <p className="border border-dashed border-line p-5 text-sm text-muted">No rendered exports yet. Completed FFmpeg jobs will appear here with authenticated downloads.</p>}
          </section>
        </TabsContent>
      </Tabs>
    </div>
  );
}
