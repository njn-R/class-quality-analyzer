import { useRef, useState, type ReactNode } from "react";
import { FileText, Film, Loader2, Upload, X } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import type { AppConfig } from "@/lib/api";
import { formatBytes } from "@/lib/format";
import { cn } from "@/lib/utils";

const WINDOWS = [
  { value: 15, label: "15m" },
  { value: 20, label: "20m" },
  { value: 30, label: "30m" },
  { value: 0, label: "All" },
];

export type UploadInput = {
  transcript: File | null;
  recording: File | null;
  windowMin: number;
  withVideo: boolean;
};

export function UploadPanel({
  config,
  busy,
  error,
  onAnalyse,
}: {
  config: AppConfig | null;
  busy: boolean;
  error: string | null;
  onAnalyse: (input: UploadInput) => void;
}) {
  const [transcript, setTranscript] = useState<File | null>(null);
  const [recording, setRecording] = useState<File | null>(null);
  const [windowMin, setWindowMin] = useState(config?.sample_minutes ?? 20);
  const [withVideo, setWithVideo] = useState(true);

  const ready = Boolean(transcript || recording) && !busy;

  return (
    <Card>
      <CardHeader className="pb-3">
        <div className="flex items-center justify-between">
          <CardTitle>New analysis</CardTitle>
          {config && (
            <Badge className="font-normal text-zinc-500">
              {config.model ? "judge on" : "measured only"}
            </Badge>
          )}
        </div>
      </CardHeader>
      <CardContent className="space-y-4">
        <FileDrop
          label="Transcript"
          hint=".vtt or .srt"
          accept=".vtt,.srt,text/vtt"
          file={transcript}
          onChange={setTranscript}
          icon={<FileText className="h-4 w-4" />}
          disabled={busy}
        />
        <FileDrop
          label="Recording"
          hint="adds sound and picture"
          accept="video/*,audio/*,.mp4,.mkv,.mov,.webm,.m4a,.mp3,.wav"
          file={recording}
          onChange={setRecording}
          icon={<Film className="h-4 w-4" />}
          disabled={busy}
          optional
        />

        <div>
          <div className="flex items-center justify-between text-xs">
            <span className="font-medium text-zinc-600">Window</span>
            <span className="text-zinc-400">
              {windowMin === 0 ? "whole file" : `first ${windowMin} min`}
            </span>
          </div>
          <div className="mt-2 grid grid-cols-4 gap-1 rounded-lg bg-zinc-100 p-1">
            {WINDOWS.map((option) => (
              <button
                key={option.value}
                type="button"
                disabled={busy}
                onClick={() => setWindowMin(option.value)}
                className={cn(
                  "rounded-md py-1 text-xs font-medium transition-colors",
                  windowMin === option.value
                    ? "bg-white text-zinc-900 shadow-sm"
                    : "text-zinc-500 hover:text-zinc-800",
                )}
              >
                {option.label}
              </button>
            ))}
          </div>
        </div>

        <div className="flex items-center justify-between text-xs">
          <span className="font-medium text-zinc-600">Analyse video</span>
          <button
            type="button"
            role="switch"
            aria-checked={withVideo}
            disabled={busy}
            onClick={() => setWithVideo((value) => !value)}
            className={cn(
              "inline-flex h-5 w-9 items-center rounded-full p-0.5 transition-colors",
              withVideo ? "bg-zinc-900" : "bg-zinc-300",
            )}
          >
            <span
              className={cn(
                "h-4 w-4 rounded-full bg-white shadow transition-transform",
                withVideo && "translate-x-4",
              )}
            />
          </button>
        </div>

        {error && (
          <p className="rounded-md border border-red-200 bg-red-50 px-3 py-2 text-xs leading-relaxed text-red-700">
            {error}
          </p>
        )}

        <Button
          className="w-full"
          disabled={!ready}
          onClick={() => onAnalyse({ transcript, recording, windowMin, withVideo })}
        >
          {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <Upload className="h-4 w-4" />}
          {busy ? "Analysing" : "Analyse"}
        </Button>
        <p className="text-center text-[11px] text-zinc-400">
          Scoring 1–2 s · model 15–60 s
        </p>
      </CardContent>
    </Card>
  );
}

function FileDrop({
  label,
  hint,
  accept,
  file,
  onChange,
  icon,
  disabled,
  optional,
}: {
  label: string;
  hint: string;
  accept: string;
  file: File | null;
  onChange: (file: File | null) => void;
  icon: ReactNode;
  disabled: boolean;
  optional?: boolean;
}) {
  const [over, setOver] = useState(false);
  const input = useRef<HTMLInputElement>(null);

  return (
    <div>
      <div className="flex items-baseline justify-between text-xs">
        <span className="font-medium text-zinc-600">{label}</span>
        {optional && <span className="text-zinc-400">optional</span>}
      </div>
      <label
        onDragOver={(event) => {
          event.preventDefault();
          if (!disabled) setOver(true);
        }}
        onDragLeave={() => setOver(false)}
        onDrop={(event) => {
          event.preventDefault();
          setOver(false);
          const dropped = event.dataTransfer.files?.[0];
          if (dropped && !disabled) onChange(dropped);
        }}
        className={cn(
          "mt-1.5 flex cursor-pointer items-center gap-3 rounded-lg border border-dashed px-3 py-3 text-xs transition-colors focus-within:ring-2 focus-within:ring-zinc-400",
          over ? "border-zinc-400 bg-zinc-50" : "border-zinc-300 hover:border-zinc-400",
          disabled && "pointer-events-none opacity-60",
          file && "border-solid border-zinc-300 bg-zinc-50",
        )}
      >
        <input
          ref={input}
          type="file"
          accept={accept}
          className="sr-only"
          disabled={disabled}
          onChange={(event) => onChange(event.target.files?.[0] ?? null)}
        />
        <span className="text-zinc-400">{icon}</span>
        {file ? (
          <span className="min-w-0 flex-1">
            <span className="block truncate font-medium text-zinc-700">{file.name}</span>
            <span className="tnum text-[11px] text-zinc-400">{formatBytes(file.size)}</span>
          </span>
        ) : (
          <span className="min-w-0 flex-1">
            <span className="block text-zinc-600">Drop or choose</span>
            <span className="text-[11px] text-zinc-400">{hint}</span>
          </span>
        )}
        {file && (
          <button
            type="button"
            aria-label={`Remove ${label}`}
            className="rounded p-1 text-zinc-400 hover:bg-zinc-200 hover:text-zinc-700"
            onClick={(event) => {
              event.preventDefault();
              onChange(null);
              if (input.current) input.current.value = "";
            }}
          >
            <X className="h-3.5 w-3.5" />
          </button>
        )}
      </label>
    </div>
  );
}
