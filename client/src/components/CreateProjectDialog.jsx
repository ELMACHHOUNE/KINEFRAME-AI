import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useQueryClient } from "@tanstack/react-query";
import { Film, Sparkles } from "lucide-react";
import { toast } from "sonner";
import { api } from "@/lib/api";
import { errorMessage } from "@/lib/utils";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { Input, Label, Textarea } from "@/components/ui/input";

export function CreateProjectDialog({ trigger }) {
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  async function onSubmit(event) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const payload = {
      title: form.get("title")?.toString().trim() || "Untitled project",
      description: form.get("description")?.toString() || "",
      settings: { aspect_ratio: form.get("aspect_ratio"), pacing: form.get("pacing"), fps: 24, resolution: "1080p" },
      with_demo_content: form.get("with_demo_content") === "on",
    };
    setBusy(true);
    try {
      const { data } = await api.post("/projects", payload);
      await queryClient.invalidateQueries({ queryKey: ["projects"] });
      await queryClient.invalidateQueries({ queryKey: ["dashboard"] });
      toast.success("Project created");
      setOpen(false);
      navigate(`/app/projects/${data.id}`);
    } catch (error) {
      toast.error(errorMessage(error, "Could not create project"));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        {trigger || <Button><Film size={15} /> New project</Button>}
      </DialogTrigger>
      <DialogContent>
        <DialogHeader>
          <DialogTitle className="font-display text-xl">Create a new animatic</DialogTitle>
          <DialogDescription>Start with a blank storyboard or a seeded cinematic demo project.</DialogDescription>
        </DialogHeader>
        <form className="space-y-4" onSubmit={onSubmit}>
          <div>
            <Label htmlFor="project-title">Title</Label>
            <Input id="project-title" name="title" placeholder="The Last Frame" autoFocus required maxLength={120} />
          </div>
          <div>
            <Label htmlFor="project-description">Description</Label>
            <Textarea id="project-description" name="description" placeholder="Optional short description" maxLength={2000} />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <Label htmlFor="aspect-ratio">Aspect ratio</Label>
              <select id="aspect-ratio" name="aspect_ratio" className="field" defaultValue="16:9">
                <option value="16:9">16:9</option>
                <option value="9:16">9:16</option>
                <option value="1:1">1:1</option>
                <option value="4:3">4:3</option>
                <option value="2.39:1">2.39:1</option>
              </select>
            </div>
            <div>
              <Label htmlFor="pacing">Pacing</Label>
              <select id="pacing" name="pacing" className="field" defaultValue="cinematic">
                <option value="cinematic">Cinematic</option>
                <option value="dramatic">Dramatic</option>
                <option value="documentary">Documentary</option>
                <option value="fast_action">Fast action</option>
                <option value="artistic_slow">Artistic slow</option>
              </select>
            </div>
          </div>
          <label className="flex items-center gap-2 border border-line bg-background/50 px-3 py-2 text-sm text-muted">
            <input type="checkbox" name="with_demo_content" />
            <Sparkles size={14} className="text-accentHover" /> Start with real seeded demo content
          </label>
          <div className="flex justify-end gap-2 border-t border-line pt-4">
            <Button type="button" variant="outline" onClick={() => setOpen(false)}>Cancel</Button>
            <Button type="submit" disabled={busy}>{busy ? "Creating..." : "Create project"}</Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  );
}
