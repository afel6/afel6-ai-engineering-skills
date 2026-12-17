# The article's figures, with their baselines

Reference for unhobbling-agent-harnesses. Source: "Unhobbling agent harnesses", Lance Martin, claude.dev blog (Playbooks), 8 December 2026, https://claude.dev/blog/unhobbling-agent-harnesses/, read in full on 9 December 2026. Every figure is from Anthropic's toy support-desk benchmark unless the line says otherwise; each anti-pattern was run against its own baseline, so the percentages do not add.

| Anti-pattern (article section) | What was measured | Without | With | Change | Sample |
|---|---|---|---|---|---|
| Verification rituals | Repeat lookups the ritual asked for, Opus 5.5 | 1.59¢ per ticket | 1.95¢ | ~+23% cost, no performance gain (provider self-eval) | 44 tickets (Figure 2) |
| Redundant review steps | A reviewer that checks every tool call | 1.81¢ | 3.42¢ | ~+89% cost, no accuracy gain (provider self-eval) | 44 tickets (Figure 3) |
| Mis-calibrated sub-agents | Fact-finding required to go to a specialist, not just made available | 1.63¢ | 2.52¢ | ~+55% cost (provider self-eval) | 44 tickets (Figure 6) |
| Boosters | "be extra careful on every ticket", which added a refund-history check on refund tickets | 1.59¢ | 1.77¢ | about +11% cost (provider self-eval) | 44 tickets (Figure 9) |
| Undersized token budgets | A countdown from 6,000 tokens against the same countdown from 40,000, per 12-ticket shift | 90 of 90 late-shift tickets resolved (100%) at 40,000 | 37 of 90 (41%) at 6,000 | 59 points fewer resolved (provider self-eval) | last five tickets of each of 18 shifts (Figure 8) |

- Audits (Figure 10, provider self-eval): eight anti-patterns planted one at a time, five prompt and three harness patterns, each injected and measured separately, then the matching audit run on each. Average cost per ticket 2.23¢ before, 1.72¢ after (about −23%); accuracy 99.1% before, 99.9% after (+0.8 points). The article: "We planted these patterns ourselves, so treat this as illustrative."
- Claude Code (not the support-desk benchmark; provider self-eval): "For models like Claude Opus 5 and Claude Fable 5, Claude Code removed over 80% of its system prompt, including many fixed rules, with no measurable loss on coding evaluations."
- Reasoning scaffolds carry no cost figure. The article: "With Opus 5.5, instructions that ask Claude to write out its reasoning may even cause a request to be declined."
- Fixed process guidance, narrow tools and no sense of time carry no support-desk figure.

## What the article does not say

- "Prompts accumulate debt just like code" is not in this article; it comes from another piece by the same author. Do not attribute it here.
- The article does not name a REVIEW.md file, a three-attempt escalation rule, or prompt caching. Where this skill keeps a retry limit or a stable prompt prefix, it cites the article's "limit retries" bullet and the token-economics-and-caching skill, not this article.
- The article gives no Claude Code version for the audit commands; it says to run `claude update` first. No version number is claimed here.
