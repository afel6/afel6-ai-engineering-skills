# load-testing — Worked Checks and Failure Modes

## Pre-register thresholds before you run anything

- Failure modes, and what they look like afterwards: a threshold set after the run shows up as a test that passes every time and never catches a regression, which is the same as no test. A threshold with no breaking-point definition shows up as an argument after the run about whether the system broke or not, with no way to settle it.

## Generate realistic load

- Failure modes, and what the results look like: a test with no think time shows a request rate far above anything production ever sees, and the breaking point it finds is a fiction. A test with one account and one item shows a hot cache and a hot row that real traffic never produces, so the system looks fast until launch day. A test that replays writes against a shared store corrupts real data or double-charges, which is an incident, not a test result.

## Generate realistic load

- Worked check: run a one-minute smoke test and read three numbers from the tool output: the achieved requests per second, the `dropped_iterations` count in k6 or the achieved rate over time in Locust, and the share of requests per endpoint. The achieved rate must match the rate you asked for, dropped iterations must be zero, and the endpoint shares must match the shares in your production access logs within a few percentage points. If the rate is lower than asked, the load generator, not the system, is the bottleneck: add runner capacity or raise `maxVUs`.

## Read the results: percentiles, never means

- Failure modes, and what on-call sees: a mean-only report ships a release whose p99 is ten times the SLO, and the first real users find it. A p99 read over the whole run hides a 30-second outage inside a 60-minute test, because the outage is a small share of the total; read percentiles per minute, not only per run. An error rate read as a total hides that all errors happened in the first minute, which points at warm-up, not capacity.

## Read the results: percentiles, never means

- Worked check: take the result file and compute the error rate by hand from the request count and the error count, then compare it with the tool's reported rate. Then split the run into one-minute buckets and find the worst minute's p99 and error rate. If the worst minute is far worse than the whole-run number, the whole-run number is hiding the incident, and the report must lead with the worst minute.

## Find the actual breaking point

- Failure modes, and what on-call sees: a test that ramps too fast finds the cliff but never sees the knee, so the team provisions for a capacity number that is really a collapse number. A test that stops at the first threshold breach without holding the step cannot say whether the breach was a transient or the true limit. A test that only watches the application server finds the breaking point is really the database, because the database was never instrumented.

## Find the actual breaking point

- Worked check: plot p99 and throughput against offered load, one point per step. The knee is the step where p99 bends upward while throughput still rises. The cliff is the step where throughput flattens or falls while errors rise. Then open the resource dashboard for the knee step and name the resource at its limit: the CPU graph, the connection pool count, or the queue depth. If no resource is at its limit at the knee, the bottleneck is a downstream or a lock you are not measuring, and the next test must instrument it.

## What to measure

- Failure modes, and what on-call sees: a run that watches only the load generator's numbers misses the database saturating, because the generator only sees slow responses, not why. A run that watches only averages misses a memory leak, because the leak shows as a slow upward slope over hours, not as a spike. A run with no per-endpoint split misses that one endpoint is failing while the total error rate looks fine.

## What to measure

- Worked check: during the next run, open the dashboard and confirm you can see all four golden signals, the connection pool count against its size, and at least one queue depth, updating live. If any of those is missing, stop the run and add the instrumentation first: a test you cannot see into is a test you cannot trust.

## Test data and environment

- Failure modes, and what they look like afterwards: a test against a tiny database passes, and the first production query plan change after launch takes the system down. A test that writes to a shared store creates duplicate orders, double charges, or test accounts in production analytics. A test run against production with no abort plan becomes the incident it was meant to prevent.

## Test data and environment

- Worked check: before the run, compare the test database row counts and the instance sizes with production, and write the ratios down: test rows divided by production rows, test CPU divided by production CPU. If any ratio is below 0.1, say so in the report, because the test measured a smaller system. After the run, confirm the test data can be reset to the same seed, so the next run measures the same starting state.

## What a passing load test does NOT prove

- Failure modes, and what they look like afterwards: a team that quotes a passing load test as proof the launch is safe ships into a peak with the wrong traffic mix, and the post-mortem reads like the Prime Day one. A team that treats one passing run as permanent skips the re-run after the next release, and the breaking point moves without anyone noticing.

## What a passing load test does NOT prove

- Worked check: write the verdict as one paragraph with the limits attached, for example: the system held p99 under 1,000 milliseconds and errors under 1 percent at 200 requests per second for 60 minutes against seeded data at production scale in staging, and this does not cover real traffic mix, deploys, or dependency outages. If the paragraph without the limits reads like a guarantee, rewrite it until the limits are part of the claim.


## Pre-register thresholds before you run anything

- Numbers, from the Grafana k6 tutorial on testing for performance: the tutorial's example SLOs are 99 percent of requests successful and 99 percent of requests under 1,000 milliseconds, written as thresholds `http_req_failed: ['rate<0.01']` and `http_req_duration: ['p(99)<1000']`. Those are the tutorial's example values, not a recommendation for your system. Your values come from your SLO.


## Generate realistic load

- Recorded traffic and synthetic scenarios are the two sources, and each has a failure mode. Recorded traffic, captured from production access logs or replayed, has the real mix of endpoints, parameters and timing, but it is old the moment you capture it, it can carry real user data you must scrub, and replaying writes is dangerous because the same write twice is a different outcome. Synthetic scenarios, written by hand from the product's user journeys, are clean and repeatable, but they drift from reality: they hit the happy path, they use the same few accounts and the same few items, and they forget the slow endpoints.


## Generate realistic load

- Use recorded traffic when you need the real endpoint mix and the real parameter distribution, and replay it against staging with writes disabled or pointed at a scratch store. Use synthetic scenarios when you need a repeatable test you can run in CI, and build them from the top user journeys in your analytics, weighted by their real share of traffic, not by what is easy to script.


## Generate realistic load

- A load test that only hits one endpoint proves nothing about the system. Real users log in, browse, search, add to a cart, check out, and retry when something is slow. A single-endpoint test measures one handler and one query, and it misses the shared database, the shared connection pool, and the shared downstream that real traffic saturates. Test the journey, not the endpoint.


## Generate realistic load

- Think time is the pause a real user takes between actions, reading a page, choosing an item, typing a password. Without it, your virtual users fire requests back to back and you test a request rate no human population produces. With it, the same number of virtual users produces a lower, realistic request rate. In Locust, set `wait_time` on the user class: `between(1, 5)` waits a random 1 to 5 seconds after each task, `constant_throughput` caps how often a task runs, and `constant_pacing` caps it to once every set interval, per the Locust docs. The Locust docs warn that wait time is applied after task execution, and that it applies to tasks, not requests, so two requests in one task double the request rate for the same wait time.


## Generate realistic load

- Ramp shape is the load over time, and it must be a shape you chose, not the tool's default. Ramp up gradually, hold at the target, then ramp down. The Grafana k6 docs warn against rollercoaster shapes where load rises and falls several times, because they waste resources and make it hard to isolate which change caused which symptom. A sudden jump from zero to full load is not a ramp, it is a spike test, and it proves something different.


## Generate realistic load

- Open model versus closed model is the choice that most often makes a test lie. In a closed model, a fixed pool of virtual users loops: send a request, wait for the response, think, repeat. Throughput is a consequence of response time, so when the system slows down, the virtual users slow down with it and the load drops exactly when the system is struggling. In an open model, new work arrives on a schedule that does not depend on how fast the system answers, like real users arriving from the internet. The Grafana k6 docs state this directly: in the closed model the start rate of new iterations is tightly coupled with iteration duration, while in the open model the response times of the target system no longer influence the load. Use the open model, k6 arrival-rate executors or the JMeter Open Model Thread Group, when you are asking whether the system absorbs an arrival rate. Use the closed model, k6 VU executors or Locust users, when you are asking about a fixed population of concurrent users, such as logged-in sessions. The two models answer different questions, and the wrong one hides the failure you are looking for.


## Generate realistic load

- The closed-model trap has a name: coordinated omission. When the system slows, closed-model users issue fewer requests, so the measured latency distribution quietly drops the requests that would have been slow, and the test reports a healthy p99 while real users queue. If you use a closed model, watch the achieved request rate over time: a rate that falls as latency rises is the test unloading itself, not the system recovering.


## Generate realistic load

- Size the load with Little's Law before you run: concurrent users is approximately throughput multiplied by response time plus think time, so the virtual users needed is approximately the arrival rate multiplied by the iteration duration. Worked as arithmetic, not a measurement: 200 requests per second at 0.2 seconds needs about 40 virtual users, but at 2.4 seconds the same rate needs about 480, so set `preAllocatedVUs` and `maxVUs` from the slow case, not the fast one. When no virtual user is free at the moment an iteration is due, k6 skips it and increments the `dropped_iterations` metric, per the Grafana k6 docs, so read that metric after every open-model run: a non-zero count means the run did not apply the load you asked for.


## Generate realistic load

- In JMeter, the Thread Group controls the number of threads, the ramp-up period, and the loop count, per the Apache JMeter manual. The ramp-up period is how long JMeter takes to start all threads, spaced evenly: with 10 threads and a 100 second ramp-up, each thread starts 10 seconds after the previous one. The manual's starting rule is ramp-up equal to the number of threads, adjusted up or down from there.


## Read the results: percentiles, never means

- Report p50, p99 and p99.9, and never report a mean alone. p50 is the median user. p99 is the slowest 1 percent of requests, which is the users who retry, abandon a cart, or call support. p99.9 is the slowest 1 in 1,000, which is where timeouts, retries and cascading failures live. A mean folds all of those into one number that describes no actual user.


## Read the results: percentiles, never means

- The arithmetic below is illustrative, worked out by hand so you can check it, not measured from any run. Take 10,000 requests: 9,800 of them take 100 milliseconds and 200 of them take 10,000 milliseconds. The mean is 298 milliseconds, which looks fine. The p99 is 10,000 milliseconds, because the 99th percentile falls inside the slow group. One reader of the mean ships the release; one reader of the p99 does not. That is why the checker fails any result file that reports only a mean.


## Read the results: percentiles, never means

- Read the latency distribution, not just the percentiles. A bimodal distribution, most requests fast and a second hump slow, usually means a cache miss path, a slow query plan, or a downstream that times out and retries. A long flat tail usually means queueing somewhere: a connection pool, a thread pool, or a message queue. Plot the histogram, or at least read p50, p90, p95, p99 and p99.9 together: if p50 is flat while p99 climbs, the slow path is a minority path, and you need to find which requests those are, by endpoint, by user, or by parameter.


## Read the results: percentiles, never means

- Read error rate beside latency, never instead of it. The error rate is failed requests divided by total requests, and k6 reports it as the `http_req_failed` rate, where failed means a status outside 200 to 399 by default, per the Grafana k6 docs. A test can pass its latency threshold while failing 5 percent of requests, and a test can pass its error threshold while timing out the rest. Both numbers must pass.


## Read the results: percentiles, never means

- Read throughput as achieved requests per second, and compare it with the offered load. If you offered 200 requests per second and achieved 140, the system did not serve 200, and the 60 missing requests are the story, not a rounding error. In an open-model test, check `dropped_iterations` too: dropped iterations are load the generator never even sent.


## Read the results: percentiles, never means

- Saturation signals are the early warnings that latency and errors have not shown yet. Watch CPU, memory, database connections in use against the pool size, thread pool queue depth, and message queue depth and age. The Google SRE Book names saturation as one of the four golden signals, alongside latency, traffic and errors, and this skill's measurement section says the same. A system at 95 percent CPU with flat latency is not healthy, it is one spike from the cliff.


## Find the actual breaking point

- Ramp the load in steps and hold at each step long enough for the system to settle, at least a few minutes per step, so you measure steady state at that load, not the transient of the ramp itself. At each step, record p99, error rate, throughput, and the utilisation of every resource you instrumented. Stop when a threshold breaks, and keep the data from every step, because the step before the break is the capacity number.


## Find the actual breaking point

- Identify the scarcest resource: the one whose utilisation hits its limit first as load rises. It is usually CPU, memory, database connections, disk, network, or a downstream service's rate limit. The system-design-fundamentals skill says the same: a system fails at its scarcest resource, not at its user count. Fix that resource and re-run, because the next scarcest resource is now the limit, and it will break at a different load.


## Find the actual breaking point

- The knee and the cliff are different, and confusing them is the most expensive mistake in this skill. The knee is the load where latency starts rising faster than load: throughput still climbs, but each extra request costs more latency than the last. The cliff is the load where throughput stops climbing or falls, errors spike, and the system stops recovering on its own. Capacity planning uses the knee, because operating past it means every extra user makes every user slower. The breaking point you pre-register should be the knee, not the cliff: the load at which p99 first exceeds the target, not the load at which the system falls over.


## Find the actual breaking point

- A system that sheds load gracefully has a knee and no cliff: it rejects excess work fast with 429 or 503 responses, keeps serving the requests it accepts, and recovers when load drops. A system that queues without bound has a cliff: latency grows until timeouts cascade, retries multiply the load, and the system needs a restart or a traffic cut to recover. The Google SRE Book's handling-overload chapter describes exactly this cascade, and the system-design-fundamentals skill covers the shedding and backoff that prevent it.


## What to measure

- The four golden signals, from the Google SRE Book chapter 6, are latency, traffic, errors and saturation. Latency is how long it takes to serve a request, read as p50, p99 and p99.9, never as a mean. Traffic is the demand on the system, read as requests per second and as active sessions or connections. Errors are the rate of failed requests, read as a fraction of total requests and split by status code. Saturation is how full the system is, read as utilisation of the scarcest resource. A run that reports only two of the four has not measured the system.


## What to measure

- Resource utilisation, per resource, against its limit: CPU percent, memory percent and growth over time, database connections in use against pool size, disk percent and growth, network throughput against capacity. Record the limit beside each number, because 80 percent of a 10-connection pool and 80 percent of a 1,000-connection pool are different situations.


## What to measure

- Queue depth and queue age, for every queue in the path: the message queue, the database connection pool wait queue, the thread pool queue. Depth tells you how much work is waiting; age tells you how long the oldest work has waited. A queue that grows steadily while the API looks healthy is the failure hiding behind a good latency number, and the system-design-fundamentals skill says the same about queue depth and age in its queues reference.


## What to measure

- Error budget burn, not just error rate. The error budget is 1 minus the SLO, and burn is how fast the test consumes it. A test that errors at 1 percent against a 99.9 percent SLO burns the budget ten times faster than the SLO allows, even if the test itself is short. The SRE Workbook's multi-window, multi-burn-rate alerting pattern is the production version of the same idea: fast burn and slow burn are different alarms. Report the burn rate beside the error rate, so a short test's damage is visible.


## Test data and environment

- The environment must be production-like in the ways that matter: same instance sizes, same database size and shape, same connection pool settings, same downstream services or realistic fakes of them. A test on a 4-core staging VM does not measure a 32-core production instance, and a test against an empty database does not measure a database with production volumes, because the query plans, the index sizes and the cache hit rates are all different.


## Test data and environment

- Seeded data is data you generate and control: deterministic, repeatable, safe to write to, and easy to reset between runs. Synthetic data is data you fabricate to a shape: useful when real data is sensitive or unavailable, dangerous when its distribution is wrong. Use seeded data for the repeatable CI test and synthetic data shaped from production statistics, the same row counts, the same value distributions, for the realistic test. Never use unscrubbed production data in a test environment: it carries real user data into a system with weaker access controls.


## Test data and environment

- Never load-test production without a plan, and never load-test a shared dependency without telling its owners. The plan names the time window, the maximum load, the abort conditions, the person who can stop the test, and the rollback. Safe production techniques exist: replaying a small share of real traffic against a shadow deployment, adding synthetic traffic during a low-traffic window at a small share of normal load, and mirroring traffic to a candidate that answers nothing. The Artillery blog on load testing in production names traffic replay, synthetic traffic and dark traffic as the three methods, and warns that replay only works when requests are idempotent and commutative, and that a replay loop that feeds itself can blow the system up. Start with staging, and treat production load testing as a separate project with its own approval, not as a bigger staging run.


## What a passing load test does NOT prove

- It does not prove the system survives a deploy. A deploy changes code, configuration, migrations and traffic routing at the same time, and a load test on the old build says nothing about the new one. Re-run the smoke and average-load tests after a deploy, and treat numbers measured at an older commit as describing the old code, which is the same rule evals-and-testing gives for evaluation runs.


## What a passing load test does NOT prove

- A real example of what an untested peak costs: Amazon Prime Day 2018 opened and the site failed within minutes, per CNBC's report on internal Amazon documents. Amazon launched a scaled-down backup homepage, temporarily cut off all international traffic, and added servers by hand, with one internal update reading "Currently out of capacity for scaling. Looking at scavenging hardware." The documents pointed to a breakdown in Sable, an internal compute and storage service, spreading to Prime, authentication and video playback. Outside analysts estimated the roughly one-hour disruption cost 72 to 99 million dollars [UNVERIFIED — secondary source] in lost sales; Amazon never published its own figure, so treat the cost as an analyst estimate, not Amazon's number. The lesson is not that Amazon did not test, it is that a peak exposes the shared system the normal day never stresses.

