import { clsx } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs) {
  return twMerge(clsx(inputs));
}

export function formatBytes(bytes = 0) {
  if (!bytes) return "0 B";
  const units = ["B", "KB", "MB", "GB", "TB"];
  const index = Math.min(Math.floor(Math.log(bytes) / Math.log(1024)), units.length - 1);
  const value = bytes / 1024 ** index;
  return `${value.toFixed(index === 0 ? 0 : value >= 10 ? 0 : 1)} ${units[index]}`;
}

export function formatTimecode(frames = 0, fps = 24) {
  const safeFps = fps || 24;
  const totalSeconds = Math.floor(frames / safeFps);
  const frame = Math.max(0, Math.round(frames % safeFps));
  const hours = Math.floor(totalSeconds / 3600);
  const minutes = Math.floor((totalSeconds % 3600) / 60);
  const seconds = totalSeconds % 60;
  return [hours, minutes, seconds].map((part) => String(part).padStart(2, "0")).join(":") +
    `:${String(frame).padStart(2, "0")}`;
}

export function formatDuration(frames = 0, fps = 24) {
  const seconds = frames / (fps || 24);
  if (seconds < 60) return `${seconds.toFixed(seconds < 10 ? 1 : 0)}s`;
  return `${Math.floor(seconds / 60)}m ${Math.round(seconds % 60)}s`;
}

export function formatRelative(date) {
  if (!date) return "just now";
  const value = new Date(date);
  const diff = Date.now() - value.getTime();
  const minutes = Math.floor(diff / 60000);
  if (minutes < 1) return "just now";
  if (minutes < 60) return `${minutes}m ago`;
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return `${hours}h ago`;
  const days = Math.floor(hours / 24);
  if (days < 30) return `${days}d ago`;
  return value.toLocaleDateString();
}

export function titleCase(value = "") {
  return value
    .replaceAll("_", " ")
    .replace(/\b\w/g, (letter) => letter.toUpperCase());
}

export function errorMessage(error, fallback = "Something went wrong.") {
  const data = error?.response?.data;
  const message = data?.error?.message || data?.detail?.[0]?.msg || error?.message || fallback;
  const details = data?.error?.details || data?.detail;
  if (!details) return message;
  if (Array.isArray(details)) {
    const fields = details
      .map((detail) => {
        const field = Array.isArray(detail.loc) ? detail.loc.slice(1).join(".") : detail.field;
        const text = detail.msg || detail.message || JSON.stringify(detail);
        return field ? `${field}: ${text}` : text;
      })
      .filter(Boolean)
      .join("; ");
    return fields ? `${message}: ${fields}` : message;
  }
  if (typeof details === "string") return `${message}: ${details}`;
  return `${message}: ${JSON.stringify(details)}`;
}

export function getCookie(name) {
  if (typeof document === "undefined") return null;
  return document.cookie
    .split("; ")
    .find((row) => row.startsWith(`${name}=`))
    ?.split("=")[1] || null;
}

export function clamp(value, min, max) {
  return Math.min(max, Math.max(min, value));
}

export function initials(name = "") {
  return name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase())
    .join("") || "K";
}

export function statusTone(status = "") {
  if (["ready", "completed", "analyzed", "reviewed", "accepted"].includes(status)) return "success";
  if (["processing", "queued", "analyzing", "rendering", "detected"].includes(status)) return "cyan";
  if (["failed", "error", "rejected"].includes(status)) return "danger";
  if (["cancel_requested", "draft", "pending"].includes(status)) return "amber";
  return "muted";
}

export const SHOT_SIZES = [
  "extreme_wide_shot", "wide_shot", "full_shot", "medium_long_shot", "medium_shot",
  "medium_close_up", "close_up", "extreme_close_up", "insert_shot",
];
export const CAMERA_ANGLES = [
  "eye_level", "high_angle", "low_angle", "dutch_angle", "birds_eye", "worms_eye",
  "over_the_shoulder", "point_of_view",
];
export const CAMERA_MOVEMENTS = [
  "static", "pan_left", "pan_right", "tilt_up", "tilt_down", "zoom_in", "zoom_out",
  "dolly_in", "dolly_out", "tracking", "vertical", "handheld", "custom",
];
export const TRANSITIONS = ["cut", "fade_in", "fade_out", "cross_dissolve", "dip_to_black", "dip_to_white", "wipe"];
