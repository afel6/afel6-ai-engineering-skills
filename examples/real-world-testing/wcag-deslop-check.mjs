// wcag-deslop-check.mjs — automated WCAG contrast and de-slop DOM checks.
//
// This is the executable half of the real-world-testing skill's
// accessibility and de-slop sections. It loads a page in Playwright,
// computes WCAG contrast ratios for visible text against the thresholds
// the skill states (4.5:1 normal text, 3:1 large text), blending
// semi-transparent text over its background first, and runs the
// automatable half of the skill's 20 de-slop checks against the live
// DOM. The 3:1 threshold for non-text components is NOT automated: it
// is printed as a manual line on every run.
//
// What it does NOT do: the de-slop checks that need human taste stay
// MANUAL — "say what the product actually does", "make each card say
// something real" and "one bright moment" cannot be graded by a DOM
// query, and this script reports them as manual instead of pretending
// to pass them. The de-slop heuristics it does run are labelled
// heuristic in their output: they catch the common AI-slop patterns,
// they do not prove a page is tasteful.
//
// Usage:
//   npm install playwright        # once; then npx playwright install chromium
//   node wcag-deslop-check.mjs https://example.com
//   node wcag-deslop-check.mjs file:///path/to/page.html
//   node wcag-deslop-check.mjs https://example.com --json
//
// Exit code 0 means every automated check passed; 1 means at least one
// failed; 2 means the page could not be loaded or Playwright is missing.
// Manual checks never fail the run.
//
// The pure logic (colour parsing, contrast math, de-slop heuristics)
// lives in exported functions with no Playwright dependency, so it is
// unit-tested without a browser in wcag-deslop-check.test.mjs:
//   node --test wcag-deslop-check.test.mjs

import { existsSync, realpathSync } from "node:fs";
import { pathToFileURL } from "node:url";

// True when a CSS background value contains a purple gradient stop.
// Computed styles report colours as rgb(), authored styles as hex, so
// both forms are read. Pure, so it is unit-tested without a browser.
export function isPurpleGradient(value) {
  if (typeof value !== "string" || !value.includes("gradient")) return false;
  const colours = [];
  for (const m of value.matchAll(/#([0-9a-f]{3}|[0-9a-f]{6})\b/gi)) {
    let h = m[1];
    if (h.length === 3) h = [...h].map((c) => c + c).join("");
    colours.push([parseInt(h.slice(0, 2), 16), parseInt(h.slice(2, 4), 16), parseInt(h.slice(4, 6), 16)]);
  }
  for (const m of value.matchAll(/rgba?\((\d+),\s*(\d+),\s*(\d+)/g)) {
    colours.push([Number(m[1]), Number(m[2]), Number(m[3])]);
  }
  return colours.some(([r, g, b]) => {
    const max = Math.max(r, g, b);
    const min = Math.min(r, g, b);
    if (max === min || max - min < 40) return false;
    let hue = max === r ? (60 * (g - b)) / (max - min)
      : max === g ? 60 * (2 + (b - r) / (max - min))
      : 60 * (4 + (r - g) / (max - min));
    if (hue < 0) hue += 360;
    return hue >= 260 && hue <= 300 && b >= r;
  });
}
export const CONTRAST_NORMAL = 4.5;
export const CONTRAST_LARGE = 3.0;
export const CONTRAST_NON_TEXT = 3.0;

// A check fails the run only when the share of offending items is above
// its pre-registered limit. These limits are fixed here, before any run.
export const MAX_OFF_GRID_SHARE = 0.1; // spacing: at most 10% off the 4-point grid
export const MAX_CENTERED_SHARE = 0.5; // centring: at most half the text centred
export const MAX_PILL_SHARE = 0.5; // corners: at most half the rounded elements pill-shaped

const HYPE_WORDS = [
  "supercharge", "revolutionize", "revolutionise", "unlock", "unleash",
  "game-changing", "game changing", "cutting-edge", "cutting edge",
  "next-gen", "next gen", "ai-powered", "ai powered", "transform",
  "elevate", "empower", "seamless", "ultimate",
];

// Emoji ranges: pictographs, emoticons, dingbats, transport, flags.
const EMOJI_RE = /[\u{1F000}-\u{1FAFF}\u{2600}-\u{27BF}\u{2B00}-\u{2BFF}\u{FE0F}]/u;

export function parseColor(value) {
  if (typeof value !== "string") return null;
  const text = value.trim().toLowerCase();
  const hex = text.match(/^#([0-9a-f]{3}|[0-9a-f]{6})$/);
  if (hex) {
    let h = hex[1];
    if (h.length === 3) h = [...h].map((c) => c + c).join("");
    return {
      r: parseInt(h.slice(0, 2), 16),
      g: parseInt(h.slice(2, 4), 16),
      b: parseInt(h.slice(4, 6), 16),
      a: 1,
    };
  }
  const rgb = text.match(/^rgba?\(([^)]+)\)$/);
  if (rgb) {
    const parts = rgb[1].split(",").map((p) => parseFloat(p.trim()));
    if (parts.length < 3 || parts.slice(0, 3).some((n) => Number.isNaN(n))) return null;
    return { r: parts[0], g: parts[1], b: parts[2], a: parts.length > 3 ? parts[3] : 1 };
  }
  return null;
}

function linearChannel(channel) {
  const c = channel / 255;
  return c <= 0.03928 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4);
}

export function relativeLuminance({ r, g, b }) {
  return 0.2126 * linearChannel(r) + 0.7152 * linearChannel(g) + 0.0722 * linearChannel(b);
}

export function contrastRatio(fg, bg) {
  const l1 = relativeLuminance(fg);
  const l2 = relativeLuminance(bg);
  const hi = Math.max(l1, l2);
  const lo = Math.min(l1, l2);
  return (hi + 0.05) / (lo + 0.05);
}

// A colour with alpha below 1 is drawn blended over what is behind it, so
// the colour the eye sees is the blend, not the declared one. Pure.
export function blendOver(fg, bg) {
  const a = typeof fg.a === "number" ? Math.min(Math.max(fg.a, 0), 1) : 1;
  if (a >= 1) return fg;
  return { r: fg.r * a + bg.r * (1 - a), g: fg.g * a + bg.g * (1 - a), b: fg.b * a + bg.b * (1 - a), a: 1 };
}

// The 3:1 threshold for non-text parts (input borders, icons, focus rings)
// is not collected from the page, so it is reported as manual on every run
// and never as a pass.
export const NON_TEXT_MANUAL = {
  id: "contrast-non-text", name: "WCAG non-text contrast (3:1)", status: "manual",
  detail: "not automated: check input and button borders, icons and focus rings against 3:1 by hand",
};

// WCAG large text: 18pt (24px) or larger, or 14pt (18.66px) bold and larger.
export function isLargeText(fontSizePx, fontWeight) {
  if (fontSizePx >= 24) return true;
  return fontSizePx >= 18.66 && Number(fontWeight) >= 700;
}

export function contrastThreshold({ fontSizePx, fontWeight, nonText = false }) {
  if (nonText) return CONTRAST_NON_TEXT;
  return isLargeText(fontSizePx, fontWeight) ? CONTRAST_LARGE : CONTRAST_NORMAL;
}

// One text element, already resolved to plain data by the collector:
// { text, fg, bg, fontSizePx, fontWeight, selector }
export function checkContrastElement(el) {
  const fg = parseColor(el.fg);
  const bg = parseColor(el.bg);
  if (!fg || !bg) {
    return { id: "contrast", name: "WCAG contrast", status: "manual",
      detail: `could not parse colours for ${el.selector || el.text} (fg ${el.fg}, bg ${el.bg})` };
  }
  const ratio = contrastRatio(blendOver(fg, bg), bg);
  const threshold = contrastThreshold(el);
  const label = `${el.selector || el.text.slice(0, 40)}: ${ratio.toFixed(2)}:1, needs ${threshold}:1`;
  return {
    id: "contrast",
    name: "WCAG contrast",
    status: ratio >= threshold ? "pass" : "fail",
    ratio, threshold,
    detail: label,
  };
}

// A de-slop snapshot is plain data collected from the page (see
// collectSnapshot below). Every check below is a pure function of it.
export function checkDeslop(snapshot) {
  const results = [];
  const fail = (id, name, detail) => results.push({ id, name, status: "fail", detail });
  const pass = (id, name, detail) => results.push({ id, name, status: "pass", detail });
  const manual = (id, name, detail) => results.push({ id, name, status: "manual", detail });

  // Kill the purple gradient.
  const purple = snapshot.gradients.filter((g) => g.purple);
  if (purple.length > 0) fail("deslop-01", "Kill the purple gradient",
    `purple gradient on ${purple.map((g) => g.selector).join(", ")} (heuristic: gradient with a purple hue)`);
  else pass("deslop-01", "Kill the purple gradient", "no purple gradient found");

  // Use no gradient text.
  const gradientText = snapshot.elements.filter((e) => e.gradientText);
  if (gradientText.length > 0) fail("deslop-02", "Use no gradient text",
    `gradient text on ${gradientText.map((e) => e.selector).join(", ")}`);
  else pass("deslop-02", "Use no gradient text", "no gradient text found");

  // Lose the glow.
  const glowing = snapshot.elements.filter((e) => e.glow);
  if (glowing.length > 0) fail("deslop-03", "Lose the glow",
    `large-blur shadow on ${glowing.map((e) => e.selector).join(", ")} (heuristic: blur radius 10px or more)`);
  else pass("deslop-03", "Lose the glow", "no large-blur glow found");

  // Delete the glossy blob.
  if (snapshot.glossyBlobs.length > 0) fail("deslop-04", "Delete the glossy blob",
    `radial-gradient blob on ${snapshot.glossyBlobs.join(", ")} (heuristic)`);
  else pass("deslop-04", "Delete the glossy blob", "no glossy blob found");

  // Put no emoji in the navigation.
  if (EMOJI_RE.test(snapshot.navText)) fail("deslop-05", "Put no emoji in the navigation",
    `navigation contains emoji: ${JSON.stringify(snapshot.navText.slice(0, 80))}`);
  else pass("deslop-05", "Put no emoji in the navigation", "navigation has no emoji");

  // Drop the pill badge above the headline.
  if (snapshot.pillBadges.length > 0) fail("deslop-06", "Drop the pill badge above the headline",
    `pill badge above the headline: ${snapshot.pillBadges.join(", ")} (heuristic)`);
  else pass("deslop-06", "Drop the pill badge above the headline", "no pill badge above the headline");

  // Say what the product actually does, in plain words.
  manual("deslop-07", "Say what the product actually does",
    "needs a human read of the headline — a DOM query cannot tell whether the words describe the product");

  // Cut the hype words.
  const hype = HYPE_WORDS.filter((w) => snapshot.headline.toLowerCase().includes(w));
  if (hype.length > 0) fail("deslop-08", "Cut the hype words",
    `headline uses hype words: ${hype.join(", ")}`);
  else pass("deslop-08", "Cut the hype words", "headline has no listed hype word");

  // Stop centring everything.
  const centred = snapshot.textElements.filter((e) => e.centered).length;
  const centredShare = snapshot.textElements.length === 0 ? 0
    : centred / snapshot.textElements.length;
  if (centredShare > MAX_CENTERED_SHARE) fail("deslop-09", "Stop centring everything",
    `${centred} of ${snapshot.textElements.length} text elements centred (${Math.round(centredShare * 100)} percent, limit ${MAX_CENTERED_SHARE * 100} percent)`);
  else pass("deslop-09", "Stop centring everything",
    `${centred} of ${snapshot.textElements.length} text elements centred`);

  // Give the page one main button, not three.
  if (snapshot.mainButtons.length > 1) fail("deslop-10", "Give the page one main button",
    `${snapshot.mainButtons.length} prominent buttons: ${snapshot.mainButtons.join(", ")}`);
  else pass("deslop-10", "Give the page one main button",
    `${snapshot.mainButtons.length} prominent button found`);

  // Show no fake reviews.
  if (snapshot.fakeReviews.length > 0) fail("deslop-11", "Show no fake reviews",
    `review-like text with no named source: ${snapshot.fakeReviews.join("; ")} (heuristic)`);
  else pass("deslop-11", "Show no fake reviews", "no unsourced review-like text found");

  // Space everything on a 4-point grid.
  const offGrid = snapshot.spacing.filter((s) => s % 4 !== 0).length;
  const offGridShare = snapshot.spacing.length === 0 ? 0 : offGrid / snapshot.spacing.length;
  if (offGridShare > MAX_OFF_GRID_SHARE) fail("deslop-12", "Space everything on a 4-point grid",
    `${offGrid} of ${snapshot.spacing.length} sampled spacings off the 4-point grid (${Math.round(offGridShare * 100)} percent, limit ${MAX_OFF_GRID_SHARE * 100} percent)`);
  else pass("deslop-12", "Space everything on a 4-point grid",
    `${offGrid} of ${snapshot.spacing.length} sampled spacings off the grid`);

  // Do not make every corner a pill.
  const rounded = snapshot.corners.filter((c) => c > 0);
  const pills = rounded.filter((c) => c >= 999 || c >= 100).length;
  const pillShare = rounded.length === 0 ? 0 : pills / rounded.length;
  if (pillShare > MAX_PILL_SHARE) fail("deslop-13", "Do not make every corner a pill",
    `${pills} of ${rounded.length} rounded elements are pill-shaped (${Math.round(pillShare * 100)} percent, limit ${MAX_PILL_SHARE * 100} percent)`);
  else pass("deslop-13", "Do not make every corner a pill",
    `${pills} of ${rounded.length} rounded elements are pill-shaped`);

  // Pick a font that is not Inter.
  if (snapshot.fonts.some((f) => f.toLowerCase().includes("inter"))) fail("deslop-14", "Pick a font that is not Inter",
    "Inter is the body font (heuristic: computed font-family names Inter)");
  else pass("deslop-14", "Pick a font that is not Inter", "body font is not Inter");

  // Ditch the stat banner.
  if (snapshot.statBanners.length > 0) fail("deslop-15", "Ditch the stat banner",
    `stat banner found: ${snapshot.statBanners.join(", ")} (heuristic: element named stat with 2 or more numbers)`);
  else pass("deslop-15", "Ditch the stat banner", "no stat banner found");

  // Use no tiny all-caps labels.
  if (snapshot.tinyCaps.length > 0) fail("deslop-16", "Use no tiny all-caps labels",
    `tiny all-caps label on ${snapshot.tinyCaps.join(", ")}`);
  else pass("deslop-16", "Use no tiny all-caps labels", "no tiny all-caps labels found");

  // Do not put an icon box in every card.
  if (snapshot.cards.length > 0 && snapshot.cards.every((c) => c.iconBox)) fail("deslop-17", "Do not put an icon box in every card",
    `all ${snapshot.cards.length} cards carry an icon box`);
  else pass("deslop-17", "Do not put an icon box in every card",
    snapshot.cards.length === 0 ? "no cards found" : "not every card carries an icon box");

  // Make each card say something real.
  manual("deslop-18", "Make each card say something real",
    "needs a human read — a DOM query cannot tell generic card copy from real copy");

  // Stop the bouncing animations.
  if (snapshot.bouncing.length > 0) fail("deslop-19", "Stop the bouncing animations",
    `bouncing animation on ${snapshot.bouncing.join(", ")}`);
  else pass("deslop-19", "Stop the bouncing animations", "no bouncing animation found");

  // Give the page one thing worth looking at — one bright moment.
  manual("deslop-20", "Give the page one bright moment",
    "needs a human look at the page — a DOM query cannot tell what draws the eye");

  return results;
}

export function emptySnapshot() {
  return {
    gradients: [], elements: [], glossyBlobs: [], navText: "", pillBadges: [],
    headline: "", textElements: [], mainButtons: [], fakeReviews: [],
    spacing: [], corners: [], fonts: [], statBanners: [], tinyCaps: [],
    cards: [], bouncing: [],
  };
}

// Browser-only: collect a plain-data snapshot from the loaded page.
// Runs inside the page, so it uses only DOM APIs.
export async function collectSnapshot(page) {
  return page.evaluate(() => {
    const visible = (el) => {
      const rect = el.getBoundingClientRect();
      const style = getComputedStyle(el);
      return rect.width > 0 && rect.height > 0
        && style.visibility !== "hidden" && style.display !== "none";
    };
    const selector = (el) => {
      const tag = el.tagName.toLowerCase();
      const id = el.id ? `#${el.id}` : "";
      const cls = typeof el.className === "string" && el.className
        ? `.${el.className.trim().split(/\s+/)[0]}` : "";
      return `${tag}${id}${cls}`;
    };
    const effectiveBackground = (el) => {
      let node = el;
      while (node) {
        const bg = getComputedStyle(node).backgroundColor;
        if (bg && bg !== "rgba(0, 0, 0, 0)" && bg !== "transparent") return bg;
        node = node.parentElement;
      }
      return "rgb(255, 255, 255)";
    };
    const purpleHue = (value) => {
      // Same rule as the exported isPurpleGradient: computed styles
      // report colours as rgb(), authored styles as hex, so both
      // forms are read. This copy runs inside the page, where the
      // module function is not in scope.
      const colours = [];
      for (const m of value.matchAll(/#([0-9a-f]{3}|[0-9a-f]{6})\b/gi)) {
        let h = m[1];
        if (h.length === 3) h = [...h].map((c) => c + c).join("");
        colours.push([parseInt(h.slice(0, 2), 16), parseInt(h.slice(2, 4), 16), parseInt(h.slice(4, 6), 16)]);
      }
      for (const m of value.matchAll(/rgba?\((\d+),\s*(\d+),\s*(\d+)/g)) {
        colours.push([Number(m[1]), Number(m[2]), Number(m[3])]);
      }
      return colours.some(([r, g, b]) => {
        const max = Math.max(r, g, b);
        const min = Math.min(r, g, b);
        if (max === min || max - min < 40) return false;
        let hue = max === r ? (60 * (g - b)) / (max - min)
          : max === g ? 60 * (2 + (b - r) / (max - min))
          : 60 * (4 + (r - g) / (max - min));
        if (hue < 0) hue += 360;
        return hue >= 260 && hue <= 300 && b >= r;
      });
    };
    const snapshot = {
      gradients: [], elements: [], glossyBlobs: [], navText: "", pillBadges: [],
      headline: "", textElements: [], mainButtons: [], fakeReviews: [],
      spacing: [], corners: [], fonts: [], statBanners: [], tinyCaps: [],
      cards: [], bouncing: [],
    };
    const nav = document.querySelector("nav");
    snapshot.navText = nav ? nav.innerText : "";
    const h1 = document.querySelector("h1");
    snapshot.headline = h1 ? h1.innerText : "";
    snapshot.fonts = [getComputedStyle(document.body).fontFamily];
    const all = [...document.querySelectorAll("body *")].filter(visible).slice(0, 500);
    for (const el of all) {
      const style = getComputedStyle(el);
      const sel = selector(el);
      const bgImage = style.backgroundImage || "";
      if (bgImage.includes("gradient")) {
        snapshot.gradients.push({ selector: sel, purple: purpleHue(bgImage) });
      }
      const glow = (style.boxShadow && style.boxShadow !== "none"
        && /(\d+)px/g.test(style.boxShadow)
        && Math.max(...[...style.boxShadow.matchAll(/(\d+)px/g)].map((m) => Number(m[1]))) >= 10)
        || (style.textShadow && style.textShadow !== "none");
      const gradientText = bgImage.includes("gradient")
        && (style.webkitBackgroundClip === "text" || style.backgroundClip === "text");
      if (glow || gradientText) snapshot.elements.push({ selector: sel, glow, gradientText });
      if (bgImage.includes("radial-gradient")
        && (style.borderRadius === "50%" || Number.parseFloat(style.borderRadius) >= 100)) {
        snapshot.glossyBlobs.push(sel);
      }
      if (style.animationName && /bounce/i.test(style.animationName)) snapshot.bouncing.push(sel);
      if (Number.parseFloat(style.fontSize) <= 11
        && style.textTransform === "uppercase" && el.innerText.trim()) snapshot.tinyCaps.push(sel);
      const radius = Number.parseFloat(style.borderRadius);
      if (!Number.isNaN(radius)) snapshot.corners.push(radius);
      if (el.innerText.trim()) {
        snapshot.textElements.push({ centered: style.textAlign === "center" });
      }
      const cls = (el.className && typeof el.className === "string" ? el.className : "").toLowerCase();
      const id = (el.id || "").toLowerCase();
      if ((cls.includes("stat") || id.includes("stat")) && (el.innerText.match(/\d/g) || []).length >= 2) {
        snapshot.statBanners.push(sel);
      }
      if (/badge|pill/i.test(cls + id) && h1 && el.compareDocumentPosition(h1) & Node.DOCUMENT_POSITION_FOLLOWING) {
        snapshot.pillBadges.push(sel);
      }
    }
    // Prominent buttons: filled buttons and links with padding.
    for (const el of document.querySelectorAll("button, a")) {
      if (!visible(el)) continue;
      const style = getComputedStyle(el);
      const bg = style.backgroundColor;
      const filled = bg && bg !== "rgba(0, 0, 0, 0)" && bg !== "transparent";
      const padded = Number.parseFloat(style.paddingTop) >= 8
        && Number.parseFloat(style.paddingLeft) >= 12;
      if (filled && padded && el.innerText.trim()) snapshot.mainButtons.push(el.innerText.trim().slice(0, 40));
    }
    // Review-like text with no named source.
    for (const el of document.querySelectorAll("blockquote, figure, section, div")) {
      if (!visible(el)) continue;
      const text = el.innerText || "";
      if (/stars|testimonial|loved it|amazing product|best (app|tool|product)/i.test(text)
        && !el.querySelector("a, cite, time") && text.length < 400) {
        snapshot.fakeReviews.push(text.trim().slice(0, 80));
      }
      if (snapshot.fakeReviews.length >= 5) break;
    }
    // Spacing sample: margins and paddings of block-level elements.
    for (const el of all.slice(0, 100)) {
      const style = getComputedStyle(el);
      for (const prop of ["marginTop", "marginBottom", "paddingTop", "paddingBottom"]) {
        const v = Number.parseFloat(style[prop]);
        if (!Number.isNaN(v) && v > 0) snapshot.spacing.push(Math.round(v));
      }
    }
    // Cards: elements that look like cards, and whether each has an icon box.
    for (const el of document.querySelectorAll("[class*=card], article, section")) {
      if (!visible(el)) continue;
      const cls = typeof el.className === "string" ? el.className.toLowerCase() : "";
      if (!cls.includes("card") && el.tagName !== "ARTICLE") continue;
      const iconBox = !!el.querySelector("[class*=icon]");
      snapshot.cards.push({ selector: selector(el), iconBox });
      if (snapshot.cards.length >= 20) break;
    }
    // Visible text elements with resolved colours, for contrast.
    const textEls = [];
    const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    const seen = new Set();
    let node;
    while ((node = walker.nextNode())) {
      const text = node.textContent.trim();
      if (!text) continue;
      const el = node.parentElement;
      if (!el || seen.has(el) || !visible(el)) continue;
      seen.add(el);
      const style = getComputedStyle(el);
      textEls.push({
        text: text.slice(0, 60),
        fg: style.color,
        bg: effectiveBackground(el),
        fontSizePx: Number.parseFloat(style.fontSize),
        fontWeight: style.fontWeight,
        selector: selector(el),
      });
      if (textEls.length >= 200) break;
    }
    return { snapshot, textEls };
  });
}

function printResults(results, asJson) {
  if (asJson) {
    console.log(JSON.stringify({ results }, null, 2));
    return;
  }
  for (const r of results) {
    console.log(`${r.status.toUpperCase().padEnd(7)} ${r.id}  ${r.name} — ${r.detail}`);
  }
  const failed = results.filter((r) => r.status === "fail").length;
  const manual = results.filter((r) => r.status === "manual").length;
  console.log(`\n${results.length - failed - manual} passed, ${failed} failed, ${manual} manual (need a human).`);
}

async function main(argv) {
  const args = argv.slice(2);
  const url = args.find((a) => !a.startsWith("--"));
  const asJson = args.includes("--json");
  if (!url) {
    console.error("usage: node wcag-deslop-check.mjs <url> [--json]");
    return 2;
  }
  let chromium;
  try {
    ({ chromium } = await import("playwright"));
  } catch {
    console.error("Playwright cannot be imported from this script's folder. Run: npm install --prefix <the skill folder> playwright, then npx playwright install chromium (a plain npm install in your project is not found when the skill lives outside it).");
    return 2;
  }
  let browser;
  try {
    browser = await chromium.launch();
    const page = await browser.newPage();
    await page.goto(url, { waitUntil: "networkidle", timeout: 30000 });
    const { snapshot, textEls } = await collectSnapshot(page);
    const results = [];
    const contrastResults = textEls.map(checkContrastElement);
    const worst = contrastResults.filter((r) => r.status === "fail").slice(0, 10);
    const passedCount = contrastResults.filter((r) => r.status === "pass").length;
    if (worst.length > 0) {
      for (const w of worst) results.push(w);
      results.push({ id: "contrast", name: "WCAG contrast", status: "fail",
        detail: `${contrastResults.filter((r) => r.status === "fail").length} of ${textEls.length} text elements below their WCAG AA threshold (${passedCount} pass)` });
    } else {
      results.push({ id: "contrast", name: "WCAG contrast", status: "pass",
        detail: `${textEls.length} text elements checked, all meet their WCAG AA threshold (4.5:1 normal, 3:1 large)` });
    }
    for (const r of contrastResults.filter((x) => x.status === "manual")) results.push(r);
    results.push(NON_TEXT_MANUAL);
    results.push(...checkDeslop(snapshot));
    printResults(results, asJson);
    return results.some((r) => r.status === "fail") ? 1 : 0;
  } catch (err) {
    console.error(`could not check ${url}: ${err.message}`);
    return 2;
  } finally {
    if (browser) await browser.close();
  }
}

// Run only when node was started with this file, not when it is imported.
// Node loads its entry file from the real path, so argv[1] is resolved the
// same way: Windows paths, spaces, # and linked folders all match.
const entry = process.argv[1];
if (entry && existsSync(entry) && import.meta.url === pathToFileURL(realpathSync(entry)).href) {
  process.exitCode = await main(process.argv);
}
