import { Download, FileText, Plus } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import type { ResultPayload } from "@/lib/api";
import { ACTION_LABEL, BAND_STYLE, formatMinutes } from "@/lib/format";
import { cn } from "@/lib/utils";

export function VerdictCard({
  result,
  onReport,
  onDownload,
  onNew,
}: {
  result: ResultPayload;
  onReport: () => void;
  onDownload: () => void;
  onNew: () => void;
}) {
  const { report, meta } = result;
  const band = BAND_STYLE[report.band];
  const window = meta.window_min;

  return (
    <Card className="overflow-hidden">
      <div className={cn("h-1.5 w-full", band.solid)} />
      <div className="p-5">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <Badge className={cn("font-semibold uppercase tracking-wide", band.chip)}>
                {report.verdict}
              </Badge>
              <Badge className="font-normal text-zinc-500">
                confidence: {meta.confidence}
              </Badge>
            </div>
            <div className="mt-2 flex items-baseline gap-2">
              <span className="tnum text-5xl font-semibold tracking-tight">
                {report.final_score.toFixed(1)}
              </span>
              <span className="text-sm text-zinc-400">/ 100</span>
            </div>
            <p className="mt-1 text-sm text-zinc-600">{ACTION_LABEL[report.action]}.</p>
          </div>

          <div className="text-right">
            <p className="text-[11px] uppercase tracking-wide text-zinc-400">Recording</p>
            <p className="truncate text-sm font-medium">{report.recording_id}</p>
            <p className="text-xs text-zinc-500">
              {formatMinutes(meta.duration_min)} recorded · {formatMinutes(window)} analysed
            </p>
          </div>
        </div>

        <div className="mt-4 space-y-1.5">
          {report.score_cap !== null && (
            <Constraint
              tone="red"
              label={`Capped at ${report.score_cap.toFixed(0)}`}
              reason={report.cap_reason}
            />
          )}
          {report.score_floor !== null && (
            <Constraint
              tone="amber"
              label={`Held at ${report.score_floor.toFixed(0)}`}
              reason={report.floor_reason}
            />
          )}
          {report.score_adjustment !== 0 && (
            <Constraint
              tone="violet"
              label={`Measured ${report.computed_score.toFixed(1)} · judge ${
                report.score_adjustment > 0 ? "+" : "−"
              }${Math.abs(report.score_adjustment)}`}
              reason={report.adjustment_reason}
            />
          )}
        </div>

        <div className="mt-4 flex flex-wrap items-center gap-2 border-t border-zinc-100 pt-4">
          <Button variant="outline" size="sm" onClick={onReport}>
            <FileText className="h-3.5 w-3.5" />
            Report
          </Button>
          <Button variant="ghost" size="sm" onClick={onDownload}>
            <Download className="h-3.5 w-3.5" />
            Download .md
          </Button>
          <Button variant="ghost" size="sm" className="ml-auto text-zinc-500" onClick={onNew}>
            <Plus className="h-3.5 w-3.5" />
            New analysis
          </Button>
        </div>
      </div>
    </Card>
  );
}

function Constraint({
  tone,
  label,
  reason,
}: {
  tone: "red" | "amber" | "violet";
  label: string;
  reason: string | null;
}) {
  const border = {
    red: "border-[#B91C1C]",
    amber: "border-[#C2410C]",
    violet: "border-[#BE185D]",
  }[tone];
  const text = {
    red: "text-[#991B1B]",
    amber: "text-[#9A3412]",
    violet: "text-[#9D174D]",
  }[tone];

  return (
    <details className={cn("group border-l-2 pl-3 text-xs", border)}>
      <summary className={cn("cursor-pointer list-none font-medium", text)}>
        {label}
        <span className="ml-1.5 font-normal text-zinc-400 group-open:hidden">why</span>
      </summary>
      <p className="mt-1 leading-relaxed text-zinc-600">{reason ?? "No reason recorded."}</p>
    </details>
  );
}
