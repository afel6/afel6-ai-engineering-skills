// wcag-deslop-check.mjs — automated WCAG contrast and de-slop DOM checks.
//
// This is the executable half of the real-world-testing skill's
// accessibility and de-slop sections. It loads a page in Playwright,
// computes WCAG contrast ratios for visible text against the thresholds
// the skill states (4.5:1 normal text, 3:1 large text), and runs the
// automatable half of the skill's 20 de-slop checks against the live
// DOM. The 3:1 threshold for non-text components is NOT automated: it
// is printed as a manual line on every run.
//
// How the contrast of one text element is worked out: the text colour
// is faded by its alpha and by the opacity of the element and its
// ancestors; the background is every colour painted behind the text,
// nearest first, blended down to the first solid colour or the white
// page; a gradient is judged at its worst colour stop. Colours are read
// as hex, rgb(), oklch(), oklab() and color(srgb ...). Text the script
// cannot judge (it sits on a picture, or a colour is in a notation not
// listed here) is printed as manual, and the run then fails: text that
// was not checked is never counted as a pass.
//
// What it does NOT do: the de-slop checks that need human taste stay
// MANUAL: "say what the product actually does", "make each card say
// something real" and "one bright moment" cannot be graded by a DOM
// query, and this script reports them as manual instead of pretending
// to pass them. The de-slop heuristics it does run are labelled
// heuristic in their output: they catch the common AI-slop patterns,
// they do not prove a page is tasteful.
//
// Usage (Playwright must be importable from this script's folder):
//   npm install --prefix <the folder that holds this script> playwright
//   npx playwright install chromium
//   node wcag-deslop-check.mjs https://example.com
//   node wcag-deslop-check.mjs file:///path/to/page.html
//   node wcag-deslop-check.mjs https://example.com --json
//
// Exit code 0 means every automated check passed; 1 means at least one
// failed, some text could not be checked, or the page was larger than
// the script reads; 2 means nothing was checked: the page could not be
// loaded, it answered with an HTTP error status (400 or above), it
// showed no visible text, Playwright is missing, or the command line
// was wrong. The three taste checks and the non-text line are manual
// and never fail the run.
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
  for (const m of value.matchAll(/okl(?:ch|ab)\([^)]*\)/gi)) {
    const c = parseColor(m[0]);
    if (c) colours.push([c.r, c.g, c.b]);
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

// How much of a page the collector reads. A page with more visible
// elements or more text elements than this is reported as not fully
// checked, and the run fails: the part that was not read is not a pass.
export const MAX_ELEMENTS = 5000;
export const MAX_TEXT_ELEMENTS = 5000;
// A shadow counts as a glow from this blur radius up (box-shadow only).
export const GLOW_MIN_BLUR_PX = 10;

const HYPE_WORDS = [
  "supercharge", "revolutionize", "revolutionise", "unlock", "unleash",
  "game-changing", "game changing", "cutting-edge", "cutting edge",
  "next-gen", "next gen", "ai-powered", "ai powered", "transform",
  "elevate", "empower", "seamless", "ultimate",
];

// Emoji ranges: pictographs, emoticons, dingbats, transport, flags.
const EMOJI_RE = /[\u{1F000}-\u{1FAFF}\u{2600}-\u{27BF}\u{2B00}-\u{2BFF}\u{FE0F}]/u;

// One number of a modern colour function: "0.5", "50%" (of scale) or
// "none" (read as 0). Returns NaN for anything else.
function component(token, scale) {
  if (token === "none") return 0;
  if (!/^[+-]?(\d+\.?\d*|\.\d+)(e[+-]?\d+)?(%|deg)?$/.test(token)) return Number.NaN;
  const n = parseFloat(token);
  return token.endsWith("%") ? (n / 100) * scale : n;
}

function gammaEncode(linear) {
  const c = Math.min(Math.max(linear, 0), 1);
  return 255 * (c <= 0.0031308 ? 12.92 * c : 1.055 * Math.pow(c, 1 / 2.4) - 0.055);
}

// OKLab to sRGB (Bjorn Ottosson's published matrices), clipped to the
// sRGB range the way a screen clips it.
function oklabToRgb(L, a, b) {
  const l = Math.pow(L + 0.3963377774 * a + 0.2158037573 * b, 3);
  const m = Math.pow(L - 0.1055613458 * a - 0.0638541728 * b, 3);
  const s = Math.pow(L - 0.0894841775 * a - 1.291485548 * b, 3);
  return {
    r: gammaEncode(4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s),
    g: gammaEncode(-1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s),
    b: gammaEncode(-0.0041960863 * l - 0.7034186147 * m + 1.707614701 * s),
  };
}

// Reads the notations a browser reports in computed styles: #rgb and
// #rrggbb, rgb()/rgba() with commas or spaces, oklch(), oklab() and
// color(srgb ...). Returns null for anything else (lab(), lch(),
// color(display-p3 ...), a keyword), so the caller can say it could not
// read the colour instead of guessing.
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
  const fn = text.match(/^(rgba?|oklch|oklab|color)\(([^()]*)\)$/);
  if (!fn) return null;
  const [main, alphaPart] = fn[2].split("/").map((part) => part.trim());
  const tokens = main.split(/[\s,]+/).filter(Boolean);
  let alpha = alphaPart === undefined ? 1 : component(alphaPart, 1);
  if (fn[1].startsWith("rgb")) {
    const parts = tokens.map((t) => component(t, 255));
    if (parts.length < 3 || parts.length > 4 || parts.some((n) => Number.isNaN(n))) return null;
    if (parts.length === 4 && alphaPart === undefined) alpha = component(tokens[3], 1);
    if (Number.isNaN(alpha)) return null;
    return { r: parts[0], g: parts[1], b: parts[2], a: alpha };
  }
  if (Number.isNaN(alpha)) return null;
  if (fn[1] === "color") {
    if (tokens[0] !== "srgb" || tokens.length !== 4) return null;
    const parts = tokens.slice(1).map((t) => component(t, 1));
    if (parts.some((n) => Number.isNaN(n))) return null;
    return { r: parts[0] * 255, g: parts[1] * 255, b: parts[2] * 255, a: alpha };
  }
  if (tokens.length !== 3) return null;
  const L = component(tokens[0], 1);
  let a = component(tokens[1], 0.4);
  let b = component(tokens[2], fn[1] === "oklch" ? 360 : 0.4);
  if ([L, a, b].some((n) => Number.isNaN(n))) return null;
  if (fn[1] === "oklch") {
    const hue = (b * Math.PI) / 180;
    [a, b] = [a * Math.cos(hue), a * Math.sin(hue)];
  }
  return { ...oklabToRgb(L, a, b), a: alpha };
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

const WHITE = { r: 255, g: 255, b: 255, a: 1 };
const COLOUR_TOKEN_RE = /#[0-9a-f]{3,8}\b|[a-z-]+\([^()]*\)/gi;

// The colour stops of a CSS gradient, or null when the value is not a
// plain gradient the script can read (a url() picture, a stop in a
// notation parseColor does not know).
function gradientStops(image) {
  if (!/gradient\(/.test(image) || /url\(/.test(image)) return null;
  const inner = image.slice(image.indexOf("(") + 1);
  const stops = [];
  for (const m of inner.matchAll(COLOUR_TOKEN_RE)) {
    if (/^[a-z-]*gradient\(/i.test(m[0])) continue;
    const colour = parseColor(m[0]);
    if (!colour) return null;
    stops.push(colour);
  }
  return stops.length > 0 ? stops : null;
}

// What is painted behind a text element. stack lists, nearest first,
// the element and its ancestors that paint something: { color, image }
// as computed styles report them. Returns { colors } - the solid colours
// the text can sit on, more than one when a gradient is involved - or
// { colors: null, reason } when the background cannot be worked out.
// Pure, so it is unit-tested without a browser.
export function resolveBackground(stack) {
  const layers = [];
  let solid = false;
  for (const entry of Array.isArray(stack) ? stack : []) {
    const image = typeof entry.image === "string" && entry.image !== "none" ? entry.image : "";
    if (image) layers.push({ image });
    const text = typeof entry.color === "string" ? entry.color.trim() : "";
    if (text && text !== "transparent") {
      const colour = parseColor(text);
      if (!colour) return { colors: null, reason: `background colour ${text} is in a notation the script does not read` };
      if (colour.a > 0) layers.push({ colour });
      if (colour.a >= 1) { solid = true; break; }
    }
  }
  let colors = [WHITE];
  for (const layer of layers.reverse()) {
    if (layer.colour) {
      colors = colors.map((under) => blendOver(layer.colour, under));
      continue;
    }
    const stops = gradientStops(layer.image);
    if (!stops) return { colors: null, reason: "the text sits on a background image, which the script cannot read" };
    colors = colors.flatMap((under) => stops.map((stop) => blendOver(stop, under))).slice(0, 64);
  }
  return { colors, solid };
}

// One text element, already resolved to plain data by the collector:
// { text, fg, bg, bgStack, opacity, fontSizePx, fontWeight, selector }.
// bgStack (see resolveBackground) wins over bg; bg alone is blended over
// white when it is see-through. opacity fades the text colour.
export function checkContrastElement(el) {
  const name = el.selector || String(el.text || "").slice(0, 40);
  const manual = (why) => ({ id: "contrast", name: "WCAG contrast", status: "manual",
    detail: `could not check ${name}: ${why}` });
  const declared = parseColor(el.fg);
  if (!declared) return manual(`could not parse colours (fg ${el.fg}, bg ${el.bg})`);
  const back = resolveBackground(Array.isArray(el.bgStack) ? el.bgStack : [{ color: el.bg, image: "none" }]);
  if (!Array.isArray(el.bgStack) && !parseColor(el.bg)) return manual(`could not parse colours (fg ${el.fg}, bg ${el.bg})`);
  if (!back.colors) return manual(back.reason);
  const opacity = typeof el.opacity === "number" && el.opacity >= 0 && el.opacity < 1 ? el.opacity : 1;
  const fg = { ...declared, a: (typeof declared.a === "number" ? declared.a : 1) * opacity };
  let ratio = Infinity;
  const sides = new Set();
  for (const bg of back.colors) {
    const seen = blendOver(fg, bg);
    ratio = Math.min(ratio, contrastRatio(seen, bg));
    sides.add(Math.sign(relativeLuminance(seen) - relativeLuminance(bg)));
  }
  // Lighter than one end of a gradient and darker than the other: on the
  // way between them the text has the colour of its background.
  if (sides.has(1) && sides.has(-1)) ratio = 1;
  const threshold = contrastThreshold(el);
  const label = `${name}: ${ratio.toFixed(2)}:1, needs ${threshold}:1`;
  return {
    id: "contrast",
    name: "WCAG contrast",
    status: ratio >= threshold ? "pass" : "fail",
    ratio, threshold,
    detail: label,
  };
}

// True when a computed box-shadow or text-shadow value holds a glow: a
// shadow with a blur of at least minBlurPx whose colour is not a plain
// dark neutral. "rgba(0, 0, 0, 0.1) 0px 4px 12px" is an ordinary drop
// shadow and is not a glow; a purple, blue or white halo is. A shadow
// whose colour cannot be read counts as a glow. Pure.
export function isGlowShadow(value, minBlurPx) {
  if (typeof value !== "string" || !value || value === "none") return false;
  for (const part of value.split(/,(?![^(]*\))/)) {
    const token = (part.match(COLOUR_TOKEN_RE) || [])[0];
    const lengths = [...part.replace(COLOUR_TOKEN_RE, " ").matchAll(/(-?\d*\.?\d+)px/g)].map((m) => Number(m[1]));
    const blur = lengths.length >= 3 ? lengths[2] : 0;
    if (lengths.length < 2 || blur < minBlurPx) continue;
    const colour = token ? parseColor(token) : null;
    if (!colour) return true;
    const max = Math.max(colour.r, colour.g, colour.b);
    const min = Math.min(colour.r, colour.g, colour.b);
    if (max - min >= 40 || max >= 128) return true;
  }
  return false;
}

// True when the first family of a computed font-family list is Inter or
// one of its cuts (Inter var, Inter Tight, Inter Display). Interstate
// and a fallback Inter later in the list are not.
function isInter(fontFamily) {
  const first = String(fontFamily).split(",")[0].trim().replace(/^["']|["']$/g, "").toLowerCase();
  return /^inter(\s+(var|variable|tight|display))?$/.test(first);
}

// A de-slop snapshot is plain data collected from the page (see
// collectSnapshot below). Every check below is a pure function of it.
export function checkDeslop(snapshot) {
  const results = [];
  const fail = (id, name, detail) => results.push({ id, name, status: "fail", detail });
  const pass = (id, name, detail) => results.push({ id, name, status: "pass", detail });
  const manual = (id, name, detail) => results.push({ id, name, status: "manual", detail });

  // Kill the purple gradient.
  const purple = snapshot.gradients.filter((g) => (typeof g.value === "string" ? isPurpleGradient(g.value) : g.purple));
  if (purple.length > 0) fail("deslop-01", "Kill the purple gradient",
    `purple gradient on ${purple.map((g) => g.selector).join(", ")} (heuristic: gradient with a purple hue)`);
  else pass("deslop-01", "Kill the purple gradient", "no purple gradient found");

  // Use no gradient text.
  const gradientText = snapshot.elements.filter((e) => e.gradientText);
  if (gradientText.length > 0) fail("deslop-02", "Use no gradient text",
    `gradient text on ${gradientText.map((e) => e.selector).join(", ")}`);
  else pass("deslop-02", "Use no gradient text", "no gradient text found");

  // Lose the glow.
  // The collector hands over the raw shadow values; data from an older
  // collector carries only a glow flag, which is still honoured.
  const glowing = snapshot.elements.filter((e) => (
    typeof e.boxShadow === "string" || typeof e.textShadow === "string"
      ? isGlowShadow(e.boxShadow, GLOW_MIN_BLUR_PX) || isGlowShadow(e.textShadow, 0)
      : e.glow));
  if (glowing.length > 0) fail("deslop-03", "Lose the glow",
    `glow on ${glowing.map((e) => e.selector).join(", ")} (heuristic: a coloured or light box-shadow with a blur of ${GLOW_MIN_BLUR_PX}px or more, or a coloured or light text-shadow; a dark neutral drop shadow is not a glow)`);
  else pass("deslop-03", "Lose the glow", "no glow found");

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
    "needs a human read of the headline: a DOM query cannot tell whether the words describe the product");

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
  if (snapshot.fonts.some(isInter)) fail("deslop-14", "Pick a font that is not Inter",
    "Inter is the body font (heuristic: the first family of the computed font-family is Inter)");
  else pass("deslop-14", "Pick a font that is not Inter", "body font is not Inter");

  // Ditch the stat banner.
  if (snapshot.statBanners.length > 0) fail("deslop-15", "Ditch the stat banner",
    `stat banner found: ${snapshot.statBanners.join(", ")} (heuristic: class or id holding "stat", but not status, state, static or station, with 2 or more digits)`);
  else pass("deslop-15", "Ditch the stat banner", "no stat banner found");

  // Use no tiny all-caps labels.
  if (snapshot.tinyCaps.length > 0) fail("deslop-16", "Use no tiny all-caps labels",
    `tiny all-caps label on ${snapshot.tinyCaps.join(", ")}`);
  else pass("deslop-16", "Use no tiny all-caps labels", "no tiny all-caps labels found");

  // Do not put an icon box in every card.
  if (snapshot.cards.length > 1 && snapshot.cards.every((c) => c.iconBox)) fail("deslop-17", "Do not put an icon box in every card",
    `all ${snapshot.cards.length} cards carry an icon box`);
  else pass("deslop-17", "Do not put an icon box in every card",
    snapshot.cards.length === 0 ? "no cards found"
      : snapshot.cards.length === 1 ? "one card found, so there is no row of icon boxes"
        : "not every card carries an icon box");

  // Make each card say something real.
  manual("deslop-18", "Make each card say something real",
    "needs a human read: a DOM query cannot tell generic card copy from real copy");

  // Stop the bouncing animations.
  if (snapshot.bouncing.length > 0) fail("deslop-19", "Stop the bouncing animations",
    `bouncing animation on ${snapshot.bouncing.join(", ")}`);
  else pass("deslop-19", "Stop the bouncing animations", "no bouncing animation found");

  // Give the page one thing worth looking at — one bright moment.
  manual("deslop-20", "Give the page one bright moment",
    "needs a human look at the page: a DOM query cannot tell what draws the eye");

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
  return page.evaluate(({ maxElements, maxTextElements }) => {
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
    const painted = (bg) => bg && bg !== "rgba(0, 0, 0, 0)" && bg !== "transparent";
    const effectiveBackground = (el) => {
      let node = el;
      while (node) {
        const bg = getComputedStyle(node).backgroundColor;
        if (painted(bg)) return bg;
        node = node.parentElement;
      }
      return "rgb(255, 255, 255)";
    };
    // Everything painted behind an element, nearest first, plus the
    // opacity of the element and its ancestors multiplied together. The
    // raw values go back to the script, which does the colour maths.
    const behind = (el) => {
      const stack = [];
      let opacity = 1;
      for (let node = el; node; node = node.parentElement) {
        const style = getComputedStyle(node);
        const image = style.backgroundImage && style.backgroundImage !== "none" ? style.backgroundImage : "none";
        if (painted(style.backgroundColor) || image !== "none") {
          stack.push({ color: painted(style.backgroundColor) ? style.backgroundColor : "", image });
        }
        const own = Number.parseFloat(style.opacity);
        if (!Number.isNaN(own)) opacity *= own;
      }
      return { stack, opacity };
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
    const everyVisible = [...document.querySelectorAll("body *")].filter(visible);
    const all = everyVisible.slice(0, maxElements);
    snapshot.totals = { elements: everyVisible.length, textElements: 0 };
    for (const el of all) {
      const style = getComputedStyle(el);
      const sel = selector(el);
      const bgImage = style.backgroundImage || "";
      if (bgImage.includes("gradient")) {
        snapshot.gradients.push({ selector: sel, purple: purpleHue(bgImage), value: bgImage });
      }
      const glow = (style.boxShadow && style.boxShadow !== "none"
        && /(\d+)px/g.test(style.boxShadow)
        && Math.max(...[...style.boxShadow.matchAll(/(\d+)px/g)].map((m) => Number(m[1]))) >= 10)
        || (style.textShadow && style.textShadow !== "none");
      const gradientText = bgImage.includes("gradient")
        && (style.webkitBackgroundClip === "text" || style.backgroundClip === "text");
      const boxShadow = style.boxShadow || "none";
      const textShadow = style.textShadow || "none";
      if (glow || gradientText || boxShadow !== "none" || textShadow !== "none") {
        snapshot.elements.push({ selector: sel, glow: !!glow, gradientText, boxShadow, textShadow });
      }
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
      if (/stat(?!us|e|ic|ion)/.test(`${cls} ${id}`) && (el.innerText.match(/\d/g) || []).length >= 2) {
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
      snapshot.totals.textElements += 1;
      if (textEls.length >= maxTextElements) continue;
      const style = getComputedStyle(el);
      const { stack, opacity } = behind(el);
      textEls.push({
        text: text.slice(0, 60),
        fg: style.color,
        bg: effectiveBackground(el),
        bgStack: stack,
        opacity,
        fontSizePx: Number.parseFloat(style.fontSize),
        fontWeight: style.fontWeight,
        selector: selector(el),
      });
    }
    return { snapshot, textEls };
  }, { maxElements: MAX_ELEMENTS, maxTextElements: MAX_TEXT_ELEMENTS });
}

// Every result line of one run, from what the collector returned. Pure,
// so the rules "unchecked text is not a pass" and "a page cut off at the
// limits is not a pass" are unit-tested without a browser.
export function buildResults({ snapshot, textEls }) {
  const results = [];
  const contrastResults = textEls.map(checkContrastElement);
  const failed = contrastResults.filter((r) => r.status === "fail");
  const unchecked = contrastResults.filter((r) => r.status === "manual");
  const passedCount = contrastResults.filter((r) => r.status === "pass").length;
  if (failed.length > 0) {
    for (const w of failed.slice(0, 10)) results.push(w);
    results.push({ id: "contrast", name: "WCAG contrast", status: "fail",
      detail: `${failed.length} of ${textEls.length} text elements below their WCAG AA threshold (${passedCount} pass)` });
  } else if (unchecked.length === 0) {
    results.push({ id: "contrast", name: "WCAG contrast", status: "pass",
      detail: `${textEls.length} text elements checked, all meet their WCAG AA threshold (4.5:1 normal, 3:1 large)` });
  }
  for (const r of unchecked.slice(0, 10)) results.push(r);
  if (unchecked.length > 0) {
    results.push({ id: "contrast", name: "WCAG contrast", status: "fail",
      detail: `${unchecked.length} of ${textEls.length} text elements could not be checked: check them by hand. Unchecked text is not a pass` });
  }
  const totals = snapshot.totals || {};
  if (totals.elements > MAX_ELEMENTS || totals.textElements > MAX_TEXT_ELEMENTS) {
    results.push({ id: "coverage", name: "Whole page read", status: "fail",
      detail: `the page has ${totals.elements} visible elements and ${totals.textElements} text elements; only the first ${MAX_ELEMENTS} and ${MAX_TEXT_ELEMENTS} are read, so part of it was not checked. Check a smaller page or split it` });
  }
  results.push(NON_TEXT_MANUAL);
  results.push(...checkDeslop(snapshot));
  return results;
}

function printResults(results, asJson) {
  if (asJson) {
    console.log(JSON.stringify({ results }, null, 2));
    return;
  }
  for (const r of results) {
    console.log(`${r.status.toUpperCase().padEnd(7)} ${r.id}  ${r.name} - ${r.detail}`);
  }
  const failed = results.filter((r) => r.status === "fail").length;
  const manual = results.filter((r) => r.status === "manual").length;
  console.log(`\n${results.length - failed - manual} passed, ${failed} failed, ${manual} manual (need a human).`);
}

const USAGE = "usage: node wcag-deslop-check.mjs <url> [--json]";

const HELP = `${USAGE}

Loads the page in Chromium (needs Playwright where this script can import it),
checks every visible text element against WCAG AA contrast and runs the
automatable de-slop checks. --json prints the results as JSON.

exit 0  every automated check passed (checks marked manual still need a human)
exit 1  a check failed, or part of the page could not be checked
exit 2  nothing was checked: bad command line, Playwright missing, the page
        did not load, the server answered HTTP 400 or above, or the page
        shows no visible text`;

async function main(argv) {
  const args = argv.slice(2);
  if (args.includes("--help") || args.includes("-h")) {
    console.log(HELP);
    return 0;
  }
  const urls = args.filter((a) => !a.startsWith("-"));
  const asJson = args.includes("--json");
  if (urls.length !== 1 || args.some((a) => a.startsWith("-") && a !== "--json")) {
    console.error(USAGE);
    return 2;
  }
  const url = urls[0];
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
    const response = await page.goto(url, { waitUntil: "networkidle", timeout: 30000 });
    const status = response && typeof response.status === "function" ? response.status() : 0;
    if (status >= 400) {
      console.error(`could not check ${url}: the server answered HTTP ${status}, so the page shown is an error page; nothing was checked`);
      return 2;
    }
    const { snapshot, textEls } = await collectSnapshot(page);
    if (textEls.length === 0) {
      console.error(`could not check ${url}: the page shows no visible text (blank, or not rendered); nothing was checked`);
      return 2;
    }
    const results = buildResults({ snapshot, textEls });
    printResults(results, asJson);
    return results.some((r) => r.status === "fail") ? 1 : 0;
  } catch (err) {
    console.error(`could not check ${url}: ${String(err && err.message ? err.message : err).split("\n")[0]}`);
    return 2;
  } finally {
    if (browser) await browser.close().catch(() => {});
  }
}

// Run only when node was started with this file, not when it is imported.
// Node loads its entry file from the real path, so argv[1] is resolved the
// same way: Windows paths, spaces, # and linked folders all match.
const entry = process.argv[1];
if (entry && existsSync(entry) && import.meta.url === pathToFileURL(realpathSync(entry)).href) {
  process.exitCode = await main(process.argv);
}
