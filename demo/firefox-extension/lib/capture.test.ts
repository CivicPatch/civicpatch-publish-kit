import { describe, expect, it } from "vitest";
import { captureArea, MAX_HEIGHT, parseArea } from "./capture";

describe("captureArea", () => {
  it("moves the box from the window to the page by the scroll, in whole pixels", () => {
    expect(captureArea({ left: 10.4, top: -200.6, width: 640.2, height: 900.5 }, { x: 0, y: 1200 }))
      .toEqual({ x: 10, y: 999, width: 640, height: 901 });
  });

  it("caps the height and refuses an element with no size", () => {
    expect(captureArea({ left: 0, top: 0, width: 800, height: 20000 }, { x: 0, y: 0 })!.height).toBe(MAX_HEIGHT);
    expect(captureArea({ left: 0, top: 0, width: 0, height: 50 }, { x: 0, y: 0 })).toBeNull();
  });
});

describe("parseArea", () => {
  it("accepts what captureArea makes", () => {
    const area = captureArea({ left: 5, top: 5, width: 100, height: 100 }, { x: 0, y: 0 });
    expect(parseArea(area)).toEqual(area);
  });

  it("refuses anything else", () => {
    for (const raw of [null, "x", { x: 0, y: 0, width: 10 }, { x: -1, y: 0, width: 10, height: 10 },
      { x: 0.5, y: 0, width: 10, height: 10 }, { x: 0, y: 0, width: 10, height: MAX_HEIGHT + 1 }]) {
      expect(parseArea(raw)).toBeNull();
    }
  });
});
