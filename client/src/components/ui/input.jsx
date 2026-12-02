import { forwardRef } from "react";
import { cn } from "@/lib/utils";

export const Input = forwardRef(function Input({ className, ...props }, ref) {
  return <input ref={ref} className={cn("field", className)} {...props} />;
});

export const Textarea = forwardRef(function Textarea({ className, ...props }, ref) {
  return <textarea ref={ref} className={cn("field-area min-h-24", className)} {...props} />;
});

export const Select = forwardRef(function Select({ className, children, ...props }, ref) {
  return (
    <select ref={ref} className={cn("field appearance-none", className)} {...props}>
      {children}
    </select>
  );
});

export function Label({ className, children, ...props }) {
  return (
    <label className={cn("mb-1.5 block text-xs font-medium text-muted", className)} {...props}>
      {children}
    </label>
  );
}
