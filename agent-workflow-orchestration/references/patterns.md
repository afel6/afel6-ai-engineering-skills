# The five patterns, and when not to use them

The pattern names and their "when to use" tests come from Anthropic's "Building effective agents" (Erik S. and Barry Zhang, 19 December 2024). The failure modes and the fields each pattern needs in a spec are this skill's rules, checked by `${CLAUDE_SKILL_DIR}/scripts/workflow-check.py` where a field can be checked.

## Workflow or agent

- Ask three questions. Can you write the steps down today? Can each step's output be checked on its own? Must cost, latency and the audit trail be predictable? Three yeses: a workflow. A "no" to the first because the path depends on what the model finds: an agent, or an orchestrator-workers workflow whose plan step is a model call.
- The article's own advice is to find the simplest solution and add complexity only when it pays: one well-prompted call with retrieval and examples first, a workflow next, an agent last.
- An agent inside a workflow is a `loop` step with `max_iterations` and `stop_when`. The workflow owns its timeout, its retries and what happens at the cap; agent-production owns what happens inside.
- Many products are a workflow with one agentic step: route a ticket (workflow), research it (agent with a cap), draft a reply (workflow), approve a refund (human), send (workflow).

## Prompt chaining

- Fits a task that splits cleanly into fixed steps, trading latency for accuracy on each step.
- Goes wrong when a bad output from step one flows on, and every later step polishes a wrong answer.
- Put a gate between steps: a programmatic check (schema, length, a required field, a banned claim) that stops the chain or routes it to a fix step. In the spec, each `llm` step has `output_schema` or `on_invalid` (WFO-10).

## Routing

- Fits inputs that fall into distinct categories that are better handled apart, such as refund, bug report and sales question, or easy questions to a small model and hard ones to a large one.
- Goes wrong when the classifier is unsure or returns a label that has no route, and the input lands on the most common path by default.
- Give the classifier a schema with an explicit "unsure" label and an `on_invalid` route, usually to a human or to the most capable path. Measure the routing accuracy on a labelled set before trusting it (evals-and-testing).

## Parallelisation: sectioning and voting

- Sectioning fits independent subtasks that can run at once (guardrail check beside the answer, one aspect per call). Voting fits a task where several attempts raise confidence (several reviewers of one diff, several classifiers of one item).
- Goes wrong when fan-out meets the provider's rate limit and every branch retries at the same moment, or when one failed branch silently drops out of the join.
- Cap concurrency with `max_concurrency` (WFO-09), add jitter to retries (WFO-06), and write the join rule before the run: all branches required, or a quorum, with the tie rule for voting.

## Orchestrator-workers

- Fits complex tasks where the subtasks cannot be predicted: a planner model splits the work, workers run it, a synthesiser joins the results.
- Goes wrong when the planner emits fifty subtasks, a worker loops for ever, or a failed worker leaves a gap the synthesiser papers over.
- Validate the plan against a schema with a maximum number of subtasks, run workers as a capped `fan_out`, send a worker that spends its retries to the `dead_letter` (WFO-12), and make the synthesiser state which subtasks are missing.

## Evaluator-optimizer

- Fits work with clear evaluation criteria where feedback measurably improves the next draft: translation, a reply that must cite sources, code that must pass tests.
- Goes wrong when the evaluator is never satisfied (cost grows with every round), or the optimizer games the evaluator.
- Give the loop step `max_iterations` and a `stop_when` criterion (WFO-11), keep the best draft so far, and at the cap return it with a flag or route it to a human. Calibrate a model evaluator before trusting it (judge-calibration).

## Choosing between them

- Start with the cheapest pattern that meets the quality bar on a fixed test set, and add a pattern only when the measured failure is one it fixes.
- Every pattern adds model calls; count cost and latency per completed task, not per call (token-economics-and-caching).
