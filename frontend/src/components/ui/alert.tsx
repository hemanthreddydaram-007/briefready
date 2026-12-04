import * as React from "react";
import { cn } from "@/lib/utils";

export interface AlertProps extends React.HTMLAttributes<HTMLDivElement> {
  variant?: "default" | "warning" | "destructive";
}

export const Alert = React.forwardRef<HTMLDivElement, AlertProps>(
  ({ className, variant = "default", ...props }, ref) => (
    <div
      ref={ref}
      role="alert"
      className={cn(
        "relative w-full rounded-lg border p-4 text-sm",
        variant === "default" && "border-border bg-muted/50 text-foreground",
        variant === "warning" && "border-amber-600/50 bg-amber-50 text-amber-950",
        variant === "destructive" && "border-destructive/50 bg-red-50 text-red-950",
        className
      )}
      {...props}
    />
  )
);
Alert.displayName = "Alert";
