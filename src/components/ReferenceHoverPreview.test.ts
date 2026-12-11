import { describe, expect, it } from "vitest";
import { computeHoverPreviewPosition } from "./ReferenceHoverPreview";

describe("computeHoverPreviewPosition", () => {
  const card = { width: 320, height: 240 };
  const viewport = { width: 1280, height: 800 };

  it("places preview above the chip when there is enough space above", () => {
    const result = computeHoverPreviewPosition(
      { top: 420, bottom: 444, left: 500, right: 600, width: 100, height: 24 },
      card,
      viewport,
    );
    expect(result.placement).toBe("above");
    expect(result.top).toBe(420 - 240 - 10);
    expect(result.left).toBe(500 + 50 - 160);
  });

  it("flips preview below the chip when near the top of the viewport", () => {
    const result = computeHoverPreviewPosition(
      { top: 80, bottom: 104, left: 500, right: 600, width: 100, height: 24 },
      card,
      viewport,
    );
    expect(result.placement).toBe("below");
    expect(result.top).toBe(104 + 10);
  });

  it("clamps horizontal position within viewport margins", () => {
    const leftEdge = computeHoverPreviewPosition(
      { top: 420, bottom: 444, left: 10, right: 90, width: 80, height: 24 },
      card,
      viewport,
    );
    expect(leftEdge.left).toBe(12);

    const rightEdge = computeHoverPreviewPosition(
      { top: 420, bottom: 444, left: 1180, right: 1260, width: 80, height: 24 },
      card,
      viewport,
    );
    expect(rightEdge.left).toBe(1280 - 320 - 12);
  });
});
