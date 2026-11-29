import {
  Accordion,
  AccordionContent,
  AccordionItem,
  AccordionTrigger,
} from "@/components/ui/accordion";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import type { DimensionKey, Evidence, ResultPayload } from "@/lib/api";
import { DIMENSION_TITLE, formatClock, formatValue } from "@/lib/format";
import { cn } from "@/lib/utils";

const MARK = {
  strength: { glyph: "▲", colour: "text-emerald-600" },
  weakness: { glyph: "▼", colour: "text-red-500" },
  neutral: { glyph: "•", colour: "text-zinc-400" },
} as const;

export function Findings({ result }: { result: ResultPayload }) {
  const observations = result.report.observations;

  return (
    <Card>
      <CardHeader className="pb-1">
        <div className="flex items-baseline justify-between gap-3">
          <CardTitle>Findings</CardTitle>
          <span className="text-[11px] text-zinc-400">
            {observations.length} anchored
          </span>
        </div>
      </CardHeader>
      <CardContent>
        {result.meta.judge_error && (
          <p className="mb-2 rounded-md border border-zinc-200 bg-zinc-50 px-3 py-2 text-xs text-zinc-600">
            The model was unavailable, so these come from measured signals only.
          </p>
        )}

        <Accordion type="single" collapsible className="mt-1">
          {observations.map((observation, index) => (
            <AccordionItem
              key={index}
              value={String(index)}
              className="last:border-0"
            >
              <AccordionTrigger className="py-3">
                <div className="flex min-w-0 flex-1 items-center gap-2.5">
                  <span className={cn("text-[11px]", MARK[observation.direction].colour)}>
                    {MARK[observation.direction].glyph}
                  </span>
                  <span className="min-w-0 flex-1 truncate text-sm font-medium">
                    {observation.title}
                  </span>
                  <span className="hidden shrink-0 text-[11px] text-zinc-400 md:block">
                    {shortDimension(observation.dimension)}
                  </span>
                  {observation.evidence[0] && (
                    <EvidenceChip
                      evidence={observation.evidence[0]}
                      className="hidden shrink-0 lg:block"
                    />
                  )}
                </div>
              </AccordionTrigger>
              <AccordionContent className="pl-6">
                <p className="text-sm leading-relaxed text-zinc-600">{observation.detail}</p>
                <div className="mt-2.5 space-y-1.5">
                  {observation.evidence.map((evidence, evidenceIndex) => (
                    <div key={evidenceIndex} className="flex flex-wrap items-baseline gap-2 text-xs">
                      <EvidenceChip evidence={evidence} />
                      <span className="min-w-0 text-zinc-500">{evidence.text}</span>
                    </div>
                  ))}
                </div>
                <p className="mt-2 text-[11px] text-zinc-400 md:hidden">
                  {DIMENSION_TITLE[observation.dimension]}
                </p>
              </AccordionContent>
            </AccordionItem>
          ))}
        </Accordion>

        {result.meta.dropped.length > 0 && (
          <p className="mt-2 text-[11px] text-zinc-400">
            {result.meta.dropped.length} claim(s) withheld — no measurement or timestamp.
          </p>
        )}
      </CardContent>
    </Card>
  );
}

function EvidenceChip({
  evidence,
  className,
}: {
  evidence: Evidence;
  className?: string;
}) {
  if (evidence.kind === "metric") {
    return (
      <code
        className={cn(
          "max-w-[22rem] truncate rounded bg-zinc-100 px-1.5 py-0.5 font-mono text-[11px] text-zinc-700",
          className,
        )}
      >
        {shortMetric(evidence.metric)} = {formatValue(evidence.value)}
      </code>
    );
  }
  return (
    <code
      className={cn(
        "max-w-[22rem] truncate rounded bg-zinc-100 px-1.5 py-0.5 font-mono text-[11px] text-zinc-700",
        className,
      )}
    >
      {formatClock(evidence.timestamp_s)} · “{evidence.text}”
    </code>
  );
}

function shortMetric(metric: string): string {
  const parts = metric.split(".");
  return parts.length > 1 ? parts[parts.length - 1] : metric;
}

function shortDimension(dimension: DimensionKey): string {
  return DIMENSION_TITLE[dimension].replace(" (ICAP)", "").replace(" & Responsiveness", "");
}
