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
  resolveBackground,
  isGlowShadow,
  buildResults,
  MAX_ELEMENTS,
  MAX_TEXT_ELEMENTS,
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

// ---- max test, group gG -------------------------------------------------

const near = (got, want, tol = 2) => ["r", "g", "b"].every((k) => Math.abs(got[k] - want[k]) <= tol);
const textEl = (extra) => ({ text: "copy", selector: "p", fg: "rgb(26, 26, 26)", bg: "rgb(255, 255, 255)",
  fontSizePx: 16, fontWeight: "400", ...extra });

test("parseColor reads oklch(), oklab() and color(srgb ...) as the browser reports them", () => {
  assert.ok(near(parseColor("oklch(1 0 0)"), { r: 255, g: 255, b: 255 }));
  assert.ok(near(parseColor("oklch(0 0 0)"), { r: 0, g: 0, b: 0 }));
  // Tailwind 4 gray-900 is #101828 and purple-600 is #9810fa.
  assert.ok(near(parseColor("oklch(0.21 0.034 264.665)"), { r: 16, g: 24, b: 40 }), JSON.stringify(parseColor("oklch(0.21 0.034 264.665)")));
  assert.ok(near(parseColor("oklch(0.558 0.288 302.321)"), { r: 152, g: 16, b: 250 }, 3), JSON.stringify(parseColor("oklch(0.558 0.288 302.321)")));
  assert.ok(near(parseColor("oklab(0.5 0 0)"), parseColor("oklch(0.5 0 0)")));
  assert.equal(parseColor("oklch(0.7 0.1 200 / 0.5)").a, 0.5);
  assert.equal(parseColor("oklch(70% 0.1 200 / 50%)").a, 0.5);
  assert.deepEqual(parseColor("color(srgb 1 0.5 0)"), { r: 255, g: 127.5, b: 0, a: 1 });
  assert.equal(parseColor("color(srgb 0.2 0.2 0.2 / 0.25)").a, 0.25);
  assert.deepEqual(parseColor("rgb(17 34 51 / 0.5)"), { r: 17, g: 34, b: 51, a: 0.5 });
  assert.equal(parseColor("lab(85 0 0)"), null);
  assert.equal(parseColor("color(display-p3 1 0 0)"), null);
});

test("light oklch text on white fails instead of being skipped as manual", () => {
  const result = checkContrastElement(textEl({ fg: "oklch(0.872 0.01 258.338)", bg: "oklch(1 0 0)" }));
  assert.equal(result.status, "fail");
  assert.ok(result.ratio < 2, `ratio was ${result.ratio}`);
  assert.equal(checkContrastElement(textEl({ fg: "oklch(0.21 0.034 264.665)", bg: "oklch(1 0 0)" })).status, "pass");
});

test("a semi-transparent background is blended over what is behind it", () => {
  // 5 percent black over white is almost white: white text on it is unreadable.
  const tint = [{ color: "rgba(0, 0, 0, 0.05)", image: "none" }, { color: "rgb(255, 255, 255)", image: "none" }];
  assert.ok(near(resolveBackground(tint).colors[0], { r: 242, g: 242, b: 242 }, 1));
  assert.equal(checkContrastElement(textEl({ fg: "rgb(255, 255, 255)", bg: "rgba(0, 0, 0, 0.05)", bgStack: tint })).status, "fail");
  assert.equal(checkContrastElement(textEl({ bg: "rgba(0, 0, 0, 0.05)", bgStack: tint })).status, "pass");
  // With no stack (older data), a see-through bg is blended over white, not read as solid.
  assert.equal(checkContrastElement(textEl({ fg: "rgb(255, 255, 255)", bg: "rgba(0, 0, 0, 0.05)" })).status, "fail");
  // 8 percent white over a dark page stays dark.
  const raised = [{ color: "rgba(255, 255, 255, 0.08)", image: "none" }, { color: "rgb(20, 20, 20)", image: "none" }];
  assert.equal(checkContrastElement(textEl({ fg: "rgb(90, 90, 90)", bgStack: raised })).status, "fail");
  assert.equal(checkContrastElement(textEl({ fg: "rgb(235, 235, 235)", bgStack: raised })).status, "pass");
  // Nothing painted at all: the page canvas is white.
  assert.deepEqual(resolveBackground([]).colors, [{ r: 255, g: 255, b: 255, a: 1 }]);
});

test("text over a gradient is judged against its worst stop, over a picture it is not judged", () => {
  const darkGradient = [{ color: "", image: "linear-gradient(rgb(0, 0, 0), rgb(60, 60, 60))" }, { color: "rgb(255, 255, 255)", image: "none" }];
  assert.equal(checkContrastElement(textEl({ fg: "rgb(30, 30, 30)", bgStack: darkGradient })).status, "fail");
  const lightGradient = [{ color: "rgb(255, 255, 255)", image: "linear-gradient(rgb(255, 255, 255), rgb(245, 245, 245))" }];
  assert.equal(checkContrastElement(textEl({ bgStack: lightGradient })).status, "pass");
  // The text colour lies between the two ends: somewhere on the way it vanishes.
  const through = [{ color: "", image: "linear-gradient(rgb(0, 0, 0), rgb(255, 255, 255))" }];
  const mid = checkContrastElement(textEl({ fg: "rgb(128, 128, 128)", bgStack: through }));
  assert.equal(mid.status, "fail");
  assert.equal(mid.ratio, 1);
  const photo = [{ color: "", image: 'url("https://example.test/hero.jpg")' }, { color: "rgb(255, 255, 255)", image: "none" }];
  const over = checkContrastElement(textEl({ bgStack: photo }));
  assert.equal(over.status, "manual");
  assert.match(over.detail, /background image/);
  // A picture hidden behind a solid colour does not matter.
  const covered = [{ color: "rgb(255, 255, 255)", image: "none" }, { color: "", image: 'url("x.jpg")' }];
  assert.equal(checkContrastElement(textEl({ bgStack: covered })).status, "pass");
});

test("element opacity fades the text before the ratio", () => {
  assert.equal(checkContrastElement(textEl({ opacity: 0.35 })).status, "fail");
  assert.equal(checkContrastElement(textEl({ opacity: 1 })).status, "pass");
});

test("glow means a coloured or light shadow, not an ordinary dark drop shadow", () => {
  assert.equal(isGlowShadow("rgba(168, 85, 247, 0.9) 0px 0px 24px 0px", 10), true);
  assert.equal(isGlowShadow("rgba(255, 255, 255, 0.6) 0px 0px 30px 0px", 10), true);
  assert.equal(isGlowShadow("rgba(0, 0, 0, 0.1) 0px 4px 12px 0px", 10), false);
  assert.equal(isGlowShadow("rgba(0, 0, 0, 0.1) 0px 10px 15px -3px, rgba(0, 0, 0, 0.1) 0px 4px 6px -4px", 10), false);
  assert.equal(isGlowShadow("rgba(0, 0, 0, 0.1) 0px 1px 3px 0px, rgba(56, 189, 248, 0.8) 0px 0px 20px 0px", 10), true);
  assert.equal(isGlowShadow("rgba(168, 85, 247, 0.9) 0px 2px 4px 0px", 10), false);
  assert.equal(isGlowShadow("rgba(0, 0, 0, 0.3) 0px 1px 2px", 0), false);
  assert.equal(isGlowShadow("rgba(56, 189, 248, 0.9) 0px 0px 24px", 0), true);
  assert.equal(isGlowShadow("none", 10), false);
  const snap = emptySnapshot();
  snap.elements = [{ selector: "article.card", gradientText: false, boxShadow: "rgba(0, 0, 0, 0.1) 0px 4px 12px 0px", textShadow: "none" }];
  assert.equal(checkDeslop(snap).find((r) => r.id === "deslop-03").status, "pass");
  snap.elements = [{ selector: "div.promo", gradientText: false, boxShadow: "rgba(168, 85, 247, 0.9) 0px 0px 24px 0px", textShadow: "none" }];
  assert.equal(checkDeslop(snap).find((r) => r.id === "deslop-03").status, "fail");
  // Data from an older collector carries only the glow flag: still honoured.
  snap.elements = [{ selector: "h1", glow: true, gradientText: false }];
  assert.equal(checkDeslop(snap).find((r) => r.id === "deslop-03").status, "fail");
});

test("purple gradient stops written in oklch() are read", () => {
  assert.equal(isPurpleGradient("linear-gradient(to right, oklch(0.558 0.288 302.321), oklch(0.541 0.281 293.009))"), true);
  assert.equal(isPurpleGradient("linear-gradient(to right, oklch(0.723 0.219 149.579), oklch(0.627 0.194 149.214))"), false);
  const snap = emptySnapshot();
  snap.gradients = [{ selector: "div.hero", purple: false, value: "linear-gradient(to right, oklch(0.558 0.288 302.321), oklch(0.541 0.281 293.009))" }];
  assert.equal(checkDeslop(snap).find((r) => r.id === "deslop-01").status, "fail");
});

test("Inter is matched as a font name, not as a part of another name", () => {
  const status = (font) => { const s = emptySnapshot(); s.fonts = [font]; return checkDeslop(s).find((r) => r.id === "deslop-14").status; };
  assert.equal(status("Inter, sans-serif"), "fail");
  assert.equal(status('"Inter var", sans-serif'), "fail");
  assert.equal(status('"Inter Tight", Arial'), "fail");
  assert.equal(status("Interstate, Arial, sans-serif"), "pass");
  assert.equal(status('"Winter Sans", serif'), "pass");
  assert.equal(status("Georgia, Inter, serif"), "pass");
});

test("one card with an icon is not 'an icon box in every card'", () => {
  const snap = emptySnapshot();
  snap.cards = [{ selector: "article", iconBox: true }];
  assert.equal(checkDeslop(snap).find((r) => r.id === "deslop-17").status, "pass");
  snap.cards = [{ selector: "article", iconBox: true }, { selector: "article", iconBox: true }];
  assert.equal(checkDeslop(snap).find((r) => r.id === "deslop-17").status, "fail");
});

test("a run with unchecked text or a cut-off page is not a pass", () => {
  const snapshot = emptySnapshot();
  const good = textEl({});
  const byId = (results, id) => results.filter((r) => r.id === id);
  let results = buildResults({ snapshot, textEls: [good] });
  assert.equal(results.some((r) => r.status === "fail"), false);
  // One element in a colour format the script cannot read.
  results = buildResults({ snapshot, textEls: [good, textEl({ fg: "lab(85 0 0)" })] });
  const summary = byId(results, "contrast").find((r) => r.status === "fail");
  assert.ok(summary, JSON.stringify(results));
  assert.match(summary.detail, /1 of 2 text elements could not be checked/);
  // The page had more elements than the collector reads.
  results = buildResults({ snapshot: { ...snapshot, totals: { elements: MAX_ELEMENTS + 1, textElements: 10 } }, textEls: [good] });
  assert.equal(byId(results, "coverage")[0].status, "fail");
  results = buildResults({ snapshot: { ...snapshot, totals: { elements: 10, textElements: MAX_TEXT_ELEMENTS + 5 } }, textEls: [good] });
  assert.equal(byId(results, "coverage")[0].status, "fail");
  results = buildResults({ snapshot: { ...snapshot, totals: { elements: 700, textElements: 300 } }, textEls: [good] });
  assert.equal(byId(results, "coverage").length, 0);
  assert.ok(MAX_ELEMENTS >= 5000 && MAX_TEXT_ELEMENTS >= 5000);
});
