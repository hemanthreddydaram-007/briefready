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
        "relative w-full rounded-[12px] border p-4 text-sm",
        variant === "default" && "border-[#E6E8EF] bg-white text-[#171923]",
        variant === "warning" && "border-[#B7791F]/35 bg-[#FFFBEB] text-[#78350F]",
        variant === "destructive" && "border-[#C24145]/35 bg-[#FEF2F2] text-[#991B1B]",
        className
      )}
      {...props}
    />
  )
);
Alert.displayName = "Alert";
