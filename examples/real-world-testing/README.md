# Real-world testing examples

## wcag-deslop-check.mjs

Automates the two automatable halves of the real-world-testing skill:
the WCAG AA contrast thresholds (4.5:1 normal text, 3:1 large text, 3:1
non-text components) and the automatable half of the 20 de-slop checks.
It loads a page in Playwright, computes contrast ratios for visible
text, runs the de-slop DOM heuristics, prints pass, fail or manual per
check, and exits non-zero when any automated check fails.

The three taste checks stay manual by design: "say what the product
actually does", "make each card say something real" and "one bright
moment" need a human read, and the script says so instead of passing
them. The de-slop heuristics are labelled heuristic in their output.

Run it:

```sh
npm install playwright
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

## Fixtures

- `fixture-slop.html` — a deliberately sloppy page built from the
  skill's Squirrelify example: purple gradient, gradient text, glow,
  emoji navigation, three main buttons, Inter, tiny all-caps labels,
  off-grid spacing and grey-on-grey text. The script must fail on it.
- `fixture-clean.html` — the same product with the slop removed: one
  main button, dark text on white, a plain headline that says what the
  product does. The script must pass on it.
