# Forbidden and restricted figures

This is a curated list of figures and claims that require special care. The verdicts reflect the
repository owner's review as of 11 December 2026; verify current sources before relying on them.

## Never use (SBC-02)

| id | figure | verdict |
| --- | --- | --- |
| F01 | CLI versus MCP token cost: ~114K against ~27K, about 4× cheaper | contradicted; the gap had closed to about 5% by November 2026 |
| F02 | Tool Search recomputed as 88.7% | not the vendor's figure; quote 85% as a provider self-eval |
| F03 | Elastic 63.6% | unverified; dropped |
| F04 | Adobe: compressing prompts harms quality | unverified; dropped |
| F05 | Aider ~700-token floor | unverified; dropped |
| F06 | 70× spread between harnesses | unverified; dropped |
| F07 | OpenClaw ~26,000 tokens | unverified; dropped |
| F08 | Caveman v5 proxy 42.9% and 57.2% | unverified; dropped |
| F09 | Zylos 15–30% (any Zylos figure or claim) | unverified; dropped |
| F10 | Compaction trigger at 70–80% | unverified; dropped |
| F11 | ARC + Select 93.6% | partially verified; mechanism only, never the figure |
| F12 | Selective reads ~370× | partially verified; quote the measured pair, never the multiple |
| F13 | Caveman ~1,160-token overhead | partially verified; do not quote |
| F14 | Progressive spec discovery 10,000–20,000 down to 455–910 | partially verified; direction only, never the figures |
| F15 | Nadir block-masking dollar savings | simulation; the rule only, never the dollars |

Also never named in a skill (SBC-11): the repo `PrimeIntellect-ai/prime-agent`, which the owner ruled out.

## Quote only with these words on the same line (SBC-03)

| id | figure | the line must also hold |
| --- | --- | --- |
| R01 | Manus input to output about 100:1 | name Manus and "vendor claim"; it is Manus's own figure, not independent |
| R02 | Code execution with MCP 98.7% | a vendor label and the one-example caveat |
| R03 | LLMLingua 20× | "up to"; never on code or user prompts |
| R04 | Caveman 8.5% | "JetBrains reports 8.5%" |
| R05 | Caveman 65% | the claimed figure next to the measured 8.5% |
| R06 | Anthropic context editing 84% | "provider self-eval" |
| R07 | Tool Search 85% | "provider self-eval" |
| R08 | Programmatic tool calling 37% | "provider self-eval" |
| R09 | Cache discounts 50–97% | "provider pricing"; never a skill saving |
| R10 | Morph Compact 50–70% | "vendor claim" |
| R11 | OpenHands condenser up to 2× | "up to" and "vendor claim" |
| R12 | Factory.ai 3.70 against 3.44 and 3.35 | "vendor self-eval" |
| R13 | Observation masking about 53% | JetBrains and "independent"; a harness feature, never a skill saving |
| R14 | Aider diffs 20% to 61% | "vendor self-eval" (Aider's own benchmark) |
| R15 | Chain-of-Draft 68–92.4% fewer output tokens, 80% on GSM8K | "few-shot" and "independent"; math and logic only |
| R16 | Multi-CoD +24.5 pp | "independent"; a reliability fix, not a saving |
| R17 | TALE-EP 67% | "math" and "independent" |
| R18 | Selective reads 43,445 against 340 | the measured pair with "independent" |
| R19 | Ponytail and RTK cost figures | JetBrains as the source |

R02 is one worked example (150,000 to 2,000 tokens in one workflow). Quote it as that, never as a saving to expect:
SBC-03 also fails a sentence that holds the figure, or that token pair, with words such as "expect",
"you will save", "guarantees", "typical" or "plan for", unless the sentence denies them ("do not expect").
Only the sentence that holds the figure is read.

## Source types (SBC-04)

A token, cost or benchmark figure names one of these on its own line: independent, provider
self-eval, vendor claim, simulation. Accepted variants: vendor self-eval, author self-eval, provider
pricing, own measurement. "Not independent" is not a source type.

A line is not read as a quoted result when it is marked illustrative, hypothetical, worked example or
own setting, or when it says never, do not or must not claim, quote, promise, say or write the
figure. A line that sets a threshold, budget, limit or default, a display setting (zoom, opacity,
width, height, contrast), "at most", "at least", "no more than", or a condition ("if" or "when"
before the figure) is passed over too, unless a saving stands beside one of its figures.
