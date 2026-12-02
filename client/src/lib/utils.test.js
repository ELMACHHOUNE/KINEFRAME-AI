import { describe, expect, it } from "vitest";
import { errorMessage, formatBytes, formatTimecode, titleCase } from "./utils";

describe("formatTimecode", () => {
  it("formats integer frames", () => {
    expect(formatTimecode(0, 24)).toBe("00:00:00:00");
    expect(formatTimecode(24, 24)).toBe("00:00:01:00");
    expect(formatTimecode(48 + 12, 24)).toBe("00:00:02:12");
  });
});

describe("formatBytes", () => {
  it("formats storage sizes", () => {
    expect(formatBytes(0)).toBe("0 B");
    expect(formatBytes(1024)).toBe("1.0 KB");
    expect(formatBytes(1024 * 1024)).toBe("1.0 MB");
  });
});

describe("titleCase", () => {
  it("replaces underscores and capitalizes words", () => {
    expect(titleCase("camera_movement")).toBe("Camera Movement");
  });
});

describe("errorMessage", () => {
  it("extracts API error envelope messages", () => {
    expect(errorMessage({ response: { data: { error: { message: "Not allowed" } } } })).toBe("Not allowed");
    expect(errorMessage({}, "fallback")).toBe("fallback");
  });
});
