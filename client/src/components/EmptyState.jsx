import { cn } from "@/lib/utils";

export function EmptyState({ icon, title, description, action, className }) {
  return (
    <div className={cn("border border-dashed border-line bg-surface/40 px-6 py-12 text-center", className)}>
      {icon ? <div className="mx-auto mb-4 flex h-11 w-11 items-center justify-center border border-line bg-elevated text-accentHover">{icon}</div> : null}
      <h2 className="font-display text-lg font-semibold">{title}</h2>
      {description ? <p className="mx-auto mt-2 max-w-md text-sm text-muted">{description}</p> : null}
      {action ? <div className="mt-5 flex justify-center">{action}</div> : null}
    </div>
  );
}
