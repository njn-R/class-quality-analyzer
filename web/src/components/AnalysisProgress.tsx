import { useEffect, useState } from "react";
import { Check, Coffee, Loader2 } from "lucide-react";

import { Card, CardContent } from "@/components/ui/card";
import type { JobStatus } from "@/lib/api";
import { cn } from "@/lib/utils";

type Step = {
  key: string;
  label: string;
  hint: string;
  tint: string;
  ink: string;
  lines: string[];
};

const STEPS: Step[] = [
  {
    key: "wake",
    label: "Send the files",
    hint: "then wake the server",
    tint: "#EEF1F6",
    ink: "#3F4A5A",
    lines: [
      "Packaging the transcript and sending it over.",
      "Knocking on the server door — first runs can be a little sleepy.",
      "Waking the analyser and helping it find its glasses.",
    ],
  },
  {
    key: "read",
    label: "Read the transcript",
    hint: "untangling the timestamps",
    tint: "#E6F8E8",
    ink: "#14532D",
    lines: [
      "Untangling timestamps, speaker labels, and the odd typo.",
      "Counting words, pauses, and who got the last one.",
      "Looking for the moment the room actually went quiet.",
    ],
  },
  {
    key: "listen",
    label: "Listen to the room",
    hint: "skipping the small talk",
    tint: "#E4F7FB",
    ink: "#0F4C5C",
    lines: [
      "Skipping the small talk, keeping the teaching.",
      "Listening for questions that turn into answers.",
      "Noticing laughter, murmurs, and the hush before a task.",
    ],
  },
  {
    key: "measure",
    label: "Measure the signals",
    hint: "talk time, turns, pace",
    tint: "#F2EBFB",
    ink: "#5B3A82",
    lines: [
      "Measuring talk time, turn-taking, and pace.",
      "Checking how much of the room actually spoke.",
      "Counting questions asked, hands answered, ideas revisited.",
    ],
  },
  {
    key: "score",
    label: "Score the rubric",
    hint: "five dimensions, one band",
    tint: "#FFF0E4",
    ink: "#7A4520",
    lines: [
      "Weighing five dimensions without playing favourites.",
      "Doing the maths with a neutral thumb on the scale.",
      "Turning measurements into a band — not a vibe.",
    ],
  },
  {
    key: "explain",
    label: "Write it up",
    hint: "two sentences you would say",
    tint: "#FDE7EE",
    ink: "#8B1E3F",
    lines: [
      "Picking the evidence that actually earns its place.",
      "Writing the two sentences you would say out loud.",
      "Tidying the report before it lands on your desk.",
    ],
  },
];

const STAGE_STEP: Record<string, number> = {
  queued: 0,
  "waking the analyser": 0,
  "uploading files": 0,
  "parsing transcript": 1,
  "reading media": 2,
  "transcribing audio": 2,
  "extracting features": 3,
  "scoring rubric": 4,
  "writing the explanation": 5,
  "building report": 5,
};

/**
 * Pacing for the show, not the pipeline. The real stages jump around and then
 * sit on the judge for a minute; this schedule walks the visitor through a
 * natural minute-long sequence and never runs ahead of the server.
 */
const STEP_AT_SECONDS = [0, 9, 20, 32, 45, 58];

export function AnalysisProgress({
  job,
  pending,
  startedAt,
}: {
  job: JobStatus | null;
  pending: boolean;
  startedAt: number | null;
}) {
  const [now, setNow] = useState(() => Date.now());
  const [lineTick, setLineTick] = useState(0);

  useEffect(() => {
    const clock = window.setInterval(() => setNow(Date.now()), 500);
    return () => window.clearInterval(clock);
  }, []);

  useEffect(() => {
    const rotate = window.setInterval(() => setLineTick((tick) => tick + 1), 3000);
    return () => window.clearInterval(rotate);
  }, []);

  const rawStage = pending ? "waking the analyser" : (job?.stage ?? "queued");
  const realIndex = STAGE_STEP[rawStage.toLowerCase()] ?? 0;
  const elapsed = startedAt ? Math.max(0, Math.floor((now - startedAt) / 1000)) : 0;

  // Walk the steps on a clock, but never claim a phase the server has not
  // reached yet. If the pipeline is slower than the schedule, the display waits.
  const timedIndex = STEP_AT_SECONDS.reduce(
    (stepIndex, at, position) => (elapsed >= at ? position : stepIndex),
    0,
  );
  const index = pending ? 0 : Math.min(timedIndex, realIndex);
  const step = STEPS[index];

  const stepStart = STEP_AT_SECONDS[index];
  const stepEnd = STEP_AT_SECONDS[index + 1] ?? stepStart + 25;
  const within = Math.min(1, Math.max(0, (elapsed - stepStart) / (stepEnd - stepStart)));

  const lines =
    !pending && elapsed > 95 && index === STEPS.length - 1
      ? [
          ...step.lines,
          "Still writing — longer classes give the model more to chew on.",
          "Almost there. The report is being checked line by line.",
        ]
      : step.lines;
  const line = lines[lineTick % lines.length];

  const progress = pending
    ? Math.min(12, 4 + elapsed * 1.5)
    : Math.min(94, ((index + 0.25 + within * 0.65) / STEPS.length) * 100);

  return (
    <Card className="overflow-hidden">
      <div className="analyse-sweep h-1.5 w-full" />
      <CardContent className="p-6">
        <div className="flex items-start gap-5">
          <Orb />

          <div className="min-w-0 flex-1">
            <div className="flex items-baseline justify-between gap-3">
              <p className="text-[11px] font-medium uppercase tracking-wide text-zinc-400">
                {pending ? "Starting up" : "Analysing"}
              </p>
              <span className="tnum text-sm text-zinc-500">{elapsed}s</span>
            </div>

            <h2 className="mt-1 text-lg font-semibold tracking-tight" aria-live="polite">
              {step.label}
            </h2>
            <p key={`${step.key}-${lineTick}`} className="analyse-line mt-1 text-sm text-zinc-500">
              {line}
            </p>

            <div className="mt-4 h-2 overflow-hidden rounded-full bg-zinc-100">
              <div
                className="h-full rounded-full bg-gradient-to-r from-[#ADEBB3] via-[#A9E7F5] to-[#DCC9F2] transition-[width] duration-700 ease-out"
                style={{ width: `${progress}%` }}
              >
                <div className="bar-stripes h-full w-full" />
              </div>
            </div>

            <p className="mt-2 text-[11px] text-zinc-400">
              {pending
                ? "Sending the files and starting the job."
                : "You can leave this tab open — the report will appear here."}
            </p>
          </div>
        </div>

        <ol className="mt-5 grid grid-cols-2 gap-2 sm:grid-cols-3">
          {STEPS.map((item, position) => {
            const state =
              position < index ? "done" : position === index ? "active" : "waiting";
            return (
              <li
                key={item.key}
                className={cn(
                  "flex items-center gap-2 rounded-lg border px-2.5 py-2 text-[11px] transition-colors duration-500",
                  state === "waiting" && "border-zinc-100 bg-white text-zinc-400",
                )}
                style={
                  state === "waiting"
                    ? undefined
                    : {
                        background: item.tint,
                        borderColor: item.tint,
                        color: item.ink,
                        boxShadow:
                          state === "active" ? `0 0 0 3px ${item.tint}` : undefined,
                      }
                }
              >
                <span
                  className="grid h-4 w-4 shrink-0 place-items-center rounded-full"
                  style={{
                    background: state === "waiting" ? "#F1F3F6" : item.ink,
                    color: "#fff",
                  }}
                >
                  {state === "done" ? (
                    <Check className="h-2.5 w-2.5" strokeWidth={3} />
                  ) : state === "active" ? (
                    <Loader2 className="h-2.5 w-2.5 animate-spin" strokeWidth={3} />
                  ) : (
                    <span className="h-1 w-1 rounded-full bg-zinc-300" />
                  )}
                </span>
                <span className="min-w-0">
                  <span className="block truncate font-medium">{item.label}</span>
                  <span className="block truncate text-[10px] opacity-70">{item.hint}</span>
                </span>
              </li>
            );
          })}
        </ol>

        {pending && elapsed >= 5 && (
          <div className="mt-4 flex items-start gap-2 rounded-lg border border-[#EAD37A] bg-[#FEF8DC] px-3 py-2 text-[11px] leading-relaxed text-[#6B4E0E]">
            <Coffee className="mt-0.5 h-3.5 w-3.5 shrink-0" />
            <span>
              Waking the server, or still uploading. Either way this page is moving —
              first runs on the free tier are the slow ones.
            </span>
          </div>
        )}

        <div className="mt-4 flex flex-wrap items-center justify-between gap-2 border-t border-zinc-100 pt-3 text-[11px] text-zinc-400">
          <span className="truncate">{job?.label ?? "Your upload"}</span>
          <span>usually 1–2 minutes without video</span>
        </div>
      </CardContent>
    </Card>
  );
}

function Orb() {
  return (
    <div className="relative mt-1 h-20 w-20 shrink-0" aria-hidden="true">
      <div className="analyse-ring absolute inset-0 rounded-full opacity-80 blur-[2px]" />
      <div className="absolute inset-1.5 rounded-full bg-white" />
      <div className="analyse-orb absolute inset-4 grid place-items-center rounded-full bg-gradient-to-br from-[#ADEBB3] via-[#A9E7F5] to-[#DCC9F2]">
        <span className="flex items-end gap-1">
          <span className="analyse-dot h-1.5 w-1.5 rounded-full bg-white/90" />
          <span
            className="analyse-dot h-2.5 w-1.5 rounded-full bg-white/90"
            style={{ animationDelay: "150ms" }}
          />
          <span
            className="analyse-dot h-1.5 w-1.5 rounded-full bg-white/90"
            style={{ animationDelay: "300ms" }}
          />
        </span>
      </div>
      <span className="analyse-spark absolute -right-1 top-0 text-[#EAD37A]">✦</span>
      <span
        className="analyse-spark absolute -left-2 bottom-3 text-[#DCC9F2]"
        style={{ animationDelay: "700ms" }}
      >
        ✦
      </span>
      <span
        className="analyse-spark absolute -top-2 left-4 text-[#A9E7F5]"
        style={{ animationDelay: "1200ms" }}
      >
        ✦
      </span>
    </div>
  );
}
