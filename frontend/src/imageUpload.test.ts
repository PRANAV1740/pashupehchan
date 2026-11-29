import { describe, expect, it } from "vitest";
import { MAX_UPLOAD_SIDE, SMALL_ENOUGH_BYTES, fitWithin, isUploadReady, shrinkForUpload } from "./imageUpload";

describe("fitWithin", () => {
  it("leaves small images alone", () => {
    expect(fitWithin(800, 600)).toEqual({ width: 800, height: 600 });
    expect(fitWithin(MAX_UPLOAD_SIDE, MAX_UPLOAD_SIDE)).toEqual({ width: 1024, height: 1024 });
  });

  it("scales phone photos down, keeping the aspect ratio", () => {
    expect(fitWithin(4000, 3000)).toEqual({ width: 1024, height: 768 });
    expect(fitWithin(3000, 4000)).toEqual({ width: 768, height: 1024 });
    expect(fitWithin(2160, 2160)).toEqual({ width: 1024, height: 1024 });
  });

  it("never produces a zero-sized side", () => {
    expect(fitWithin(100_000, 10)).toEqual({ width: 1024, height: 1 });
  });
});

describe("isUploadReady", () => {
  it("sends small JPEGs unchanged", () => {
    expect(isUploadReady("image/jpeg", 200_000, 1000, 1000)).toBe(true);
  });

  it("re-encodes large, oversized or non-JPEG photos", () => {
    expect(isUploadReady("image/jpeg", SMALL_ENOUGH_BYTES + 1, 1000, 1000)).toBe(false);
    expect(isUploadReady("image/jpeg", 200_000, 4000, 3000)).toBe(false);
    expect(isUploadReady("image/png", 200_000, 800, 800)).toBe(false);
  });
});

describe("shrinkForUpload", () => {
  it("returns the original when the browser cannot decode images (server explains instead)", async () => {
    const blob = new Blob(["not really an image"], { type: "image/heic" });
    expect(await shrinkForUpload(blob)).toBe(blob);
  });
});
