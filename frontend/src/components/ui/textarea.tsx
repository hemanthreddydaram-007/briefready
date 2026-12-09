import * as React from "react";
import { cn } from "@/lib/utils";

export type TextareaProps = React.TextareaHTMLAttributes<HTMLTextAreaElement>;

export const Textarea = React.forwardRef<HTMLTextAreaElement, TextareaProps>(
  ({ className, ...props }, ref) => (
    <textarea
      ref={ref}
      className={cn(
        "flex min-h-[180px] w-full rounded-[10px] border border-[#E6E8EF] bg-white px-3.5 py-3 text-sm text-[#171923] placeholder:text-[#667085]/75 transition-colors focus-visible:border-[#5955D9] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#5955D9]/25 disabled:cursor-not-allowed disabled:opacity-50",
        className
      )}
      {...props}
    />
  )
);
Textarea.displayName = "Textarea";
