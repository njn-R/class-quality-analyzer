import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import type { TimelineRow } from "@/lib/api";
import { formatClock } from "@/lib/format";

const SEGMENTS = [
  { key: "teacher", label: "teacher", colour: "#0E7490" },
  { key: "students", label: "students", colour: "#2FBF9B" },
  { key: "shared", label: "shared audio", colour: "#94A3B8" },
  { key: "unattributed", label: "unattributed", colour: "#CBD5E1" },
] as const;

export function TalkTimeline({
  rows,
  windowMin,
}: {
  rows: TimelineRow[];
  windowMin: number;
}) {
  const showsUnattributed = rows.some((row) => row.unattributed > 0.01);
  const legend = SEGMENTS.filter((item) => item.key !== "unattributed" || showsUnattributed);

  return (
    <Card>
      <CardHeader className="pb-2">
        <div className="flex items-baseline justify-between gap-3">
          <CardTitle>Talk, minute by minute</CardTitle>
          <span className="text-[11px] text-zinc-400">share of each minute</span>
        </div>
      </CardHeader>
      <CardContent>
        <div className="flex h-24 items-end gap-[3px]">
          {rows.map((row, index) => (
            <div
              key={index}
              className="flex h-full flex-1 flex-col justify-end gap-px"
              title={`${formatClock(row.start_s)} · teacher ${pct(row.teacher)} · students ${pct(
                row.students,
              )} · shared ${pct(row.shared)} · silence ${pct(row.silence)}`}
            >
              <Segment share={row.teacher} colour="#0E7490" rounded />
              <Segment share={row.students} colour="#2FBF9B" />
              <Segment share={row.shared} colour="#94A3B8" />
              {showsUnattributed && <Segment share={row.unattributed} colour="#CBD5E1" />}
              <Segment share={row.silence} colour="#F1F5F9" />
            </div>
          ))}
        </div>

        <div className="mt-1 flex justify-between text-[10px] text-zinc-400">
          {axis(windowMin).map((mark) => (
            <span key={mark}>{formatClock(mark)}</span>
          ))}
        </div>

        <div className="mt-3 flex flex-wrap gap-4 text-xs text-zinc-600">
          {legend.map((item) => (
            <span key={item.key} className="flex items-center gap-1.5">
              <span className="h-2 w-2 rounded-sm" style={{ background: item.colour }} />
              {item.label}
            </span>
          ))}
          <span className="flex items-center gap-1.5">
            <span className="h-2 w-2 rounded-sm bg-[#F1F5F9] ring-1 ring-inset ring-zinc-200" />
            silence
          </span>
        </div>
      </CardContent>
    </Card>
  );
}

function Segment({
  share,
  colour,
  rounded,
}: {
  share: number;
  colour: string;
  rounded?: boolean;
}) {
  if (share <= 0.0005) return null;
  return (
    <div
      className={rounded ? "rounded-t" : undefined}
      style={{ flexGrow: share, flexBasis: 0, background: colour }}
    />
  );
}

function pct(share: number): string {
  return `${Math.round(share * 100)}%`;
}

function axis(windowMin: number): number[] {
  const step = windowMin > 30 ? 10 : 5;
  const marks: number[] = [];
  for (let minute = 0; minute < windowMin; minute += step) marks.push(minute * 60);
  marks.push(Math.round(windowMin * 60));
  return marks;
}
