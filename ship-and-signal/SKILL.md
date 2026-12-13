---
name: ship-and-signal
description: "Use when someone builds a portfolio project to get hired in AI engineering: pick one industry and problem, scope one end-to-end project, back every README number with a recompute script, then a demo and interview story. A career skill. Not for production deploys (safe-deployment) or product launches (launch-security-checklist)."
disable-model-invocation: true
---

# Ship and Signal

This skill guides building one portfolio project that shows hiring managers AI-engineering skill. It is a career skill, not an ops or launch guide. It makes the project real before it makes it visible, so the proof exists before the post about it does. It covers choosing one industry, researching real demand, mapping the system before building, the signal loop that turns the work into interviews, and the interview story.

Read references/worked-example.md when you want a concrete example of the method in a finished project. Those projects are examples, not a target every project must match: copy the method, not the shape.

## Target one industry

- Pick one industry before building anything, and write down why this industry and not another.
- Name the stage of company to serve, such as early startups, mid size firms or large enterprises, and the relationship the system has to AI in that industry.
- Refuse to build for everywhere at once, because a project built for everyone proves nothing to anyone.
- Pick one industry such as logistics instead of applying everywhere.
- Keep the industry choice visible in the README, so a reader knows who the system is for in the first paragraph.

## Research real demand before writing code

- Read real job descriptions for the roles you want, and list the tools, the responsibilities and the product problems they name.
- List the tools that appear most often, and build with those tools when they fit the problem.
- List the product problems that appear most often, and pick one that is real, specific and small enough to solve well.
- Judge a candidate problem by its specificity, by how well you understand the domain, and by whether a working system would change an outcome for a real user.
- Market research means reading job descriptions for tools such as Python, SQL and APIs, plus responsibilities and product problems. Problem selection means picking a real pain point, such as delays discovered too late.
- Job postings show what employers hire for. They are weak evidence that the proposed user has the stated problem, so do not let them be the only evidence. Before you commit to the build, do one workflow observation or one target-user interview: watch a real user do the task today, without your system, and note where they slow down, what they work around, and what they complain about — or ask them directly, and record their words.
- Record what the observation or interview taught you and what it changed: the problem in one sentence, the feature it added or removed, and the outcome it must change. If it taught you nothing, say so — and do not build on job postings alone.
- Record the job descriptions, the observation or interview notes, and the problem you chose in the repo, so the choice is evidence and not a guess.
- Do not start building until the problem is written in one sentence that names the user, the pain and the outcome.

## Map the system before building

- Draw the system architecture before writing code, naming the data, the API, the model and tools, and the review and alert path.
- Name every data source, where it lives, who may see it and how it is updated.
- Name every tool the system may call, and what each tool must never do.
- Name the review step for risky outputs, and the alert that fires when accuracy, cost or latency crosses a threshold.
- Be ready to explain the model choice and the tradeoffs, in words a non expert can follow.
- Map the architecture before building, naming the data, the API retrieval, the model plus tools, and the review plus alert.
- Split the build into frontend, backend and AI plus evals, and give each part an owner and a definition of done.
- Find teammates from work, university or community when the build is too big for one person, and divide the work by those three parts.

## Build one project you can walk through

- Build one project end to end, instead of five half finished demos.
- Start with an API endpoint that takes a real input and returns a structured answer, such as a Python endpoint that classifies a support ticket and returns a category, a priority and a suggested reply.
- Add company documents next, so the system finds the right passage and cites it in the reply, which is the RAG step.
- Add one tool next, such as an order lookup, and require human approval before the tool takes a risky action such as a refund.
- Test on realistic tickets, and track the retrieval rate, the answer correctness rate and the handoff rate on a golden test set.
- Deploy the system, make sure each user can only access their own data, and track latency and cost per ticket in production.
- Make the retrieval, tool-call and tenant checks conditional, so a sound single-user project can also pass: a project with one user and no tenants marks the tenant-isolation checks not applicable, with the reason written down — no second user, no tenants — instead of failing them. The same applies to the RAG step and the tool step when the project has no documents to retrieve and no tool to call: mark them not applicable with a reason, and pass on the checks the project does have. A check that does not apply is not a failure, and a project must not add a fake second user or a fake tool just to satisfy the checklist.
- For the RAG step follow the rag-quality skill, for the agent step follow the agent-production skill, and for the testing step follow the evals-and-testing skill.
- The six steps above are designed so one project carries the whole story.

## Write a README that proves the work

- Open the README with the problem, in one paragraph that names the user and the pain.
- Follow with the approach, in plain words, including the architecture diagram and the model and tool choices.
- Add a demo, with a live video and steps to run the system locally, and confirm every step works from a fresh clone.
- Add the measured results, with the metric, the set size, the split and the date beside every number.
- Add the limits beside the results, including what is still empty, unmeasured or synthetic only.
- A strong README carries the problem, the approach, the demo, the architecture diagram, how to run it and a live video.
- Keep the README honest, and remove any claim that has no committed result behind it.
- Copy the verify template `${CLAUDE_SKILL_DIR}/examples/ship-and-signal/verify-template.py` into your repo, write one claim per committed number with the command that recomputes it from its source, and run it before every release: `python "${CLAUDE_SKILL_DIR}/examples/ship-and-signal/verify-template.py" claims.json` (optional `--timeout SECONDS` and `--json`). The run passes only when every claim passes, and a claims file with zero claims fails. A claim that restates a number instead of recomputing it proves nothing. Scripts need Python 3.10+ (`python` on Windows; use `python3` if `python` is missing).
- Next to the template sit `${CLAUDE_SKILL_DIR}/examples/ship-and-signal/README.md` (the claims file format) and a working example, `${CLAUDE_SKILL_DIR}/examples/ship-and-signal/example-claims.json` with its data file `${CLAUDE_SKILL_DIR}/examples/ship-and-signal/example-data.json`. Try it: `python "${CLAUDE_SKILL_DIR}/examples/ship-and-signal/verify-template.py" "${CLAUDE_SKILL_DIR}/examples/ship-and-signal/example-claims.json"` prints three PASS lines and exits 0.
- Verify exit codes: 0 every claim passed, 1 a claim failed, 2 the claims file is unusable (missing, not UTF-8, malformed, zero claims, duplicate ids, an unknown key, an empty or wrongly typed field) or `--timeout` is not a number above 0. Start Python commands with the word `{python}`, which stands for the Python running the template. No shell is run: a command string with `|`, `&&`, `;` or `>` outside quotes fails without being run, and so does a command that only prints (`echo`, `printf`, `true`).

## Deploy and monitor, briefly

- For the portfolio, show what hiring managers can check: a real endpoint that runs from a fresh clone, tenant isolation tests where the project serves more than one tenant, and a monitored accuracy, latency and cost figure with the model version beside it. Never use real personal data in a system built for synthetic data.
- For production deploys follow safe-deployment, and for launch-time security follow launch-security-checklist.

## Signal the work, with proof

- Publish the repo only when the README proves the work, and share the demo where your intended audience actually is — a blog post, a LinkedIn post, a community post, or a demo video — on the timing that fits that audience. The requirement is to signal where the audience is, not to hit two named channels in the same week; a channel your audience never reads is not signalling, it is noise.
- Write the blog post about one real decision and its tradeoff, not about the project in general — when the intended audience reads blogs. The blog post is an example of signalling where the audience is, not a mandatory step: use it only when the audience is there.
- Post on LinkedIn with the demo video and one measured result, and link the repo — when the intended audience is on LinkedIn. The LinkedIn post is the same kind of example, used only when the audience is there.
- Share the work where the target industry reads, such as relevant forums and communities, and answer the questions that follow.
- Launching means publishing on GitHub with a strong README, then making the work visible where the intended audience actually is (see above), and continuing to build, share and improve during the job search.
- Bring proof to every interview, because claims without proof are easy to doubt. Do not overstate results: state what the repo can show and the limits beside it.
- Track applications, replies and follow ups, and review progress at 30, 60 and 90 days, changing what is not working instead of repeating it.

## Turn the project into an interview story

- Record a two minute demo that shows the system working on a real input, with the answer and its citations visible — where the result has citations to show. A result with no retrieved sources, such as a single-user tool's computed answer, has no citations to show: mark the citation requirement not applicable with the reason written down, instead of adding fake citations to satisfy the demo. The same scope judgement that marks retrieval, tool and tenant checks not applicable for a single-user project applies to the demo's citations.
- Prepare one real failure to tell, naming the stage that caused it, what changed and how much the test results improved.
- Put the measured improvement on the resume with the metric, the set size and the date beside it, and never as a bare percentage.
- Rehearse the story out loud before the interview, using the same numbers that are committed in the repo.
- Be ready to walk through the architecture diagram, the model choice, the tradeoffs and the limits, without notes.
- The interview story is a two minute demo, one real failure, what changed and the measured improvement on the resume.
- Keep the story to the project you built, and do not claim work the repo cannot show.

## Check before you launch

- Confirm the industry, the problem and the user are written in one sentence in the README.
- Confirm the workflow observation or target-user interview happened before the build, and that what it taught you and what it changed is recorded in the repo.
- Confirm the architecture is drawn and every data source, tool and review step is named.
- Confirm the system runs from a fresh clone with the steps in the README, and the demo video shows the real system.
- Confirm the measured results are committed with the set size, the split and the date, and the limits are stated beside them.
- Confirm the verify run passes on every committed claim before the release goes out, and that no README number lacks a claim that recomputes it.
- Confirm tenant isolation tests pass where the project serves more than one tenant, and mark them not applicable with a written reason where it serves one user; monitoring is live and the alerts are set.
- Confirm the demo and the signal for the intended audience — the post or video where that audience actually reads, on the timing that fits them — are ready to go out with the repo.
- Confirm the two minute demo and the failure story are recorded and rehearsed.

- This skill ships no checker that grades your project. The template at `${CLAUDE_SKILL_DIR}/examples/ship-and-signal/verify-template.py` is a starting point you adapt to your own claims: it proves only the claims you wrote, and a claim it never checks is a claim it never proves.
