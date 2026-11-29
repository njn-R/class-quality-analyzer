import { useEffect, useRef, useState, type ReactNode } from "react";

import { AnalysisProgress } from "@/components/AnalysisProgress";
import { Dashboard } from "@/components/Dashboard";
import { HowItWorks } from "@/components/HowItWorks";
import { ReportView } from "@/components/ReportView";
import { UploadPanel, type UploadInput } from "@/components/UploadPanel";
import { Badge } from "@/components/ui/badge";
import type { AppConfig, JobStatus, ResultPayload } from "@/lib/api";
import { createAnalysis, getConfig, getJob, getReport } from "@/lib/api";
import { cn } from "@/lib/utils";

type View = "workspace" | "report";

/**
 * The phase show is paced over a minute. Fast runs would otherwise land on the
 * result while the visitor is still on phase two, so hold the reveal until the
 * sequence has had a chance to play out.
 */
const MIN_SHOW_MS = 60_000;

export default function App() {
  const [config, setConfig] = useState<AppConfig | null>(null);
  const [view, setView] = useState<View>("workspace");
  const [jobId, setJobId] = useState<string | null>(null);
  const [job, setJob] = useState<JobStatus | null>(null);
  const [result, setResult] = useState<ResultPayload | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const [startedAt, setStartedAt] = useState<number | null>(null);
  const startedAtRef = useRef<number | null>(null);

  useEffect(() => {
    getConfig()
      .then(setConfig)
      .catch(() => setConfig(null));
  }, []);

  useEffect(() => {
    if (!jobId) return;

    let cancelled = false;
    let timer = 0;

    const tick = async () => {
      try {
        const status = await getJob(jobId);
        if (cancelled) return;
        setJob(status);

        if (status.status === "done") {
          const payload = await getReport(jobId);
          if (cancelled) return;

          const started = startedAtRef.current;
          const remaining = started ? MIN_SHOW_MS - (Date.now() - started) : 0;
          if (remaining > 0) {
            await new Promise((resolve) => window.setTimeout(resolve, remaining));
            if (cancelled) return;
          }

          setResult(payload);
          setJob(null);
          setJobId(null);
          setStartedAt(null);
          startedAtRef.current = null;
          setView("workspace");
          return;
        }
        if (status.status === "failed") {
          setError(status.error ?? "Analysis failed.");
          setJob(null);
          setJobId(null);
          setStartedAt(null);
          startedAtRef.current = null;
          return;
        }
        timer = window.setTimeout(tick, 1500);
      } catch (caught) {
        if (cancelled) return;
        setError(caught instanceof Error ? caught.message : "Could not reach the analyser.");
        setJob(null);
        setJobId(null);
        setStartedAt(null);
        startedAtRef.current = null;
      }
    };

    timer = window.setTimeout(tick, 500);
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [jobId]);

  async function start(input: UploadInput) {
    setError(null);
    setResult(null);
    setView("workspace");
    const now = Date.now();
    startedAtRef.current = now;
    setStartedAt(now);
    setPending(true);
    try {
      const status = await createAnalysis(input);
      setJob(status);
      setJobId(status.id);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Upload failed.");
      setStartedAt(null);
      startedAtRef.current = null;
    } finally {
      setPending(false);
    }
  }

  function download() {
    if (!result) return;
    const blob = new Blob([result.markdown], { type: "text/markdown;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `${result.recording_id || "class"}-quality.md`;
    link.click();
    URL.revokeObjectURL(url);
  }

  const running = Boolean(jobId);
  const busy = running || pending;

  return (
    <div className="min-h-screen">
      <header className="no-print sticky top-0 z-20 border-b border-zinc-200 bg-white/90 backdrop-blur">
        <div className="mx-auto flex max-w-7xl items-center gap-5 px-5 py-3">
          <button
            type="button"
            className="flex items-center gap-2"
            onClick={() => setView("workspace")}
          >
            <span className="grid h-7 w-7 place-items-center rounded-md bg-[#ADEBB3] text-[11px] font-bold text-[#14532D]">
              CQ
            </span>
            <span className="text-sm font-semibold tracking-tight">Class Quality</span>
          </button>

          <nav className="flex items-center gap-4 text-sm">
            <NavButton active={view === "workspace"} onClick={() => setView("workspace")}>
              Workspace
            </NavButton>
            <NavButton
              active={view === "report"}
              disabled={!result}
              onClick={() => setView("report")}
            >
              Report
            </NavButton>
          </nav>

          <div className="ml-auto flex items-center gap-2">
            <Badge
              className={cn(
                "hidden font-normal sm:inline-flex",
                config?.asr_available
                  ? "border-[#EFA9BF] bg-[#FDE7EE] text-[#8B1E3F]"
                  : "border-[#8FDD9A] bg-[#ADEBB3] text-[#14532D]",
              )}
            >
              <span
                className={cn(
                  "mr-1.5 h-1.5 w-1.5 rounded-full",
                  config?.asr_available ? "bg-[#8B1E3F]" : "bg-[#14532D]",
                )}
              />
              {config?.asr_available
                ? "Speech-to-text is ON"
                : "Audio and video stay local"}
            </Badge>
            <Badge className="hidden font-mono font-normal text-zinc-500 md:inline-flex">
              {config?.model ?? "measured only"}
            </Badge>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-7xl px-5 py-6">
        {view === "report" && result ? (
          <ReportView
            result={result}
            onBack={() => setView("workspace")}
            onDownload={download}
          />
        ) : result ? (
          <Dashboard
            result={result}
            onReport={() => setView("report")}
            onDownload={download}
            onNew={() => {
              setResult(null);
              setError(null);
              setView("workspace");
            }}
          />
        ) : (
          <div className="grid gap-5 lg:grid-cols-[360px_1fr]">
            <div>
              <UploadPanel
                config={config}
                busy={busy}
                error={error}
                onAnalyse={start}
              />
            </div>
            <div className="space-y-5">
              {busy ? (
                <AnalysisProgress job={job} pending={pending} startedAt={startedAt} />
              ) : (
                <HowItWorks config={config} />
              )}
            </div>
          </div>
        )}
      </main>

      <footer className="no-print mx-auto max-w-7xl px-5 pb-8 text-[11px] text-zinc-400">
        AI Classroom Analyzer{config ? ` · v${config.version}` : ""} · uploads are
        ephemeral
      </footer>
    </div>
  );
}

function NavButton({
  active,
  disabled,
  onClick,
  children,
}: {
  active: boolean;
  disabled?: boolean;
  onClick: () => void;
  children: ReactNode;
}) {
  return (
    <button
      type="button"
      disabled={disabled}
      onClick={onClick}
      className={cn(
        "border-b-2 pb-1 transition-colors",
        active
          ? "border-[#8FDD9A] font-semibold text-[#14532D]"
          : "border-transparent text-zinc-500 hover:text-zinc-800",
        disabled && "cursor-not-allowed opacity-40 hover:text-zinc-500",
      )}
    >
      {children}
    </button>
  );
}
