# HarnessMM figures, splits and objections

Reference for executable-decision-graphs. Every figure here is the authors' own; no independent reproduction was found. Quote a figure with its benchmark, split and arm, never on its own.

Sources: arXiv:2610.32813 v3 (last revised 28 November 2026; v2 was 6 November 2026, with the same numbers), read on 9 December 2026; the README of https://github.com/microsoft/HarnessMinusMinus; the reviews on the xsci page https://xsci.com/preprint/doi/10.66977/xsci.2611.000r. Units: "Tokens/task (k)" is thousands of tokens per task.

## HumanEval, 98 test tasks (Table 1)

| Arm | Success | Tokens/task (k) | Calls/task | Bypasses | Source type |
|---|---|---|---|---|---|
| Codex harness | 90.82% | 66.72 | 5.35 | 0 | author self-eval |
| Codex + HarnessMM | 90.82% | 47.02 | 5.09 | 18 | author self-eval |
| DeepSeek harness | 71.43% | 96.28 | 9.73 | 0 | author self-eval |
| DeepSeek + HarnessMM | 85.71% | 11.62 | 4.23 | 147 | author self-eval |

The paper gives the savings as 29.54% (Codex) and 87.93% (DeepSeek); both are author self-eval.

## VisualWebArena, 546 test tasks per arm, Qwen3.5-9B

- Baseline harness (author self-eval): 14.84% success at 74.31 Tokens/task (k).
- HarnessMM-V: 15.93% at 55.27, with 506 certified (CCS) omissions. The paper (author self-eval): "HarnessMM-V raises success from 14.84% to 15.93% and reduces cost by 25.63%, from 74.31 to 55.27 Tokens/task (k), with 506 certified omissions."
- Do not mix these with the paper's separate comparison against other visual harnesses (DeepSeek Harness at 5.31% and 494.53 Tokens/task (k), author self-eval).

## MBPP ablation (§5.5; Appendix E, Tables 4 and 5)

| Arm | Success | Tokens/task (k) | Source type |
|---|---|---|---|
| Full HarnessMM | 93.77% | 13.17 | author self-eval |
| Without GDR (single-use EDG) | 93.00% | 18.03 | author self-eval |
| Without CCS (callbacks retained) | 93.39% | 16.37 | author self-eval |
| Without EDG execution | 95.33% | 16.19 | author self-eval |

- GDR reduces complete cost by 26.91% (author self-eval), with a task-paired interval of [4.01, 45.57]%. The intervals are Bonferroni-adjusted 98⅓% bootstrap intervals over three predeclared contrasts, 10,000 draws, seed 20261009 (Table 5 caption).
- CCS (author self-eval): "a measured 19.52% cost reduction for full HarnessMM", but its cost interval in Table 5 is [−2.07, 38.68]%, which includes zero.
- Success differences (author self-eval; full minus ablation, percentage points, Table 5): without GDR +0.78 [−3.50, +5.06]; without CCS +0.39 [−2.72, +3.50]; without EDG execution −1.56 [−5.45, +2.33]. All three include zero; the arm without EDG execution scored the highest success.
- Read this as: GDR's cost saving is established; CCS's is not; no accuracy gain is established.

## An earlier MBPP run, 257 tasks (Appendix E)

- Original harness 87.55% at 67.84 Tokens/task (k); full HarnessMM 90.27% at 16.15, a 76.19% cost reduction (author self-eval).
- The paired 95% interval for the correctness difference is [−1.95, 7.39] points (author self-eval): it does not establish an accuracy gain.
- The review notes that in one MBPP comparison the single-use GDR control had slightly higher correctness and lower aggregate cost than full HarnessMM.

## SearchQA (§5.4; Figure 2; Appendices G.2 and I.2)

- Headline (author self-eval): "On complete SearchQA validation, HarnessMM reaches 76.76% EM at 0.99 Tokens/task (k), saving 19.08% against Baseline harness (paired 95% interval [16.57,21.23]%), 38.57% against SkillOpt and 20.75% against AutoSaddler."
- The split: Figure 2's caption names the "SearchQA protected validation set, 3,395 questions (risk-220)". Appendix I.2 sets the bar (the authors' own, so the saving measured against it is author self-eval) at a saving of at least 20% against the cheapest named control and points to a later validation rejection (Table 22). The xsci review (Reviewer3, comment 21) says the risk-220 candidate failed the 20% release gate.
- The full evaluation, Appendix G.2, over all 16,980 public MRQA SearchQA development questions: deployed HarnessMM at 2.29 Tokens/task (k) against 1.22 for the Baseline harness (Table 11, author self-eval). The review gives the ranges as 2.29k to 2.32k against 1.22k to 1.29k: deployed HarnessMM is nearly twice as expensive.
- Never present the 19.08% (author self-eval, validation set only) as a deployment saving.

## MiniWoB++ (repository README, not the paper's ablation)

- The README's web-tasks table (author self-eval), 96 tasks, Qwen3.5-9B, all methods on the same objective: HarnessMM cut execution tokens by 29.56% and moved success from 60.42% to 64.58%.
- The paper reports other MiniWoB++ numbers in other settings (a persistence ablation, a comparison with visual harnesses, a compression study). Do not mix them with the README figure.

## The reviews' objections (xsci page)

- The gains mix the EDG, GDR and CCS mechanics with prompt and context restructuring and benchmark-specific finalization policies.
- The headline "preserving or improving" quality claims go beyond the statistical evidence: the MBPP correctness intervals include zero.
- Deployment savings exclude optimization, candidate evaluation, selection, validation and historical research costs; the paper itself says "A net RSI benefit requires adding those measured costs."
- One execution per task measures task-level variation, not run-to-run variability (the paper's own words, quoted by the review).
