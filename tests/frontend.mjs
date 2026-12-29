import test from "node:test";
import assert from "node:assert/strict";
import { csv, display, unit } from "../src/api.ts";
test("formats missing and trace amounts", () => {
  assert.equal(display(null), "Unknown");
  assert.equal(display(0), "0");
  assert.equal(display(0.01), "<0.1");
  assert.equal(unit("vitaminA"), "µg");
});
test("CSV quotes formulas and preserves missing data", () => {
  const values = { iron: null };
  const report = csv({
    items: [{ name: "=1+1", ingredients: [], values }],
    values,
  });
  assert.ok(report.includes("'=1+1"));
  assert.ok(report.includes("Unknown"));
});
