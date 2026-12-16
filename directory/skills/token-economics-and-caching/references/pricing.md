# Cache pricing by vendor

Read 5 December 2026 on each vendor's pricing page. Prices change; check the vendor page before you rely on a figure. Multipliers are relative to the base input price.

## Anthropic

| Item | Multiplier |
|---|---|
| 5-minute cache write | 1.25x |
| 1-hour cache write | 2x |
| Cache read, most models | 0.1x |
| Cache read, Opus 5.5 and Sonnet 5.5 | 0.05x |
| Cache read, Fable 5.2, Mythos 5.2, Fable 5.1, Mythos 5.1 | 0.025x |

Break-even: a 5-minute write pays for itself after one read, a 1-hour write after two. Anthropic has no 12-hour tier.

Checked against the claude-api skill's prompt-caching reference (provider pricing): the 1.25x and 2x writes, the 0.1x read, the lower read multipliers above, and the break-even counts (two requests for 5-minute, three for 1-hour) all match.

## OpenAI

| Item | Multiplier |
|---|---|
| 30-minute cache write | 1.25x |
| 12-hour cache write | 2.5x |
| Cached read, GPT-6 Astra | 0.1x |
| Cached read, GPT-6.1 Sol, GPT-6.2 Sol, GPT-6.2 Astra | 0.05x |

Example: GPT-6.2 Astra input $8.00 per million tokens, 30-minute write $10.00, 12-hour write $20.00. The same arithmetic gives break-even after one read for the 30-minute write and two for the 12-hour write. Older models list no separate write price: check the page for your model instead of assuming one.
