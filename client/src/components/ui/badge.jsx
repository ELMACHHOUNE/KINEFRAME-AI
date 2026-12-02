import { cn, statusTone } from "@/lib/utils";

const tones = {
  success: "border-success/30 bg-success/10 text-success",
  cyan: "border-cyan/30 bg-cyan/10 text-cyan",
  danger: "border-danger/30 bg-danger/10 text-danger",
  amber: "border-amber/30 bg-amber/10 text-amber",
  accent: "border-accent/30 bg-accent/10 text-accentHover",
  muted: "border-line bg-elevated text-muted",
};

export function Badge({ children, tone = "muted", status, className }) {
  const resolved = status ? statusTone(status) : tone;
  return (
    <span className={cn("inline-flex items-center gap-1.5 border px-2 py-0.5 font-mono text-[10px] uppercase tracking-wider", tones[resolved] || tones.muted, className)}>
      {children}
    </span>
  );
}
