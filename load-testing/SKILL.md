---
name: load-testing
description: "Use when planning, running or reading a load, stress, spike, soak or breakpoint test with k6, Locust or JMeter: SLO thresholds set before the run, open vs closed models, percentiles not means, finding the knee. Not for quick before/after timings (ecc:benchmark) or capacity design (system-design-fundamentals)."
---

# Load Testing

This skill teaches how to generate realistic load, read the results honestly, find the actual breaking point, and say what a passing test does and does not prove. It is the hands-on companion to system-design-fundamentals, which says measure the bottleneck first and covers autoscaling, queues and SLOs at concept level. This skill is how you measure.

A load test is a controlled experiment, not a demo. You apply a known amount of traffic to a system you instrument, you record what happens, and you compare the result against thresholds you wrote down before the run. If any of those three parts is missing, the test proves nothing, however impressive the numbers look.

This skill does not repeat the other skills. For the bottleneck, autoscaling, queues, circuit breaking and SLOs and error budgets at concept level, follow system-design-fundamentals. For measurement discipline, same-test comparisons and significance, follow evals-and-testing. For the pre-release run on real devices and real interruptions, follow real-world-testing. If the system under test calls an LLM, follow token-economics-and-caching for the token cost per request during the test. This skill is the load test itself: the load, the reading, the breaking point, and the limits of the verdict.

## Pre-register thresholds before you run anything

- The decision this answers is what counts as passing, and it must be answered before the test runs, not after you have seen the numbers.
- Write down three things in the repo before the run: the target p99 latency in milliseconds, the maximum error rate as a fraction, and the definition of the breaking point, for example the load at which p99 first exceeds the target for two consecutive minutes, or the load at which the error rate first exceeds the maximum. Commit that file next to the test script. The checker reads thresholds only from inside the result file, so copy the committed values into the result file's `thresholds` object; references/loadtest-check.md gives the result-file format.
- Use thresholds that come from the SLO, not from the last run. The SLO is the promise to users; the threshold is that promise written as a gate. If there is no SLO yet, write one first, even a rough one, and say it is rough. A threshold copied from a previous run is a description of the past, not a standard for the future.
- Never pick a passing threshold after seeing the results. That is the load-testing version of testing by feel, and evals-and-testing says the same about any evaluation: a gate chosen after the run always passes.
- Numbers, from the Grafana k6 tutorial on testing for performance: the tutorial's example SLOs are 99 percent of requests successful and 99 percent of requests under 1,000 milliseconds, written as thresholds `http_req_failed: ['rate<0.01']` and `http_req_duration: ['p(99)<1000']`. (Full detail in `references/worked-checks.md`.)
- Worked check: open the test script and the thresholds file, and confirm the thresholds exist in the file with a commit date before the run date. Then run the checker `python "${CLAUDE_SKILL_DIR}/scripts/loadtest-check.py" results.json` against the result file. It fails the run when the declared thresholds are missing from the result file, which is a presence check only: it cannot tell when the thresholds were written, so the commit-date check above stays manual. It prints the request count beside every verdict, so a verdict resting on zero requests is visible.

## Generate realistic load

- The decision this answers is what traffic to send, and the honest answer is traffic shaped like your real users, not traffic shaped like your test tool's defaults.
- Recorded traffic and synthetic scenarios are the two sources, and each has a failure mode. (Full detail in `references/worked-checks.md`.)
- Use recorded traffic when you need the real endpoint mix and the real parameter distribution, and replay it against staging with writes disabled or pointed at a scratch store. (Full detail in `references/worked-checks.md`.)
- A load test that only hits one endpoint proves nothing about the system. (Full detail in `references/worked-checks.md`.)
- Think time is the pause a real user takes between actions, reading a page, choosing an item, typing a password. (Full detail in `references/worked-checks.md`.)
- Ramp shape is the load over time, and it must be a shape you chose, not the tool's default. (Full detail in `references/worked-checks.md`.)
- Open model versus closed model is the choice that most often makes a test lie. (Full detail in `references/worked-checks.md`.)
- The closed-model trap has a name: coordinated omission. (Full detail in `references/worked-checks.md`.)
- Size the load with Little's Law before you run: concurrent users is approximately throughput multiplied by response time plus think time, so the virtual users needed is approximately the arrival rate multiplied by the iteration duration. (Full detail in `references/worked-checks.md`.)
- In JMeter, the Thread Group controls the number of threads, the ramp-up period, and the loop count, per the Apache JMeter manual. (Full detail in `references/worked-checks.md`.)

## Read the results: percentiles, never means

- The decision this answers is whether the system was fast enough for users, and a mean latency cannot answer it, because a mean hides the tail and users live in the tail.
- Report p50, p99 and p99.9, and never report a mean alone. (Full detail in `references/worked-checks.md`.)
- The arithmetic below is illustrative, worked out by hand so you can check it, not measured from any run. (Full detail in `references/worked-checks.md`.)
- Read the latency distribution, not just the percentiles. (Full detail in `references/worked-checks.md`.)
- Read error rate beside latency, never instead of it. (Full detail in `references/worked-checks.md`.)
- Read throughput as achieved requests per second, and compare it with the offered load. (Full detail in `references/worked-checks.md`.)
- Saturation signals are the early warnings that latency and errors have not shown yet. (Full detail in `references/worked-checks.md`.)

## Find the actual breaking point

- The decision this answers is how much load the system can take before it stops meeting its SLO, and which resource gives out first.
- Ramp the load in steps and hold at each step long enough for the system to settle, at least a few minutes per step, so you measure steady state at that load, not the transient of the ramp itself. (Full detail in `references/worked-checks.md`.)
- Identify the scarcest resource: the one whose utilisation hits its limit first as load rises. (Full detail in `references/worked-checks.md`.)
- The knee and the cliff are different, and confusing them is the most expensive mistake in this skill. (Full detail in `references/worked-checks.md`.)
- A system that sheds load gracefully has a knee and no cliff: it rejects excess work fast with 429 or 503 responses, keeps serving the requests it accepts, and recovers when load drops. (Full detail in `references/worked-checks.md`.)

## Test types and when each fits

Types: smoke, average-load, stress, spike, soak (endurance) and breakpoint; each answers one question, and you run them in that order. Read references/test-types.md when choosing which type to run, or what a type does and does not prove.

## What to measure

- The decision this answers is which numbers to watch during the run, and the answer is the four golden signals plus the resources and queues behind them.
- The four golden signals, from the Google SRE Book chapter 6, are latency, traffic, errors and saturation. (Full detail in `references/worked-checks.md`.)
- Resource utilisation, per resource, against its limit: CPU percent, memory percent and growth over time, database connections in use against pool size, disk percent and growth, network throughput against capacity. (Full detail in `references/worked-checks.md`.)
- Queue depth and queue age, for every queue in the path: the message queue, the database connection pool wait queue, the thread pool queue. (Full detail in `references/worked-checks.md`.)
- Error budget burn, not just error rate. (Full detail in `references/worked-checks.md`.)

## Test data and environment

- The decision this answers is what data the test runs against and where it runs, and the wrong answer corrupts production data or measures the wrong system.
- The environment must be production-like in the ways that matter: same instance sizes, same database size and shape, same connection pool settings, same downstream services or realistic fakes of them. (Full detail in `references/worked-checks.md`.)
- Data volumes must be production-like too. Seed the test database to production scale: the same order of magnitude of rows, the same distribution of hot and cold data, the same large tenants alongside the small ones. A test that only touches the newest 100 rows measures a hot cache, not the system.
- Seeded data is data you generate and control: deterministic, repeatable, safe to write to, and easy to reset between runs. (Full detail in `references/worked-checks.md`.)
- Never load-test production without a plan, and never load-test a shared dependency without telling its owners. (Full detail in `references/worked-checks.md`.)

## What a passing load test does NOT prove

- A passing load test proves the system met its pre-registered thresholds, under the load you generated, against the data you seeded, in the environment you ran it in, for the duration you ran it. That is a real result, and it is also a narrow one. Say the limits in the same sentence as the verdict.
- It does not prove the system survives real traffic patterns. Real traffic has a different endpoint mix, different parameter distributions, different user behaviour after an error, and retries that multiply load. Your test is a model of traffic, and every model is wrong in some way you have not found yet.
- It does not prove the system survives a deploy. (Full detail in `references/worked-checks.md`.)
- It does not prove the system survives a dependency outage. A load test with all dependencies healthy says nothing about what happens when the payment provider slows down, the database fails over, or the cache goes down. That is a resilience test, not a load test, and it needs fault injection, not more virtual users.
- It does not prove the system is safe, correct, or cheap. A load test measures performance under load. It does not check that the answers are right, that tenant data stays isolated, or that the bill is acceptable. Those need their own checks, and a passing load test must never be quoted as proof of them.
- A real example of what an untested peak costs: Amazon Prime Day 2018 opened and the site failed within minutes, per CNBC's report on internal Amazon documents. (Full detail in `references/worked-checks.md`.)

## Tools: pick one, keep the test in git

Tools: k6 (JavaScript, thresholds as code), Locust (Python user classes) and JMeter (GUI, plugins, many protocols). Keep the script, thresholds, seed script and result file in git. Read references/tools.md when picking a tool or writing its run command.

## The executable standard: loadtest-check.py

- Scripts need Python 3.10+ (`python` on Windows; use `python3` if `python` is missing).
- The checker validates a load-test result file, in the flat JSON format or the k6 summary format, against the thresholds declared in that same file. A k6 summary needs extra trend stats and an added `thresholds` object; references/loadtest-check.md gives both formats. Run it with `python "${CLAUDE_SKILL_DIR}/scripts/loadtest-check.py" results.json`, add `--json` for machine-readable output, and add `--strict` to make warnings fail the run too. `--self-test` checks the script against the skill's own worked figures and needs no result file.
- Exit code 0 means no failing check. 1 means a check failed, which includes a result file that cannot be read. 2 means no result file was given or the path does not exist. Exit code 3 means the script itself crashed. Treat the result as not checked and report the error text.
- It fails the run on zero recorded requests, a missing p99, missing declared thresholds, or an error rate or p99 above the declared maximum. It also fails on figures that cannot be true, such as more errors than requests or a p99 below the p50, and it warns on a missing p99.9 or duration. Read references/loadtest-check.md when you need each rule and what the checker does not judge.
- A passing run means only that the implemented checks passed. The skill's limits section still applies in full.

## Worked checks and failure modes

- Read `references/worked-checks.md` for the detailed worked checks and on-call failure modes moved out of this file to keep context load under 5,000 tokens.
