import * as React from "react";
import { cva, type VariantProps } from "class-variance-authority";
import { cn } from "@/lib/utils";

const buttonVariants = cva(
  "inline-flex items-center justify-center whitespace-nowrap rounded-[8px] text-sm font-medium transition-colors duration-150 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#5955D9] focus-visible:ring-offset-2 focus-visible:ring-offset-[#F7F8FA] disabled:pointer-events-none disabled:opacity-50",
  {
    variants: {
      variant: {
        default: "bg-[#5955D9] text-white shadow-sm hover:bg-[#4A46C7]",
        outline: "border border-[#E6E8EF] bg-white text-[#171923] hover:bg-[#F7F8FA] hover:border-[#D0D5DD]",
        secondary: "bg-[#F1F3F7] text-[#171923] hover:bg-[#E6E8EF]",
        ghost: "text-[#667085] hover:bg-[#F1F3F7] hover:text-[#171923]",
        destructive: "bg-[#C24145] text-white hover:bg-[#A8363A]",
      },
      size: {
        default: "h-10 px-4 py-2",
        sm: "min-h-[36px] rounded-[8px] px-3 text-xs",
        lg: "h-11 rounded-[8px] px-6",
      },
    },
    defaultVariants: {
      variant: "default",
      size: "default",
    },
  }
);

export interface ButtonProps
  extends React.ButtonHTMLAttributes<HTMLButtonElement>,
    VariantProps<typeof buttonVariants> {}

export const Button = React.forwardRef<HTMLButtonElement, ButtonProps>(
  ({ className, variant, size, ...props }, ref) => (
    <button
      ref={ref}
      className={cn(buttonVariants({ variant, size, className }))}
      {...props}
    />
  )
);
Button.displayName = "Button";
