import { useState } from "react";
import { Brain, RotateCcw, Save, Timer, WandSparkles } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input, Label, Select, Textarea } from "@/components/ui/input";
import { Badge } from "@/components/ui/badge";
import { CAMERA_ANGLES, CAMERA_MOVEMENTS, SHOT_SIZES, TRANSITIONS, formatDuration, titleCase } from "@/lib/utils";

export function ShotInspector({ shot, onSave, onAnalyzePanel, onSuggestCamera, onSuggestDuration }) {
  const [draft, setDraft] = useState(() => ({ ...shot }));
  const [saving, setSaving] = useState(false);

  function update(field, value) {
    setDraft((current) => ({ ...current, [field]: value }));
  }

  async function save(event) {
    event.preventDefault();
    setSaving(true);
    try {
      await onSave(shot.id, {
        name: draft.name,
        shot_size: draft.shot_size,
        camera_angle: draft.camera_angle,
        duration_frames: Number(draft.duration_frames),
        camera_movement: draft.camera_movement,
        transition_out: { type: draft.transition_out?.type || "cut", duration_frames: Number(draft.transition_out?.duration_frames || 0) },
        review_status: draft.review_status,
        description: draft.description || "",
      });
    } finally {
      setSaving(false);
    }
  }

  return (
    <form key={shot.id} className="space-y-4" onSubmit={save}>
      <div className="flex items-start justify-between gap-3">
        <div><p className="overline">Shot inspector</p><h2 className="mt-1 font-display text-base font-semibold">Shot {shot.order + 1}</h2></div>
        <Badge status={shot.analysis_status || shot.review_status}>{titleCase(shot.review_status || "pending")}</Badge>
      </div>

      <div><Label>Name</Label><Input value={draft.name || ""} onChange={(event) => update("name", event.target.value)} maxLength={120} /></div>

      <div className="grid grid-cols-2 gap-3">
        <div><Label>Shot size</Label><Select value={draft.shot_size} onChange={(event) => update("shot_size", event.target.value)}>{SHOT_SIZES.map((value) => <option key={value} value={value}>{titleCase(value)}</option>)}</Select></div>
        <div><Label>Camera angle</Label><Select value={draft.camera_angle} onChange={(event) => update("camera_angle", event.target.value)}>{CAMERA_ANGLES.map((value) => <option key={value} value={value}>{titleCase(value)}</option>)}</Select></div>
      </div>

      <div className="grid grid-cols-2 gap-3">
        <div><Label>Duration frames</Label><Input type="number" min={1} max={24000} value={draft.duration_frames || 1} onChange={(event) => update("duration_frames", event.target.value)} /><p className="mt-1 text-[11px] text-muted">{formatDuration(Number(draft.duration_frames || 1), 24)} at 24 fps</p></div>
        <div><Label>Movement</Label><Select value={draft.camera_movement} onChange={(event) => update("camera_movement", event.target.value)}>{CAMERA_MOVEMENTS.map((value) => <option key={value} value={value}>{titleCase(value)}</option>)}</Select></div>
      </div>

      <div className="grid grid-cols-2 gap-3">
        <div><Label>Transition</Label><Select value={draft.transition_out?.type || "cut"} onChange={(event) => update("transition_out", { ...(draft.transition_out || {}), type: event.target.value })}>{TRANSITIONS.map((value) => <option key={value} value={value}>{titleCase(value)}</option>)}</Select></div>
        <div><Label>Transition frames</Label><Input type="number" min={0} max={96} value={draft.transition_out?.duration_frames || 0} onChange={(event) => update("transition_out", { ...(draft.transition_out || {}), duration_frames: Number(event.target.value) })} /></div>
      </div>

      <div><Label>Review</Label><Select value={draft.review_status || "pending"} onChange={(event) => update("review_status", event.target.value)}><option value="pending">Pending</option><option value="accepted">Accepted</option><option value="rejected">Rejected</option><option value="modified">Modified</option></Select></div>
      <div><Label>AI notes</Label><Textarea value={draft.description || ""} onChange={(event) => update("description", event.target.value)} maxLength={2000} className="min-h-24" /></div>

      <div className="flex flex-wrap gap-2 border-t border-line pt-4">
        <Button type="submit" size="sm" disabled={saving}><Save size={13} /> {saving ? "Saving..." : "Save shot"}</Button>
        <Button type="button" variant="secondary" size="sm" onClick={() => onSuggestCamera(shot.id)}><WandSparkles size={13} /> Suggest camera</Button>
        <Button type="button" variant="secondary" size="sm" onClick={() => onSuggestDuration(shot.id)}><Timer size={13} /> Suggest duration</Button>
        <Button type="button" variant="secondary" size="sm" onClick={() => onAnalyzePanel(shot.panel_id)}><Brain size={13} /> Re-analyze</Button>
        <Button type="button" variant="ghost" size="sm" onClick={() => setDraft({ ...shot })}><RotateCcw size={13} /></Button>
      </div>
    </form>
  );
}
