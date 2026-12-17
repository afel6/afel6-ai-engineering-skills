# Worked Audit: Fieldnotes

This harness is fictional, invented for this example. The scores illustrate the method. They do not review a real system.

Fieldnotes is a two-tool research agent: a 40-line loop in loop.py, one model in model.py, two tools in tools.py, a CLAUDE.md with three skills, one subagent and one deny hook.

Each entry gives the anchor met, the evidence and the observed behaviour.

## Loop: minimal

- Anchor: it runs a turn cycle, stops on a done signal and stops on a 10-turn cap. It has no cost cap and no stall rule.
- Evidence: loop.py. The cap is a constant. The done signal is a string the model returns.
- Observed: a run stopped at 10 turns with the task half done and reported "turn cap reached".
- Not adequate: that needs a cost cap and a stall rule. Add both to raise it.

## Language model integration: minimal

- Anchor: one model, one provider, no retry, no fallback.
- Evidence: model.py makes a single call and has no retry code.
- Observed: a rate-limit error ended a run mid-task and nothing resumed it.

## Tools: adequate

- Anchor: both tools list what they can read or change, and both declare failure modes that are tested. search is read-only web search. write_note writes a Markdown file under notes/.
- Evidence: the docstrings in tools.py and a test file covering a search timeout and a write to a missing directory.
- Observed: a search timed out once, was recorded in the run log, and the harness moved on.
- Not maximal: neither tool has a dry run.

## Context management: minimal

- Anchor: context is built from CLAUDE.md, the three skills and the full transcript. It is cut at 100,000 tokens by dropping the oldest turns, with nothing logged about what was dropped.
- Evidence: context.py.
- Observed: in a long run the original task instruction was dropped and the agent began summarising the wrong topic.

## Orchestration: minimal

- Anchor: one subagent with a named job and no plan. The subagent is summariser, defined in agents/summariser.md and called once at the end of a run.
- Evidence: that file and the single call site in loop.py.
- Observed: summariser ran once and condensed the notes. No step ever split work.

## Safety: adequate

- Anchor: the stop is enforced outside the model and the record is append-only.
- Evidence: hooks/deny.sh blocks write_note outside notes/ and blocks rm. runs/log.jsonl is append-only.
- Observed: a test run tried write_note to /tmp/notes-evil and the hook denied it before the tool ran, with the denial in the log.
- Not maximal: there is no per-agent identity and no approval step.

## Extensions: adequate

- Anchor: skills live as SKILL.md files under skills/ and load on demand. Removing one did not break the loop.
- Evidence: the skills/ directory and a load test.
- Observed: adding a fourth skill took one file and no change to the core. There are no commands and no MCP, which is fine for a harness this size.

## Verdict

Usable for one person doing research, not for shared or unattended use. Tools, safety and extensions are adequate. The loop, model integration, context management and orchestration are minimal.

The one fix the audit produced: pin the task instruction and CLAUDE.md at the head of context on every turn so they are never dropped. The observed failure was the dropped task instruction, and it cost a run. A repeat of the same long task after the fix kept the instruction and finished on topic.

## How a justified "inapplicable" changes the grade

Fieldnotes uses one provider on purpose. Its provider-fallback capability is marked inapplicable, with the written justification: "single provider chosen deliberately: the harness runs against one model on purpose, and a fallback would add a second provider's failure modes for no user".

Model integration is then graded on its remaining capabilities only: a single call, a retry and resuming after a rate limit. The inapplicable capability is excluded from that subsystem's denominator, not scored as a failure. The subsystem still scores minimal, because the retry is missing. The missing fallback does not count against it. If the retry were added, the subsystem would score adequate despite having no fallback.

The exemption stays in the audit record with its justification, so a later reviewer can see the capability was considered and deliberately excluded, not overlooked.
