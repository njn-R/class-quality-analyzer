import { BadgeCheck, Gauge, Quote } from "lucide-react";

import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import type { AppConfig, DimensionKey } from "@/lib/api";
import {
  BAND_TINT,
  DIMENSION_COLOUR,
  DIMENSION_SHORT,
  DIMENSION_TEXT,
} from "@/lib/format";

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
            <p className="text-[11px] font-medium uppercase tracking-wide text-zinc-400">
              Weighted
            </p>
            <div className="mt-1.5 flex flex-wrap gap-1.5">
              {WEIGHTS.map(({ key, weight }) => (
                <span
                  key={key}
                  className="inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-[11px] font-medium"
                  style={{
                    background: DIMENSION_COLOUR[key],
                    color: DIMENSION_TEXT[key],
                  }}
                >
                  <span
                    className="h-1.5 w-1.5 rounded-full opacity-60"
                    style={{ background: DIMENSION_TEXT[key] }}
                  />
                  {DIMENSION_SHORT[key]}
                  <span className="tnum font-semibold">{weight}</span>
                </span>
              ))}
            </div>
          </div>

          <div>
            <p className="text-[11px] font-medium uppercase tracking-wide text-zinc-400">
              Bands
            </p>
            <div className="mt-1.5 grid grid-cols-4 overflow-hidden rounded-lg">
              {[...BANDS].reverse().map((band) => {
                const tint = BAND_TINT[band.key];
                return (
                  <div
                    key={band.key}
                    className="px-1.5 py-1.5 text-center"
                    style={{ background: tint.background, color: tint.text }}
                  >
                    <span className="block text-[10px] font-semibold uppercase tracking-wide opacity-60">
                      {band.low}
                    </span>
                    <span className="block text-[11px] font-medium">
                      {band.key[0].toUpperCase() + band.key.slice(1)}
                    </span>
                  </div>
                );
              })}
            </div>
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
              <dd className={value.includes("ON") ? "text-[#8B1E3F]" : "text-zinc-400"}>{value}</dd>
            </div>
          ))}
        </dl>
      </CardContent>
    </Card>
  );
}
