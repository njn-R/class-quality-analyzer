import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import type { Dimension } from "@/lib/api";
import { DIMENSION_COLOUR, DIMENSION_SHORT } from "@/lib/format";

export function Composition({
  dimensions,
  computed,
}: {
  dimensions: Dimension[];
  computed: number;
}) {
  const total = dimensions.reduce((sum, item) => sum + item.contribution, 0) || 1;
  const unassessed = dimensions.filter((item) => !item.assessed);

  return (
    <Card>
      <CardHeader className="pb-2">
        <div className="flex items-baseline justify-between gap-3">
          <CardTitle>How the score was built</CardTitle>
          <span className="tnum text-[11px] text-zinc-400">
            measured {computed.toFixed(1)}
          </span>
        </div>
      </CardHeader>
      <CardContent>
        <div className="flex h-3 w-full overflow-hidden rounded-full bg-zinc-100">
          {dimensions.map((item) => (
            <div
              key={item.key}
              title={`${item.title} · ${item.assessed ? `${item.score?.toFixed(0)}/100 at weight ${item.weight}` : `not assessed, neutral 50 at weight ${item.weight}`} · ${item.contribution.toFixed(1)} points`}
              style={{ width: `${(item.contribution / total) * 100}%` }}
              className={item.assessed ? undefined : "hatched"}
            >
              {item.assessed && (
                <div
                  className="h-full w-full"
                  style={{ background: DIMENSION_COLOUR[item.key] }}
                />
              )}
            </div>
          ))}
        </div>

        <div className="mt-3 grid grid-cols-2 gap-x-5 gap-y-1.5 text-xs sm:grid-cols-5">
          {dimensions.map((item) => (
            <div key={item.key} className="flex items-center gap-1.5">
              <span
                className="h-2 w-2 shrink-0 rounded-sm"
                style={{
                  background: item.assessed ? DIMENSION_COLOUR[item.key] : "#E5E7EB",
                }}
              />
              <span className="truncate text-zinc-600">{DIMENSION_SHORT[item.key]}</span>
              <span className="tnum ml-auto font-medium text-zinc-700">
                {item.assessed ? item.contribution.toFixed(1) : "—"}
              </span>
            </div>
          ))}
        </div>

        {unassessed.length > 0 && (
          <p className="mt-2 text-[11px] text-zinc-400">
            {unassessed.map((item) => item.title).join(", ")} not assessed — a neutral 50
            carries its weight.
          </p>
        )}
      </CardContent>
    </Card>
  );
}
