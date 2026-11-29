import { ArrowLeft, Download, Printer } from "lucide-react";

import { Button } from "@/components/ui/button";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import type { Evidence, ResultPayload } from "@/lib/api";
import {
  ACTION_LABEL,
  BAND_STYLE,
  formatClock,
  formatMinutes,
  formatValue,
} from "@/lib/format";
import { cn } from "@/lib/utils";

export function ReportView({
  result,
  onBack,
  onDownload,
}: {
  result: ResultPayload;
  onBack: () => void;
  onDownload: () => void;
}) {
  const { report, meta } = result;
  const band = BAND_STYLE[report.band];
  const unassessed = result.dimensions.filter((item) => !item.assessed);
  const generated = new Date(report.generated_at).toLocaleDateString(undefined, {
    day: "numeric",
    month: "short",
    year: "numeric",
  });

  return (
    <div className="mx-auto max-w-3xl">
      <div className="no-print mb-4 flex items-center justify-between">
        <Button variant="ghost" size="sm" onClick={onBack}>
          <ArrowLeft className="h-3.5 w-3.5" />
          Dashboard
        </Button>
        <div className="flex gap-2">
          <Button variant="outline" size="sm" onClick={onDownload}>
            <Download className="h-3.5 w-3.5" />
            Download .md
          </Button>
          <Button size="sm" onClick={() => window.print()}>
            <Printer className="h-3.5 w-3.5" />
            Print
          </Button>
        </div>
      </div>

      <article className="print-page rounded-xl border border-zinc-200 bg-white px-10 py-9 shadow-sm">
        <header className="flex items-start justify-between gap-6">
          <div className="min-w-0">
            <p className="text-[11px] font-medium uppercase tracking-widest text-zinc-400">
              Class quality assessment
            </p>
            <h1 className="mt-1 truncate text-2xl font-semibold tracking-tight">
              {report.recording_id}
            </h1>
            <p className="mt-1 text-sm text-zinc-500">
              {formatMinutes(meta.duration_min)} recorded · {formatMinutes(meta.window_min)}{" "}
              analysed · confidence {meta.confidence}
            </p>
          </div>
          <div className="text-right">
            <div className={cn("tnum text-4xl font-semibold", band.text)}>
              {report.final_score.toFixed(1)}
            </div>
            <div className={cn("text-[11px] font-semibold uppercase tracking-wide", band.text)}>
              {report.verdict}
            </div>
            <div className="text-[11px] text-zinc-400">{ACTION_LABEL[report.action]}</div>
          </div>
        </header>

        <div className="mt-6 border-t border-zinc-200 pt-5">
          <p className="text-[15px] leading-relaxed text-zinc-700">{report.summary}</p>
        </div>

        {report.score_cap !== null && (
          <p className="mt-4 border-l-2 border-[#D0584F] pl-3 text-xs leading-relaxed text-[#9E3B34]">
            <span className="font-semibold">Capped at {report.score_cap.toFixed(0)}.</span>{" "}
            {report.cap_reason}
          </p>
        )}
        {report.score_floor !== null && (
          <p className="mt-2 border-l-2 border-[#C98A2E] pl-3 text-xs leading-relaxed text-[#8A5A14]">
            <span className="font-semibold">Held at {report.score_floor.toFixed(0)}.</span>{" "}
            {report.floor_reason}
          </p>
        )}
        {report.score_adjustment !== 0 && (
          <p className="mt-2 border-l-2 border-[#B08AA8] pl-3 text-xs leading-relaxed text-[#7A5470]">
            <span className="font-semibold">
              Measured {report.computed_score.toFixed(1)}; the judge moved it{" "}
              {report.score_adjustment > 0 ? "+" : "−"}
              {Math.abs(report.score_adjustment)}.
            </span>{" "}
            {report.adjustment_reason}
          </p>
        )}

        <section className="mt-7">
          <h2 className="text-xs font-semibold uppercase tracking-widest text-zinc-400">
            Dimensions
          </h2>
          <Table className="mt-3">
            <TableHeader>
              <TableRow>
                <TableHead>Dimension</TableHead>
                <TableHead className="text-right">Score</TableHead>
                <TableHead className="text-right">Weight</TableHead>
                <TableHead className="text-right">Contribution</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {[...result.dimensions]
                .sort((a, b) => b.weight - a.weight)
                .map((item) => (
                  <TableRow key={item.key}>
                    <TableCell className={item.assessed ? undefined : "text-zinc-500"}>
                      {item.title}
                    </TableCell>
                    <TableCell className="tnum text-right">
                      {item.assessed ? Math.round(item.score ?? 0) : "—"}
                    </TableCell>
                    <TableCell className="tnum text-right text-zinc-400">
                      {item.weight}
                    </TableCell>
                    <TableCell className="tnum text-right">
                      {item.assessed ? item.contribution.toFixed(1) : "neutral 50"}
                    </TableCell>
                  </TableRow>
                ))}
            </TableBody>
          </Table>
          {unassessed.length > 0 && (
            <p className="mt-2 text-[11px] text-zinc-400">
              {unassessed.map((item) => item.title).join(", ")} was not assessed; a neutral
              50 carries its weight so the score cannot reward or punish missing media.
            </p>
          )}
        </section>

        <section className="mt-7">
          <h2 className="text-xs font-semibold uppercase tracking-widest text-zinc-400">
            Findings
          </h2>
          <div className="mt-4 space-y-5">
            {report.observations.map((observation, index) => (
              <div key={index} className="print-break">
                <h3 className="text-sm font-semibold">
                  {observation.direction === "strength"
                    ? "▲ "
                    : observation.direction === "weakness"
                      ? "▼ "
                      : "• "}
                  {observation.title}
                </h3>
                <p className="mt-1 text-sm leading-relaxed text-zinc-600">
                  {observation.detail}
                </p>
                <div className="mt-1.5 space-y-0.5">
                  {observation.evidence.map((evidence, evidenceIndex) => (
                    <p
                      key={evidenceIndex}
                      className="font-mono text-[11px] leading-relaxed text-zinc-500"
                    >
                      {evidenceLine(evidence)}
                    </p>
                  ))}
                </div>
              </div>
            ))}
          </div>
        </section>

        {report.limitations.length > 0 && (
          <section className="mt-7 border-t border-zinc-200 pt-4">
            <h2 className="text-xs font-semibold uppercase tracking-widest text-zinc-400">
              What this analysis could not see
            </h2>
            <ul className="mt-2 space-y-1 text-xs leading-relaxed text-zinc-600">
              {report.limitations.map((line, index) => (
                <li key={index}>• {line}</li>
              ))}
            </ul>
          </section>
        )}

        <footer className="mt-8 border-t border-zinc-200 pt-4 text-[11px] leading-relaxed text-zinc-400">
          Scores are measured locally by a deterministic rubric.{" "}
          {meta.used_llm
            ? "The language model wrote the prose and may move the score by up to ±10 points with a stated reason."
            : "The language model was unavailable, so this report uses measured signals only."}{" "}
          Generated {generated} · evidence pack v{meta.evidence_pack_version}.
        </footer>
      </article>
    </div>
  );
}

function evidenceLine(evidence: Evidence): string {
  if (evidence.kind === "metric") {
    return `${evidence.metric} = ${formatValue(evidence.value)} — ${evidence.text}`;
  }
  return `${formatClock(evidence.timestamp_s)} — “${evidence.text}”`;
}
