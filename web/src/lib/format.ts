import type { Band, DimensionKey } from "@/lib/api";

export const BAND_STYLE: Record<
  Band,
  { chip: string; solid: string; text: string; border: string }
> = {
  excellent: {
    chip: "border-[#8FDD9A] bg-[#ADEBB3] text-[#14532D]",
    solid: "bg-[#ADEBB3]",
    text: "text-[#14532D]",
    border: "border-[#8FDD9A]",
  },
  good: {
    chip: "border-[#86D6E8] bg-[#A9E7F5] text-[#0F4C5C]",
    solid: "bg-[#A9E7F5]",
    text: "text-[#0F4C5C]",
    border: "border-[#86D6E8]",
  },
  average: {
    chip: "border-[#EAD37A] bg-[#FBEAA5] text-[#6B4E0E]",
    solid: "bg-[#FBEAA5]",
    text: "text-[#6B4E0E]",
    border: "border-[#EAD37A]",
  },
  poor: {
    chip: "border-[#EFA9BF] bg-[#F7C4D4] text-[#8B1E3F]",
    solid: "bg-[#F7C4D4]",
    text: "text-[#8B1E3F]",
    border: "border-[#EFA9BF]",
  },
};

export const DIMENSION_COLOUR: Record<DimensionKey, string> = {
  participation: "#ADEBB3",
  instruction: "#A9E7F5",
  rapport: "#DCC9F2",
  delivery: "#FFD9B8",
  technical: "#C9D2DE",
};

export const DIMENSION_TEXT: Record<DimensionKey, string> = {
  participation: "#14532D",
  instruction: "#0F4C5C",
  rapport: "#5B3A82",
  delivery: "#7A4520",
  technical: "#3F4A5A",
};

export const BAND_TINT: Record<Band, { background: string; text: string }> = {
  excellent: { background: "#ADEBB3", text: "#14532D" },
  good: { background: "#A9E7F5", text: "#0F4C5C" },
  average: { background: "#FBEAA5", text: "#6B4E0E" },
  poor: { background: "#F7C4D4", text: "#8B1E3F" },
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
