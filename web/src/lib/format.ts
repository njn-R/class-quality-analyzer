import type { Band, DimensionKey } from "@/lib/api";

export const BAND_STYLE: Record<
  Band,
  { chip: string; solid: string; text: string; border: string }
> = {
  excellent: {
    chip: "border-emerald-200 bg-emerald-50 text-emerald-700",
    solid: "bg-emerald-600",
    text: "text-emerald-700",
    border: "border-emerald-200",
  },
  good: {
    chip: "border-teal-200 bg-teal-50 text-teal-700",
    solid: "bg-teal-600",
    text: "text-teal-700",
    border: "border-teal-200",
  },
  average: {
    chip: "border-amber-200 bg-amber-50 text-amber-800",
    solid: "bg-amber-500",
    text: "text-amber-700",
    border: "border-amber-200",
  },
  poor: {
    chip: "border-red-200 bg-red-50 text-red-700",
    solid: "bg-red-600",
    text: "text-red-700",
    border: "border-red-200",
  },
};

export const DIMENSION_COLOUR: Record<DimensionKey, string> = {
  participation: "#0f766e",
  instruction: "#2563eb",
  rapport: "#7c3aed",
  delivery: "#d97706",
  technical: "#52525b",
};

export const DIMENSION_SHORT: Record<DimensionKey, string> = {
  participation: "Participation",
  instruction: "Instruction",
  rapport: "Rapport",
  delivery: "Delivery",
  technical: "Technical",
};

export const DIMENSION_TITLE: Record<DimensionKey, string> = {
  participation: "Participation & Interaction",
  instruction: "Instructional Quality (ICAP)",
  rapport: "Rapport & Responsiveness",
  delivery: "Delivery & Presence",
  technical: "Technical Readiness",
};

export const ACTION_LABEL: Record<string, string> = {
  healthy: "No review needed",
  monitor: "Worth a quick look",
  review: "Look at this one this week",
  critical: "Look at this one today",
};

export function formatMinutes(value: number | null | undefined): string {
  if (!value) return "whole recording";
  return `${Math.round(value)} min`;
}

export function formatClock(seconds: number): string {
  const total = Math.max(0, Math.round(seconds));
  return `${Math.floor(total / 60)}:${String(total % 60).padStart(2, "0")}`;
}

export function formatBytes(bytes: number): string {
  if (bytes < 1024 * 1024) return `${Math.max(1, Math.round(bytes / 1024))} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export function formatValue(value: number): string {
  return Number.isInteger(value) ? String(value) : String(Number(value.toFixed(3)));
}
