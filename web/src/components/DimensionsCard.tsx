import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import type { Dimension } from "@/lib/api";
import { DIMENSION_COLOUR } from "@/lib/format";
import { cn } from "@/lib/utils";

export function DimensionsCard({
  dimensions,
  usedLlm,
}: {
  dimensions: Dimension[];
  usedLlm: boolean;
}) {
  const sorted = [...dimensions].sort((a, b) => b.weight - a.weight);

  return (
    <Card>
      <CardHeader className="pb-2">
        <div className="flex items-baseline justify-between">
          <CardTitle>Dimensions</CardTitle>
          <span className="text-[11px] text-zinc-400">score · weight</span>
        </div>
      </CardHeader>
      <CardContent>
        <div className="space-y-3">
          {sorted.map((item) => (
            <div key={item.key}>
              <div className="flex items-baseline justify-between gap-3 text-xs">
                <span className="truncate font-medium">{item.title}</span>
                <span className="tnum shrink-0 text-zinc-500">
                  {item.assessed ? Math.round(item.score ?? 0) : "—"}
                  <span className="ml-1 text-zinc-400">w{item.weight}</span>
                </span>
              </div>
              <div
                className={cn(
                  "mt-1.5 h-2 rounded-full bg-zinc-100",
                  !item.assessed && "hatched",
                )}
              >
                {item.assessed && (
                  <div
                    className="h-2 rounded-full"
                    style={{
                      width: `${item.score ?? 0}%`,
                      background: DIMENSION_COLOUR[item.key],
                    }}
                  />
                )}
              </div>
              {!item.assessed && (
                <p className="mt-1 text-[10px] text-zinc-400">not assessed</p>
              )}
            </div>
          ))}
        </div>

        <details className="mt-4 border-t border-zinc-100 pt-3">
          <summary className="cursor-pointer text-[11px] text-zinc-500">Signals used</summary>
          <ul className="mt-2 space-y-1 text-[11px] leading-relaxed text-zinc-500">
            {sorted.map((item) => (
              <li key={item.key}>
                <span className="font-medium text-zinc-600">{item.title}: </span>
                {item.signals.length ? item.signals.join(", ") : "none"}
              </li>
            ))}
          </ul>
        </details>

        <p className="mt-3 border-t border-zinc-100 pt-3 text-[11px] leading-relaxed text-zinc-400">
          Scores are measured locally.{" "}
          {usedLlm ? "The model writes the prose and may move the score by up to ±10." : "No model was used for this run."}
        </p>
      </CardContent>
    </Card>
  );
}

export function LimitsCard({ limitations }: { limitations: string[] }) {
  if (limitations.length === 0) return null;

  return (
    <Card>
      <CardHeader className="pb-2">
        <div className="flex items-baseline justify-between">
          <CardTitle>What this could not see</CardTitle>
          <span className="text-[11px] text-zinc-400">{limitations.length}</span>
        </div>
      </CardHeader>
      <CardContent>
        <ul className="space-y-1.5 text-[11px] leading-relaxed text-zinc-600">
          {limitations.map((line, index) => (
            <li key={index} className="flex gap-1.5">
              <span className="text-zinc-300">•</span>
              <span>{line}</span>
            </li>
          ))}
        </ul>
      </CardContent>
    </Card>
  );
}
