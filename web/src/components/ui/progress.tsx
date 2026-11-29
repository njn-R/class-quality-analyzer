import type * as React from "react";

import { cn } from "@/lib/utils";

export function Progress({
  value,
  className,
  indicatorClassName,
  indicatorStyle,
}: {
  value: number;
  className?: string;
  indicatorClassName?: string;
  indicatorStyle?: React.CSSProperties;
}) {
  return (
    <div className={cn("h-2 w-full overflow-hidden rounded-full bg-zinc-100", className)}>
      <div
        className={cn("h-full rounded-full bg-[#ADEBB3] transition-all", indicatorClassName)}
        style={{ width: `${Math.min(100, Math.max(0, value))}%`, ...indicatorStyle }}
      />
    </div>
  );
}
