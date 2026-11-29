export type Band = "poor" | "average" | "good" | "excellent";
export type DimensionKey = "participation" | "instruction" | "rapport" | "delivery" | "technical";
export type Direction = "strength" | "weakness" | "neutral";

export type MetricEvidence = { kind: "metric"; text: string; metric: string; value: number };
export type QuoteEvidence = { kind: "quote"; text: string; timestamp_s: number };
export type Evidence = MetricEvidence | QuoteEvidence;

export type Observation = {
  title: string;
  detail: string;
  dimension: DimensionKey;
  direction: Direction;
  evidence: Evidence[];
};

export type Dimension = {
  key: DimensionKey;
  title: string;
  score: number | null;
  contribution: number;
  weight: number;
  assessed: boolean;
  signals: string[];
};

export type TimelineRow = {
  start_s: number;
  teacher: number;
  students: number;
  shared: number;
  unattributed: number;
  silence: number;
};

export type ReportModel = {
  recording_id: string;
  computed_score: number;
  score_adjustment: number;
  adjustment_reason: string | null;
  score_cap: number | null;
  cap_reason: string | null;
  score_floor: number | null;
  floor_reason: string | null;
  confidence: "high" | "medium" | "low";
  summary: string;
  observations: Observation[];
  limitations: string[];
  final_score: number;
  band: Band;
  action: "healthy" | "monitor" | "review" | "critical";
  verdict: string;
  model: string | null;
  generated_at: string;
};

export type ResultPayload = {
  id: string;
  recording_id: string;
  report: ReportModel;
  dimensions: Dimension[];
  headline: { weakest: Dimension; strongest: Dimension };
  timeline: TimelineRow[];
  meta: {
    source: string;
    duration_min: number;
    window_min: number | null;
    confidence: "high" | "medium" | "low";
    gates: string[];
    model: string | null;
    used_llm: boolean;
    judge_error: string | null;
    dropped: string[];
    has_video: boolean;
    has_audio: boolean;
    evidence_pack_version: string;
    generated_at: string;
  };
  markdown: string;
};

export type JobStatus = {
  id: string;
  label: string;
  status: "queued" | "running" | "done" | "failed";
  stage: string;
  elapsed_s: number;
  error: string | null;
};

export type AppConfig = {
  version: string;
  model: string | null;
  asr_available: boolean;
  offline_only: boolean;
  sample_minutes: number;
  max_upload_mb: number;
};

async function json<T>(response: Response): Promise<T> {
  if (!response.ok) {
    let detail = `${response.status} ${response.statusText}`;
    try {
      const body = await response.json();
      if (typeof body?.detail === "string") detail = body.detail;
    } catch {
      // Not JSON: keep the status line.
    }
    throw new Error(detail);
  }
  return (await response.json()) as T;
}

export async function getConfig(): Promise<AppConfig> {
  return json<AppConfig>(await fetch("/api/config"));
}

export async function getJob(jobId: string): Promise<JobStatus> {
  return json<JobStatus>(await fetch(`/api/analyses/${jobId}`));
}

export async function getReport(jobId: string): Promise<ResultPayload> {
  return json<ResultPayload>(await fetch(`/api/analyses/${jobId}/report`));
}

export async function createAnalysis(input: {
  transcript: File | null;
  recording: File | null;
  windowMin: number;
  withVideo: boolean;
}): Promise<JobStatus> {
  const body = new FormData();
  if (input.transcript) body.append("transcript", input.transcript);
  if (input.recording) body.append("recording", input.recording);
  body.append("window_min", String(input.windowMin));
  body.append("with_video", String(input.withVideo));
  return json<JobStatus>(await fetch("/api/analyses", { method: "POST", body }));
}
