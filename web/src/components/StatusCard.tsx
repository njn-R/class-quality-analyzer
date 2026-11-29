import { Card, CardContent } from "@/components/ui/card";
import type { JobStatus } from "@/lib/api";

export function StatusCard({ job }: { job: JobStatus | null }) {
  return (
    <Card>
      <CardContent className="p-6">
        <div className="flex items-baseline justify-between">
          <h2 className="text-sm font-semibold">{job?.stage ?? "Queued"}</h2>
          <span className="tnum text-sm text-zinc-500">{Math.round(job?.elapsed_s ?? 0)}s</span>
        </div>
        <div className="mt-3 h-1.5 overflow-hidden rounded-full bg-zinc-100">
          <div className="indeterminate h-full w-1/3 rounded-full bg-zinc-900" />
        </div>
        <p className="mt-4 text-xs leading-relaxed text-zinc-500">
          Runs in the background, so this page stays responsive. The model adds
          15–60 seconds; a recording with video takes longer.
        </p>
        <p className="mt-2 truncate text-[11px] text-zinc-400">{job?.label}</p>
      </CardContent>
    </Card>
  );
}
