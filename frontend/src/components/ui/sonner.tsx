"use client";

import * as React from "react";
import * as SonnerPrimitive from "sonner";
import { cn } from "@/lib/utils";

export { SonnerPrimitive };

const Toaster = React.forwardRef<
  React.ElementRef<typeof SonnerPrimitive.Toaster>,
  React.ComponentPropsWithoutRef<typeof SonnerPrimitive.Toaster>
>(({ className, ...props }, ref) => (
  <SonnerPrimitive.Toaster
    ref={ref}
    className={cn(
      "top-0 flex flex-col items-center gap-2 pointer-events-auto sm:bottom-0 sm:flex-col sm:items-end sm:pointer-events-none",
      className
    )}
    {...props}
  />
));
Toaster.displayName = "Toaster";

export function useToast() {
  return {
    toast: SonnerPrimitive.toast,
  };
}

export const toaster = SonnerPrimitive.toast;

export { Toaster };
