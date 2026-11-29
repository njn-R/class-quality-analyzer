import { Composition } from "@/components/Composition";
import { DimensionsCard, LimitsCard } from "@/components/DimensionsCard";
import { Findings } from "@/components/Findings";
import { TalkTimeline } from "@/components/TalkTimeline";
import { VerdictCard } from "@/components/VerdictCard";
import type { ResultPayload } from "@/lib/api";

export function Dashboard({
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
  const windowMin = result.meta.window_min ?? result.meta.duration_min;

  return (
    <div className="grid gap-5 lg:grid-cols-3">
      <div className="space-y-5 lg:col-span-2">
        <VerdictCard
          result={result}
          onReport={onReport}
          onDownload={onDownload}
          onNew={onNew}
        />
        <Composition
          dimensions={result.dimensions}
          computed={result.report.computed_score}
        />
        {result.timeline.length > 0 && (
          <TalkTimeline rows={result.timeline} windowMin={windowMin} />
        )}
        <Findings result={result} />
      </div>
      <div className="space-y-5">
        <DimensionsCard
          dimensions={result.dimensions}
          usedLlm={result.meta.used_llm}
        />
        <LimitsCard limitations={result.report.limitations} />
      </div>
    </div>
  );
}
