"""Max-test regression tests, group gG: wcag-deslop-check.mjs end to end.

Playwright is not needed and no real browser is run. The script is copied
into a temp folder beside a stand-in "playwright" package (STUB below): a
tiny fake DOM that runs the script's own in-page collector on pages
described in PAGES. That reaches main(), the collector and the pure checks,
but it is not Chromium: what a real browser reports for a real page is not
tested here.

Before the max-test fixes the script exited 0 on a blank page, on an HTTP
404 or 500 error page, on low-contrast text after the first 200 text
elements, on text in oklch() colours, on text faded by opacity, and on
text over a see-through or gradient background; and it failed clean pages
for an ordinary drop shadow, a class named order-status and the font
Interstate. Skipped when node is not on PATH. Run from the repo root:

    python -m unittest discover -s scripts/tests -p "test_max_gG_wcag.py" -v
"""

import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

NODE = shutil.which("node")
REPO = Path(__file__).resolve().parents[2]
FOLDER = REPO / "examples" / "real-world-testing"
SCRIPT = FOLDER / "wcag-deslop-check.mjs"
UNIT_TESTS = FOLDER / "wcag-deslop-check.test.mjs"
RUN_TIMEOUT_SECONDS = 120

STUB = r"""// A stand-in for the "playwright" package, for machines where Playwright is
// not installed. NOT a browser: it builds a tiny fake DOM from a page
// description (see pages.mjs) and runs the script's own in-page collector
// against it. It honours display:none, visibility, inherited text styles,
// document order and the selectors the collector uses, and nothing else.
// Pages come from the module named by WCAG_STUB_PAGES, keyed by URL.
import { pathToFileURL } from "node:url";

const INHERITED = ["color", "fontSize", "fontWeight", "fontFamily", "textAlign", "textTransform", "visibility"];
const DEFAULTS = {
  color: "rgb(0, 0, 0)", backgroundColor: "rgba(0, 0, 0, 0)", backgroundImage: "none",
  boxShadow: "none", textShadow: "none", borderRadius: "0px", animationName: "none",
  display: "block", visibility: "visible", fontSize: "16px", fontWeight: "400",
  fontFamily: "Georgia, serif", textAlign: "start", textTransform: "none",
  marginTop: "0px", marginBottom: "0px", paddingTop: "0px", paddingBottom: "0px",
  paddingLeft: "0px", webkitBackgroundClip: "border-box", backgroundClip: "border-box", opacity: "1",
};

class El {
  constructor(tag, attrs, kids) {
    this.tagName = tag.toUpperCase();
    this.id = attrs.id || "";
    this.className = attrs.class || "";
    this.decl = attrs.style || {};
    this.size = attrs.size || null; // [w, h] to force a box size
    this.parentElement = null;
    this.childNodes = [];
    for (const k of kids) {
      const node = typeof k === "string" ? { textContent: k, parentElement: this, isText: true } : k;
      node.parentElement = this;
      this.childNodes.push(node);
    }
  }
  get children() { return this.childNodes.filter((n) => !n.isText); }
  descendants() {
    const out = [];
    for (const c of this.children) { out.push(c); out.push(...c.descendants()); }
    return out;
  }
  textNodes() {
    const out = [];
    for (const c of this.childNodes) { if (c.isText) out.push(c); else out.push(...c.textNodes()); }
    return out;
  }
  computed() {
    const base = this.parentElement ? this.parentElement.computed() : {};
    const style = { ...DEFAULTS };
    for (const k of INHERITED) if (base[k] !== undefined) style[k] = base[k];
    return Object.assign(style, this.decl);
  }
  rendered() {
    for (let n = this; n; n = n.parentElement) if (n.computed().display === "none") return false;
    return true;
  }
  getBoundingClientRect() {
    if (!this.rendered()) return { width: 0, height: 0 };
    if (this.size) return { width: this.size[0], height: this.size[1] };
    return { width: 120, height: 24 };
  }
  get innerText() {
    if (!this.rendered()) return "";
    let out = "";
    for (const c of this.childNodes) {
      if (c.isText) out += c.textContent;
      else if (c.computed().display !== "none" && c.computed().visibility !== "hidden") out += " " + c.innerText + " ";
    }
    return out.replace(/\s+/g, " ").trim();
  }
  matches(sel) {
    return sel.split(",").map((s) => s.trim()).some((s) => {
      const attr = s.match(/^\[class\*=([\w-]+)\]$/);
      if (attr) return this.className.includes(attr[1]);
      return this.tagName === s.toUpperCase();
    });
  }
  querySelectorAll(sel) { return this.descendants().filter((e) => e.matches(sel)); }
  querySelector(sel) { return this.querySelectorAll(sel)[0] || null; }
  compareDocumentPosition(other) { return other.order > this.order ? 4 : 2; }
}

export const h = (tag, attrs = {}, ...kids) => new El(tag, attrs, kids);

function makeDocument(body) {
  const html = new El("html", {}, [body]);
  [html, ...html.descendants()].forEach((e, i) => { e.order = i; });
  return {
    body,
    documentElement: html,
    querySelector: (sel) => html.querySelector(sel),
    querySelectorAll: (sel) => (sel.trim() === "body *" ? body.descendants() : html.querySelectorAll(sel)),
    createTreeWalker: (root) => {
      const nodes = root.textNodes();
      let i = 0;
      return { nextNode: () => nodes[i++] || null };
    },
  };
}

async function loadPages() {
  const file = process.env.WCAG_STUB_PAGES;
  if (!file) throw new Error("WCAG_STUB_PAGES is not set");
  return (await import(pathToFileURL(file).href)).pages;
}

export const chromium = {
  async launch() {
    return {
      async newPage() {
        let page = null;
        return {
          async goto(url) {
            const pages = await loadPages();
            page = pages[url];
            if (!page) throw new Error(`net::ERR_NAME_NOT_RESOLVED at ${url}`);
            if (page.throws) throw new Error(page.throws);
            const status = page.status || 200;
            return { status: () => status, ok: () => status === 0 || (status >= 200 && status <= 299) };
          },
          async evaluate(fn, arg) {
            globalThis.document = makeDocument(page.body());
            globalThis.getComputedStyle = (el) => el.computed();
            globalThis.Node = { DOCUMENT_POSITION_FOLLOWING: 4 };
            globalThis.NodeFilter = { SHOW_TEXT: 4 };
            return JSON.parse(JSON.stringify(await fn(arg)));
          },
        };
      },
      async close() {},
    };
  },
};
"""

PAGES = r"""
import { h } from "./node_modules/playwright/index.mjs";

const WHITE = "rgb(255, 255, 255)";
const P = { marginTop: "16px", marginBottom: "16px" };
const BTN = { backgroundColor: "rgb(26, 92, 42)", color: WHITE, paddingTop: "12px", paddingBottom: "12px", paddingLeft: "24px", borderRadius: "8px" };
const grey = (v) => `rgb(${v}, ${v}, ${v})`;
const many = (n) => Array.from({ length: n }, (_, i) => h("p", { style: P }, `Line ${i} of the changelog.`));
// A clean landing page; opts add or change parts.
const page = (opts = {}) => () => h("body", { style: { backgroundColor: WHITE, color: "rgb(26, 26, 26)", ...(opts.body || {}) } },
  h("nav", {}, h("a", {}, "Home"), h("a", {}, "Pricing")),
  ...(opts.top || []),
  h("main", { style: { paddingTop: "32px", paddingBottom: "32px" } },
    h("h1", { style: { fontSize: "32px", fontWeight: "700", marginTop: "24px", marginBottom: "24px", ...(opts.h1Style || {}) } }, "Know every squirrel in your yard by name"),
    h("p", { style: { ...P, ...(opts.pStyle || {}) } }, "Squirrelify matches each squirrel that visits your garden to a name."),
    h("a", { class: "btn", style: BTN }, "Start watching"),
    h("article", { style: { borderRadius: "8px", paddingTop: "16px", paddingBottom: "16px", ...(opts.cardStyle || {}) } }, h("p", { style: P }, "See which squirrels came today."), ...(opts.inCard || [])),
    ...(opts.extra || [])));

export const pages = {
  "https://t.test/clean": { body: page() },
  "https://t.test/blank": { body: () => h("body", {}) },
  "https://t.test/hidden": { body: () => h("body", {}, h("div", { id: "root", style: { display: "none" } }, h("p", {}, "Loading"))) },
  "https://t.test/404": { status: 404, body: page() },
  "https://t.test/500": { status: 500, body: page() },
  "https://t.test/refused": { throws: "net::ERR_CONNECTION_REFUSED at https://t.test/refused" },
  "https://t.test/footer": { body: page({ extra: [...many(260), h("footer", {}, h("p", { style: { color: grey(190) } }, "Terms and privacy."))] }) },
  "https://t.test/late-glow": { body: page({ extra: [...many(600), h("div", { class: "promo", style: { boxShadow: "rgba(168, 85, 247, 0.9) 0px 0px 24px 0px" } }, "New")] }) },
  "https://t.test/long-clean": { body: page({ extra: many(700) }) },
  "https://t.test/oklch-light": { body: page({ body: { backgroundColor: "oklch(1 0 0)" }, pStyle: { color: "oklch(0.872 0.01 258.338)" } }) },
  "https://t.test/oklch-dark": { body: page({ body: { backgroundColor: "oklch(1 0 0)", color: "oklch(0.21 0.034 264.665)" } }) },
  "https://t.test/lab": { body: page({ pStyle: { color: "lab(85 0 0)" } }) },
  "https://t.test/opacity": { body: page({ pStyle: { opacity: "0.35" } }) },
  "https://t.test/parent-opacity": { body: page({ extra: [h("div", { style: { opacity: "0.4" } }, h("p", { style: P }, "Secondary details."))] }) },
  "https://t.test/white-on-tint": { body: page({ extra: [h("section", { style: { backgroundColor: "rgba(0, 0, 0, 0.05)" } }, h("p", { style: { color: WHITE } }, "Offer ends Friday."))] }) },
  "https://t.test/dark-on-tint": { body: page({ extra: [h("section", { style: { backgroundColor: "rgba(0, 0, 0, 0.04)" } }, h("p", { style: P }, "A note in a tinted panel."))] }) },
  "https://t.test/dark-raised": { body: page({ body: { backgroundColor: grey(20), color: grey(235) }, extra: [h("section", { style: { backgroundColor: "rgba(255, 255, 255, 0.08)" } }, h("p", { style: { color: grey(90) } }, "Last synced two minutes ago."))] }) },
  "https://t.test/dark-gradient": { body: page({ top: [h("div", { class: "hero", style: { backgroundImage: "linear-gradient(rgb(0, 0, 0), rgb(60, 60, 60))" } }, h("p", { style: { color: grey(30) } }, "Watch the forest wake up"))] }) },
  "https://t.test/light-gradient": { body: page({ body: { backgroundImage: "linear-gradient(rgb(255, 255, 255), rgb(245, 245, 245))" } }) },
  "https://t.test/photo": { body: page({ top: [h("div", { class: "hero", style: { backgroundImage: 'url("https://t.test/night.jpg")' } }, h("p", { style: { color: grey(40) } }, "Watch the forest wake up"))] }) },
  "https://t.test/oklch-purple": { body: page({ top: [h("div", { class: "hero", style: { backgroundColor: "rgb(126, 34, 206)", backgroundImage: "linear-gradient(to right, oklch(0.558 0.288 302.321), oklch(0.541 0.281 293.009))" } }, h("p", { style: { color: WHITE } }, "Welcome"))] }) },
  "https://t.test/drop-shadow": { body: page({ cardStyle: { boxShadow: "rgba(0, 0, 0, 0.1) 0px 4px 12px 0px" }, h1Style: { textShadow: "rgba(0, 0, 0, 0.3) 0px 1px 2px" } }) },
  "https://t.test/glow": { body: page({ cardStyle: { boxShadow: "rgba(168, 85, 247, 0.9) 0px 0px 24px 0px" } }) },
  "https://t.test/order-status": { body: page({ extra: [h("div", { class: "order-status" }, "Order 1234 shipped on 12 May")] }) },
  "https://t.test/stat-banner": { body: page({ extra: [h("div", { class: "statBanner" }, "10,000 users, 99% happy")] }) },
  "https://t.test/interstate": { body: page({ body: { fontFamily: "Interstate, Arial, sans-serif" } }) },
  "https://t.test/one-icon-card": { body: page({ inCard: [h("span", { class: "icon" }, "*")] }) },
};
"""


@unittest.skipIf(NODE is None, "node is not on PATH")
class TestPureLogicUnitTests(unittest.TestCase):
    """The .test.mjs file beside the script was run by no test and no CI step."""

    def test_node_unit_tests_pass(self):
        # TAP, not the default: newer Node prints its spec format even into a pipe.
        proc = subprocess.run([NODE, "--test", "--test-reporter=tap", str(UNIT_TESTS)],
                              capture_output=True, text=True,
                              encoding="utf-8", timeout=RUN_TIMEOUT_SECONDS)
        self.assertEqual(proc.returncode, 0, proc.stdout[-3000:] + proc.stderr[-1000:])
        self.assertRegex(proc.stdout, r"(?m)^# fail 0$")
        self.assertNotRegex(proc.stdout, r"(?m)^# pass 0$")


@unittest.skipIf(NODE is None, "node is not on PATH")
class TestHelp(unittest.TestCase):
    """--help printed the usage line on stderr and exited 2, like a mistyped command."""

    def test_help_exits_0_and_explains_the_exit_codes_without_playwright(self):
        for flag in ("--help", "-h"):
            with self.subTest(flag=flag):
                proc = subprocess.run([NODE, str(SCRIPT), flag], capture_output=True, text=True,
                                      encoding="utf-8", timeout=RUN_TIMEOUT_SECONDS)
                self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
                self.assertEqual(proc.stderr, "")
                self.assertIn("usage: node wcag-deslop-check.mjs <url> [--json]", proc.stdout)
                for line in ("exit 0", "exit 1", "exit 2"):
                    self.assertIn(line, proc.stdout)
                self.assertTrue(proc.stdout.isascii())


@unittest.skipIf(NODE is None, "node is not on PATH")
class TestWithStubBrowser(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = Path(tempfile.mkdtemp(prefix="max-gG-wcag-"))
        shutil.copy(SCRIPT, cls.root)
        package = cls.root / "node_modules" / "playwright"
        package.mkdir(parents=True)
        (package / "index.mjs").write_text(STUB, encoding="utf-8")
        (package / "package.json").write_text(json.dumps(
            {"name": "playwright", "version": "0.0.0-stub", "type": "module", "exports": "./index.mjs"}),
            encoding="utf-8")
        (cls.root / "pages.mjs").write_text(PAGES, encoding="utf-8")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(str(cls.root), True)

    def run_page(self, name, *flags):
        env = dict(os.environ, WCAG_STUB_PAGES=str(self.root / "pages.mjs"))
        proc = subprocess.run([NODE, str(self.root / SCRIPT.name), f"https://t.test/{name}", *flags],
                              capture_output=True, text=True, encoding="utf-8", env=env,
                              timeout=RUN_TIMEOUT_SECONDS)
        self.assertNotRegex(proc.stderr, r"\n\s+at ", "a stack trace was printed")
        return proc

    def failing(self, name):
        """(exit code, ids of the failed checks, all results) of a --json run."""
        proc = self.run_page(name, "--json")
        self.assertIn(proc.returncode, (0, 1), proc.stderr)
        results = json.loads(proc.stdout)["results"]
        return proc.returncode, [r["id"] for r in results if r["status"] == "fail"], results

    def assert_passes(self, name):
        code, failed, _ = self.failing(name)
        self.assertEqual((code, failed), (0, []), name)

    def assert_fails(self, name, check_id):
        code, failed, results = self.failing(name)
        self.assertEqual(code, 1, name)
        self.assertIn(check_id, failed, name)
        return results

    def assert_not_checked(self, name, needle):
        proc = self.run_page(name)
        self.assertEqual(proc.returncode, 2, proc.stdout[-500:] + proc.stderr)
        self.assertEqual(proc.stdout, "")
        self.assertEqual(len(proc.stderr.strip().splitlines()), 1, proc.stderr)
        self.assertIn(needle, proc.stderr)

    # guards: true before and after the fixes
    def test_guard_clean_page_passes(self):
        self.assert_passes("clean")

    def test_guard_navigation_error_exits_2(self):
        self.assert_not_checked("refused", "ERR_CONNECTION_REFUSED")

    def test_guard_coloured_glow_still_fails(self):
        self.assert_fails("glow", "deslop-03")

    def test_guard_stat_banner_still_fails(self):
        self.assert_fails("stat-banner", "deslop-15")

    # a run that read nothing must not exit 0
    def test_blank_page_exits_2(self):
        self.assert_not_checked("blank", "no visible text")

    def test_page_with_everything_hidden_exits_2(self):
        self.assert_not_checked("hidden", "no visible text")

    def test_http_error_pages_exit_2(self):
        self.assert_not_checked("404", "HTTP 404")
        self.assert_not_checked("500", "HTTP 500")

    # coverage
    def test_low_contrast_footer_after_260_paragraphs_fails(self):
        self.assert_fails("footer", "contrast")

    def test_glow_after_600_elements_fails(self):
        self.assert_fails("late-glow", "deslop-03")

    def test_long_clean_page_still_passes(self):
        self.assert_passes("long-clean")

    # colours
    def test_light_oklch_text_fails_and_dark_oklch_text_passes(self):
        self.assert_fails("oklch-light", "contrast")
        self.assert_passes("oklch-dark")

    def test_unreadable_colour_format_is_not_a_pass(self):
        results = self.assert_fails("lab", "contrast")
        details = " ".join(r["detail"] for r in results if r["id"] == "contrast")
        self.assertIn("could not be checked", details)

    def test_text_faded_by_opacity_fails(self):
        self.assert_fails("opacity", "contrast")
        self.assert_fails("parent-opacity", "contrast")

    # backgrounds
    def test_see_through_backgrounds_are_blended(self):
        self.assert_fails("white-on-tint", "contrast")
        self.assert_passes("dark-on-tint")
        self.assert_fails("dark-raised", "contrast")

    def test_text_over_gradients_and_pictures(self):
        self.assert_fails("dark-gradient", "contrast")
        self.assert_passes("light-gradient")
        results = self.assert_fails("photo", "contrast")
        self.assertTrue(any("background image" in r["detail"] for r in results))

    # de-slop
    def test_purple_gradient_in_oklch_fails(self):
        self.assert_fails("oklch-purple", "deslop-01")

    def test_honest_pages_that_used_to_fail_now_pass(self):
        for name in ("drop-shadow", "order-status", "interstate", "one-icon-card"):
            with self.subTest(page=name):
                self.assert_passes(name)

    # command line
    def test_unknown_option_and_second_url_print_usage_and_exit_2(self):
        for flags in (("--jsno",), ("https://t.test/clean",)):
            with self.subTest(flags=flags):
                proc = self.run_page("clean", *flags)
                self.assertEqual((proc.returncode, proc.stdout), (2, ""))
                self.assertIn("usage: node wcag-deslop-check.mjs <url> [--json]", proc.stderr)

    def test_text_output_is_ascii_and_counts_add_up(self):
        proc = self.run_page("footer")
        self.assertEqual(proc.returncode, 1)
        proc.stdout.encode("ascii")  # raises on a non-ASCII character
        self.assertRegex(proc.stdout, r"\d+ passed, \d+ failed, \d+ manual")


if __name__ == "__main__":
    unittest.main()
