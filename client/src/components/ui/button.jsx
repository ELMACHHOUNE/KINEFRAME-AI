import { forwardRef } from "react";
import { Slot } from "@radix-ui/react-slot";
import { cva } from "class-variance-authority";
import { cn } from "@/lib/utils";

const buttonVariants = cva(
  "inline-flex items-center justify-center gap-2 whitespace-nowrap border font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent/60 disabled:pointer-events-none disabled:opacity-40",
  {
    variants: {
      variant: {
        primary: "border-accent bg-accent text-white hover:border-accentHover hover:bg-accentHover",
        secondary: "border-line bg-elevated text-ink hover:border-muted/50 hover:bg-surface",
        outline: "border-line bg-transparent text-ink hover:border-muted/60 hover:bg-elevated",
        ghost: "border-transparent bg-transparent text-muted hover:bg-elevated hover:text-ink",
        danger: "border-danger/40 bg-danger/10 text-danger hover:bg-danger/20",
        cyan: "border-cyan/40 bg-cyan/10 text-cyan hover:bg-cyan/20",
      },
      size: {
        default: "h-9 rounded px-4 text-sm",
        sm: "h-8 rounded px-3 text-xs",
        lg: "h-11 rounded px-6 text-sm",
        icon: "h-8 w-8 rounded",
        iconLg: "h-10 w-10 rounded",
      },
    },
    defaultVariants: { variant: "primary", size: "default" },
  },
);

export const Button = forwardRef(function Button(
  { className, variant, size, asChild = false, ...props },
  ref,
) {
  const Component = asChild ? Slot : "button";
  return <Component ref={ref} className={cn(buttonVariants({ variant, size }), className)} {...props} />;
});

export { buttonVariants };
