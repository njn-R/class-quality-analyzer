import type { Band, DimensionKey } from "@/lib/api";

export const BAND_STYLE: Record<
  Band,
  { chip: string; solid: string; text: string; border: string }
> = {
  excellent: {
    chip: "border-[#A9E5D1] bg-[#E9F8F2] text-[#0B7F68]",
    solid: "bg-[#17A67C]",
    text: "text-[#0B7F68]",
    border: "border-[#A9E5D1]",
  },
  good: {
    chip: "border-[#A9DCD8] bg-[#EAF6F5] text-[#176B6A]",
    solid: "bg-[#2C8C88]",
    text: "text-[#176B6A]",
    border: "border-[#A9DCD8]",
  },
  average: {
    chip: "border-[#EBD3A6] bg-[#FBF4E6] text-[#8A5A14]",
    solid: "bg-[#C98A2E]",
    text: "text-[#8A5A14]",
    border: "border-[#EBD3A6]",
  },
  poor: {
    chip: "border-[#F0C0BB] bg-[#FCEDEB] text-[#9E3B34]",
    solid: "bg-[#D0584F]",
    text: "text-[#9E3B34]",
    border: "border-[#F0C0BB]",
  },
};

export const DIMENSION_COLOUR: Record<DimensionKey, string> = {
  participation: "#2FBF9B",
  instruction: "#0E7490",
  rapport: "#D9776A",
  delivery: "#C98A2E",
  technical: "#64748B",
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
