import { clamp } from "./utils";

const EASINGS = {
  linear: (t) => t,
  ease_in: (t) => t * t,
  ease_out: (t) => 1 - (1 - t) ** 2,
  ease_in_out: (t) => (t < 0.5 ? 2 * t * t : 1 - (-2 * t + 2) ** 2 / 2),
};

export function interpolateCamera(keyframes = [], frame = 0) {
  const defaults = { position: { x: 0.5, y: 0.5 }, scale: 1, rotation: 0, shake: 0 };
  if (!keyframes.length) return defaults;
  const ordered = [...keyframes].sort((a, b) => a.time_frames - b.time_frames);
  if (frame <= ordered[0].time_frames) return { ...defaults, ...normalize(ordered[0]) };
  const last = ordered[ordered.length - 1];
  if (frame >= last.time_frames) return { ...defaults, ...normalize(last) };

  let left = ordered[0];
  let right = last;
  for (let index = 0; index < ordered.length - 1; index += 1) {
    if (frame >= ordered[index].time_frames && frame <= ordered[index + 1].time_frames) {
      left = ordered[index];
      right = ordered[index + 1];
      break;
    }
  }
  const span = Math.max(1, right.time_frames - left.time_frames);
  const raw = clamp((frame - left.time_frames) / span, 0, 1);
  const ease = EASINGS[left.easing] || EASINGS.ease_in_out;
  const t = ease(raw);
  const a = normalize(left);
  const b = normalize(right);
  return {
    position: {
      x: a.position.x + (b.position.x - a.position.x) * t,
      y: a.position.y + (b.position.y - a.position.y) * t,
    },
    scale: a.scale + (b.scale - a.scale) * t,
    rotation: a.rotation + (b.rotation - a.rotation) * t,
    shake: a.shake + (b.shake - a.shake) * t,
  };
}

function normalize(keyframe) {
  return {
    position: {
      x: clamp(Number(keyframe?.position?.x ?? 0.5), 0, 1),
      y: clamp(Number(keyframe?.position?.y ?? 0.5), 0, 1),
    },
    scale: clamp(Number(keyframe?.scale ?? 1), 0.5, 4),
    rotation: clamp(Number(keyframe?.rotation ?? 0), -35, 35),
    shake: clamp(Number(keyframe?.shake ?? 0), 0, 1),
  };
}

export function cameraStyle(camera, frame = 0) {
  const jitter = camera.shake
    ? Math.sin(frame * 1.7) * camera.shake * 2.2 + Math.cos(frame * 2.3) * camera.shake * 1.4
    : 0;
  const translateX = (0.5 - camera.position.x) * 100;
  const translateY = (0.5 - camera.position.y) * 100;
  return {
    transform: `translate(${translateX}%, ${translateY}%) scale(${camera.scale}) rotate(${camera.rotation + jitter}deg)`,
    transformOrigin: "center center",
  };
}

export function clipAtFrame(timeline, frame) {
  const video = timeline?.tracks?.find((track) => track.type === "video");
  if (!video?.clips?.length) return null;
  return (
    [...video.clips]
      .sort((a, b) => a.start_frame - b.start_frame)
      .find((clip) => frame >= clip.start_frame && frame < clip.start_frame + clip.duration_frames) ||
    video.clips[0]
  );
}
