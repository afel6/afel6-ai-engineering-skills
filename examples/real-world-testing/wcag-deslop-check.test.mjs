// Tests for the pure logic in wcag-deslop-check.mjs — colour parsing,
// contrast math and the de-slop heuristics. No browser needed:
//   node --test wcag-deslop-check.test.mjs
//
// The browser half (collectSnapshot, main) is not unit-tested here; it
// is exercised by running the script against the fixture pages in this
// directory (see README.md).

import test from "node:test";
import assert from "node:assert/strict";
import {
  parseColor,
  relativeLuminance,
  contrastRatio,
  isLargeText,
  contrastThreshold,
  isPurpleGradient,
  checkContrastElement,
  checkDeslop,
  emptySnapshot,
  CONTRAST_NORMAL,
  CONTRAST_LARGE,
  CONTRAST_NON_TEXT,
  NON_TEXT_MANUAL,
  blendOver,
} from "./wcag-deslop-check.mjs";

test("parseColor reads hex and rgb forms", () => {
  assert.deepEqual(parseColor("#ffffff"), { r: 255, g: 255, b: 255, a: 1 });
  assert.deepEqual(parseColor("#000"), { r: 0, g: 0, b: 0, a: 1 });
  assert.deepEqual(parseColor("rgb(17, 34, 51)"), { r: 17, g: 34, b: 51, a: 1 });
  assert.deepEqual(parseColor("rgba(17, 34, 51, 0.5)"), { r: 17, g: 34, b: 51, a: 0.5 });
  assert.equal(parseColor("not-a-colour"), null);
  assert.equal(parseColor("transparent"), null);
});

test("relative luminance is 0 for black and 1 for white", () => {
  assert.equal(relativeLuminance({ r: 0, g: 0, b: 0 }), 0);
  assert.equal(relativeLuminance({ r: 255, g: 255, b: 255 }), 1);
});

test("contrast ratio of black on white is 21 to 1", () => {
  const ratio = contrastRatio({ r: 0, g: 0, b: 0 }, { r: 255, g: 255, b: 255 });
  assert.ok(Math.abs(ratio - 21) < 0.01, `got ${ratio}`);
});

test("grey on grey fails the normal threshold", () => {
  // The slop the skill names: muted grey body text on a grey page.
  const ratio = contrastRatio({ r: 150, g: 150, b: 150 }, { r: 200, g: 200, b: 200 });
  assert.ok(ratio < CONTRAST_NORMAL, `grey-on-grey ratio ${ratio} should be below 4.5`);
  const result = checkContrastElement({
    text: "muted body text", fg: "rgb(150, 150, 150)", bg: "rgb(200, 200, 200)",
    fontSizePx: 16, fontWeight: "400", selector: "p.muted",
  });
  assert.equal(result.status, "fail");
  assert.ok(result.ratio < CONTRAST_NORMAL);
  assert.equal(result.threshold, CONTRAST_NORMAL);
});

test("large text uses the 3 to 1 threshold", () => {
  assert.equal(isLargeText(24, "400"), true);
  assert.equal(isLargeText(19, "700"), true);
  assert.equal(isLargeText(19, "400"), false);
  assert.equal(isLargeText(16, "700"), false);
  assert.equal(contrastThreshold({ fontSizePx: 24, fontWeight: "400" }), CONTRAST_LARGE);
  assert.equal(contrastThreshold({ fontSizePx: 16, fontWeight: "400" }), CONTRAST_NORMAL);
  assert.equal(contrastThreshold({ fontSizePx: 24, fontWeight: "400", nonText: true }), CONTRAST_NON_TEXT);
});

test("dark text on white passes", () => {
  const result = checkContrastElement({
    text: "body copy", fg: "rgb(17, 17, 17)", bg: "rgb(255, 255, 255)",
    fontSizePx: 16, fontWeight: "400", selector: "p",
  });
  assert.equal(result.status, "pass");
  assert.ok(result.ratio > CONTRAST_NORMAL);
});

test("unparseable colours are manual, not a silent pass", () => {
  const result = checkContrastElement({
    text: "x", fg: "currentcolor", bg: "rgb(255, 255, 255)",
    fontSizePx: 16, fontWeight: "400", selector: "p",
  });
  assert.equal(result.status, "manual");
});

test("isPurpleGradient reads hex and rgb gradient stops", () => {
  assert.equal(isPurpleGradient("linear-gradient(135deg, #7b2ff7, #a855f7)"), true);
  assert.equal(isPurpleGradient("linear-gradient(135deg, rgb(123, 47, 247), rgb(168, 85, 247))"), true);
  assert.equal(isPurpleGradient("linear-gradient(90deg, #ff0000, #00ff00)"), false);
  assert.equal(isPurpleGradient("linear-gradient(90deg, rgb(255, 0, 0), rgb(0, 255, 0))"), false);
  assert.equal(isPurpleGradient("rgb(123, 47, 247)"), false);
});

test("de-slop flags a purple gradient, emoji nav and Inter", () => {
  const snap = emptySnapshot();
  snap.gradients = [{ selector: "div.hero", purple: true }];
  snap.navText = "Home \u{1F600} Pricing";
  snap.fonts = ["Inter, sans-serif"];
  snap.headline = "Welcome to our product";
  snap.textElements = [{ centered: false }];
  const byId = Object.fromEntries(checkDeslop(snap).map((r) => [r.id, r]));
  assert.equal(byId["deslop-01"].status, "fail");
  assert.equal(byId["deslop-05"].status, "fail");
  assert.equal(byId["deslop-14"].status, "fail");
});

test("de-slop flags hype words and three main buttons", () => {
  const snap = emptySnapshot();
  snap.headline = "Supercharge your workflow with AI";
  snap.mainButtons = ["Get started", "Try free", "Book a demo"];
  snap.textElements = [{ centered: false }];
  const byId = Object.fromEntries(checkDeslop(snap).map((r) => [r.id, r]));
  assert.equal(byId["deslop-08"].status, "fail");
  assert.match(byId["deslop-08"].detail, /supercharge/);
  assert.equal(byId["deslop-10"].status, "fail");
});

test("de-slop flags centred-everything and pill corners over their limits", () => {
  const snap = emptySnapshot();
  snap.headline = "Plain headline";
  snap.textElements = [{ centered: true }, { centered: true }, { centered: false }];
  snap.corners = [999, 999, 4];
  const byId = Object.fromEntries(checkDeslop(snap).map((r) => [r.id, r]));
  assert.equal(byId["deslop-09"].status, "fail");
  assert.equal(byId["deslop-13"].status, "fail");
});

test("de-slop flags off-grid spacing and bouncing animations", () => {
  const snap = emptySnapshot();
  snap.headline = "Plain headline";
  snap.textElements = [{ centered: false }];
  snap.spacing = [7, 13, 5, 8];
  snap.bouncing = ["div.badge"];
  const byId = Object.fromEntries(checkDeslop(snap).map((r) => [r.id, r]));
  assert.equal(byId["deslop-12"].status, "fail");
  assert.equal(byId["deslop-19"].status, "fail");
});

test("de-slop passes a clean snapshot and keeps taste manual", () => {
  const snap = emptySnapshot();
  snap.headline = "Know every squirrel in your yard by name";
  snap.mainButtons = ["Start watching"];
  snap.textElements = [{ centered: false }, { centered: false }];
  snap.spacing = [8, 16, 24];
  snap.corners = [4, 8];
  snap.fonts = ["Georgia, serif"];
  snap.cards = [{ selector: "article.card", iconBox: false }];
  const results = checkDeslop(snap);
  assert.equal(results.length, 20);
  const byId = Object.fromEntries(results.map((r) => [r.id, r]));
  for (const id of ["deslop-01", "deslop-02", "deslop-05", "deslop-08", "deslop-10", "deslop-14"]) {
    assert.equal(byId[id].status, "pass", id);
  }
  // Taste checks never pass by automation: they stay manual.
  for (const id of ["deslop-07", "deslop-18", "deslop-20"]) {
    assert.equal(byId[id].status, "manual", id);
  }
  assert.equal(results.filter((r) => r.status === "fail").length, 0);
});

test("semi-transparent text is blended over its background before the ratio", () => {
  const faint = checkContrastElement({ text: "muted", selector: "p.muted", fg: "rgba(0, 0, 0, 0.3)",
    bg: "rgb(255, 255, 255)", fontSizePx: 16, fontWeight: "400" });
  assert.equal(faint.status, "fail");
  assert.ok(faint.ratio < 3, `ratio was ${faint.ratio}`);
  const solid = checkContrastElement({ text: "solid", selector: "p", fg: "rgba(0, 0, 0, 1)",
    bg: "rgb(255, 255, 255)", fontSizePx: 16, fontWeight: "400" });
  assert.equal(solid.status, "pass");
  assert.equal(Math.round(solid.ratio), 21);
  assert.deepEqual(blendOver({ r: 0, g: 0, b: 0, a: 0.5 }, { r: 255, g: 255, b: 255, a: 1 }),
    { r: 127.5, g: 127.5, b: 127.5, a: 1 });
});

test("non-text contrast is reported as manual, never as a pass", () => {
  assert.equal(NON_TEXT_MANUAL.status, "manual");
  assert.equal(NON_TEXT_MANUAL.id, "contrast-non-text");
});
