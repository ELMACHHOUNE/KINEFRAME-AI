import { describe, expect, it } from "vitest";
import { cameraStyle, interpolateCamera } from "./camera";

const keyframes = [
  { time_frames: 0, position: { x: 0.5, y: 0.5 }, scale: 1, rotation: 0, easing: "linear" },
  { time_frames: 100, position: { x: 1, y: 0.5 }, scale: 1.5, rotation: 10, easing: "linear" },
];

describe("interpolateCamera", () => {
  it("returns the first keyframe at the start", () => {
    expect(interpolateCamera(keyframes, 0).position.x).toBe(0.5);
    expect(interpolateCamera(keyframes, 0).scale).toBe(1);
  });

  it("interpolates linearly between keyframes", () => {
    const camera = interpolateCamera(keyframes, 50);
    expect(camera.position.x).toBeCloseTo(0.75);
    expect(camera.scale).toBeCloseTo(1.25);
    expect(camera.rotation).toBeCloseTo(5);
  });

  it("clamps to the last keyframe", () => {
    expect(interpolateCamera(keyframes, 1000).scale).toBe(1.5);
  });

  it("provides safe defaults without keyframes", () => {
    expect(interpolateCamera([], 12)).toEqual({ position: { x: 0.5, y: 0.5 }, scale: 1, rotation: 0, shake: 0 });
  });
});

describe("cameraStyle", () => {
  it("maps focus to a CSS transform", () => {
    const style = cameraStyle({ position: { x: 1, y: 0.5 }, scale: 1.2, rotation: 0, shake: 0 }, 0);
    expect(style.transform).toContain("translate(-50%, 0%)");
    expect(style.transform).toContain("scale(1.2)");
  });
});
