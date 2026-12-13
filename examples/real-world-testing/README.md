# Real-world testing examples

## wcag-deslop-check.mjs

Automates the two automatable halves of the real-world-testing skill:
the WCAG AA contrast thresholds for text (4.5:1 normal text, 3:1 large
text) and the automatable half of the 20 de-slop checks. The 3:1
threshold for non-text components is not automated: it is printed as a
manual line on every run. The script loads a page in Playwright,
computes contrast ratios for visible text, runs the de-slop DOM
heuristics, prints pass, fail or manual per check, and exits non-zero
when any automated check fails.

The three taste checks stay manual by design: "say what the product
actually does", "make each card say something real" and "one bright
moment" need a human read, and the script says so instead of passing
them. The de-slop heuristics are labelled heuristic in their output.

Run it. Playwright must be importable from the folder that holds the
script, so install it there (a plain `npm install playwright` in your
project is not found when the skill is installed outside it):

```sh
npm install --prefix . playwright
npx playwright install chromium
node wcag-deslop-check.mjs https://example.com
node wcag-deslop-check.mjs file:///path/to/page.html --json
```

Run the pure-logic unit tests (no browser needed):

```sh
node --test wcag-deslop-check.test.mjs
```

Run it against the fixtures in this directory. The slop fixture must
fail, with a list of failures; the clean fixture must pass:

```sh
node wcag-deslop-check.mjs file://$PWD/fixture-slop.html
node wcag-deslop-check.mjs file://$PWD/fixture-clean.html
```

## How contrast is worked out

- The text colour is faded by its own alpha and by the opacity of the
  element and its ancestors.
- The background is everything painted behind the text, nearest first:
  see-through colours are blended down to the first solid colour, or to
  the white page when nothing solid is found.
- A gradient is judged at its worst colour stop. When the text is
  lighter than one stop and darker than another, the ratio is 1:1.
- Colours are read as hex, `rgb()`, `oklch()`, `oklab()` and
  `color(srgb ...)`.
- Text on a picture (`url(...)`), and text or backgrounds in another
  notation (`lab()`, `lch()`, `color(display-p3 ...)`), cannot be
  judged. Each such element is printed as manual with the reason, and
  the run exits 1: text that was not checked is never counted as a pass.

## Exit codes

- 0: every automated check passed.
- 1: a check failed, some text could not be checked, or the page has
  more than 5,000 visible elements or text elements (only the first
  5,000 of each are read, and the run says so).
- 2: nothing was checked: the page did not load, the server answered
  with an HTTP error status (400 or above), the page showed no visible
  text, Playwright is missing, or the command line was wrong.

`node wcag-deslop-check.mjs --help` prints the usage line and these exit
codes, exits 0 and needs no Playwright.

## What was and was not tested

The pure logic has unit tests. The in-page collector and the command
line were also run against a small stand-in browser (a fake DOM) in the
repo's test suite. The script was not run in Chromium for these tests,
so run it on the two fixtures before you rely on it.

## Fixtures

- `fixture-slop.html` — a deliberately sloppy page built from the
  skill's Squirrelify example: purple gradient, gradient text, glow,
  emoji navigation, three main buttons, Inter, tiny all-caps labels,
  off-grid spacing and grey-on-grey text. The script must fail on it.
- `fixture-clean.html` — the same product with the slop removed: one
  main button, dark text on white, a plain headline that says what the
  product does. The script must pass on it.
