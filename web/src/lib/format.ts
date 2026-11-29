import type { Band, DimensionKey } from "@/lib/api";

export const BAND_STYLE: Record<
  Band,
  { chip: string; solid: string; text: string; border: string }
> = {
  excellent: {
    chip: "border-[#8EDB99] bg-[#ADEBB3] text-[#14532D]",
    solid: "bg-[#ADEBB3]",
    text: "text-[#14532D]",
    border: "border-[#8EDB99]",
  },
  good: {
    chip: "border-[#C3D2FA] bg-[#EDF2FF] text-[#1E3A8A]",
    solid: "bg-[#1E40AF]",
    text: "text-[#1E3A8A]",
    border: "border-[#C3D2FA]",
  },
  average: {
    chip: "border-[#F5CBA7] bg-[#FDF1E5] text-[#9A3412]",
    solid: "bg-[#C2410C]",
    text: "text-[#9A3412]",
    border: "border-[#F5CBA7]",
  },
  poor: {
    chip: "border-[#F5B5B5] bg-[#FDEAEA] text-[#991B1B]",
    solid: "bg-[#B91C1C]",
    text: "text-[#991B1B]",
    border: "border-[#F5B5B5]",
  },
};

export const DIMENSION_COLOUR: Record<DimensionKey, string> = {
  participation: "#ADEBB3",
  instruction: "#1E40AF",
  rapport: "#BE185D",
  delivery: "#C2410C",
  technical: "#374151",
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
