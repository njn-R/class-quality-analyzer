import { BadgeCheck, Gauge, Quote } from "lucide-react";

import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import type { AppConfig, DimensionKey } from "@/lib/api";
import { BAND_STYLE, DIMENSION_COLOUR, DIMENSION_SHORT } from "@/lib/format";

const BANDS: { key: "excellent" | "good" | "average" | "poor"; low: string }[] = [
  { key: "excellent", low: "80+" },
  { key: "good", low: "65+" },
  { key: "average", low: "50+" },
  { key: "poor", low: "below 50" },
];

const WEIGHTS: { key: DimensionKey; weight: number }[] = [
  { key: "participation", weight: 28 },
  { key: "instruction", weight: 24 },
  { key: "technical", weight: 20 },
  { key: "rapport", weight: 16 },
  { key: "delivery", weight: 12 },
];

const POINTS = [
  {
    icon: Gauge,
    title: "A band and a score",
    line: "Poor, Average, Good or Excellent — from measured signals.",
  },
  {
    icon: BadgeCheck,
    title: "Five dimensions",
    line: "Weighted; each one shows the signals behind it.",
  },
  {
    icon: Quote,
    title: "Evidence, not adjectives",
    line: "Every finding cites a measurement or a timestamp.",
  },
];

export function HowItWorks({ config }: { config: AppConfig | null }) {
  return (
    <div className="space-y-5">
      <Card>
        <CardHeader className="pb-2">
          <CardTitle>How a class is scored</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="divide-y divide-zinc-100">
            {POINTS.map((point) => (
              <div key={point.title} className="flex gap-3 py-3 first:pt-1 last:pb-1">
                <point.icon className="mt-0.5 h-4 w-4 shrink-0 text-zinc-400" />
                <div>
                  <p className="text-sm font-medium">{point.title}</p>
                  <p className="text-xs text-zinc-500">{point.line}</p>
                </div>
              </div>
            ))}
          </div>

          <div>
            <p className="mb-2 text-[11px] font-medium uppercase tracking-wide text-zinc-400">
              Dimensions
            </p>
            <div className="space-y-2">
              {WEIGHTS.map((item) => (
                <div key={item.key} className="flex items-center gap-3 text-xs">
                  <span className="w-28 text-zinc-600">{DIMENSION_SHORT[item.key]}</span>
                  <span className="h-1.5 flex-1 rounded-full bg-zinc-100">
                    <span
                      className="block h-1.5 rounded-full"
                      style={{
                        width: `${(item.weight / 28) * 100}%`,
                        background: DIMENSION_COLOUR[item.key],
                      }}
                    />
                  </span>
                  <span className="tnum w-6 text-right text-zinc-500">{item.weight}</span>
                </div>
              ))}
            </div>
          </div>

          <div className="flex flex-wrap gap-1.5">
            {BANDS.map((band) => (
              <Badge key={band.key} className={BAND_STYLE[band.key].chip}>
                {band.key[0].toUpperCase() + band.key.slice(1)} · {band.low}
              </Badge>
            ))}
          </div>
        </CardContent>
      </Card>

      <PrivacyCard config={config} />
    </div>
  );
}

export function PrivacyCard({ config }: { config: AppConfig | null }) {
  const rows: [string, string][] = [
    ["Video", "never leaves"],
    ["Transcript", "never leaves"],
    ["Audio", config?.asr_available ? "speech-to-text is ON" : "never leaves"],
    ["Numbers + excerpts", config?.model ? "to the judge" : "nowhere"],
  ];

  return (
    <Card>
      <CardContent className="p-5">
        <p className="text-[11px] font-medium uppercase tracking-wide text-zinc-400">
          What leaves this machine
        </p>
        <dl className="mt-2 space-y-1.5 text-xs">
          {rows.map(([label, value]) => (
            <div key={label} className="flex justify-between gap-4">
              <dt className="text-zinc-600">{label}</dt>
              <dd className={value.includes("ON") ? "text-red-600" : "text-zinc-400"}>{value}</dd>
            </div>
          ))}
        </dl>
      </CardContent>
    </Card>
  );
}
