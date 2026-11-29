import { describe, expect, it } from "vitest";
import { blobsFrom, buildLut, heatField, lutFor } from "../lib/heat.js";
import { HEAT_STOPS } from "../lib/heatStops.js";
import { tierOf } from "../lib/severity.js";
import { withQuery } from "../lib/api.js";

describe("heat", () => {
  it("colour table starts and ends on the first and last stop", () => {
    const stops = HEAT_STOPS.turbo;
    const lut = buildLut(stops);
    expect([lut[0], lut[1], lut[2]]).toEqual(stops[0]);
    expect([lut[255 * 3], lut[255 * 3 + 1], lut[255 * 3 + 2]]).toEqual(stops[stops.length - 1]);
  });
  it("an unknown scheme falls back to turbo", () => expect(lutFor("nope")).toBe(lutFor("turbo")));
  it("ten schemes are available", () => expect(Object.keys(HEAT_STOPS).length).toBe(10));
  it("the field peaks in the middle of a box, at the weight, and is zero far away", () => {
    const f = heatField(100, 100, [{ x1: 40, y1: 40, x2: 60, y2: 60, weight: 0.8 }]);
    expect(f[50 * 100 + 50]).toBeGreaterThan(0.78);
    expect(f[50 * 100 + 50]).toBeCloseTo(0.8, 5);
    expect(f[2 * 100 + 2]).toBe(0);
  });
  it("a more confident box is hotter", () => {
    const hot = heatField(60, 60, [{ x1: 20, y1: 20, x2: 40, y2: 40, weight: 0.9 }]);
    const cool = heatField(60, 60, [{ x1: 20, y1: 20, x2: 40, y2: 40, weight: 0.4 }]);
    expect(hot[30 * 60 + 30]).toBeGreaterThan(cool[30 * 60 + 30]);
  });
  it("broken boxes are skipped and severity mode scales by 0.6", () => {
    const b = blobsFrom([{ x1: "a" }, null, { x1: 0, y1: 0, x2: 10, y2: 10, confidence: 0.9, severity: 0.3 }], 1, 1, "severity");
    expect(b.length).toBe(1);
    expect(b[0].weight).toBeCloseTo(0.5);
  });
});

describe("helpers", () => {
  it("tiers follow the provisional cut-offs", () => {
    expect([0.2, 0.45, 0.59, 0.6, 0.9].map(tierOf)).toEqual(["low", "medium", "medium", "high", "high"]);
  });
  it("query strings are joined correctly", () => {
    expect(withQuery("/a.jpg", "x=1")).toBe("/a.jpg?x=1");
    expect(withQuery("/a.jpg?e=1", "x=1")).toBe("/a.jpg?e=1&x=1");
  });
});
