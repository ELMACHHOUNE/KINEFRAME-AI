import { cn } from "@/lib/utils";

export function Progress({ value = 0, className, tone = "accent" }) {
  const width = Math.max(0, Math.min(100, value));
  const color = tone === "cyan" ? "bg-cyan" : tone === "success" ? "bg-success" : "bg-accent";
  return (
    <div className={cn("h-1 w-full overflow-hidden bg-line/70", className)}>
      <div className={cn("h-full transition-[width] duration-500", color)} style={{ width: `${width}%` }} />
    </div>
  );
}
