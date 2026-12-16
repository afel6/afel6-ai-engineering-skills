---
name: system-design-fundamentals
description: "Use when choosing which scaling mechanism fixes a measured bottleneck: load balancer, CDN, cache, rate limit, autoscaling, replicas, sharding, queue, idempotency key, circuit breaker or SLO alert, each with its trade-off and a check. Not for Postgres detail (database-design), running load tests (load-testing) or REST shape (ecc:api-design)."
---

# System Design Fundamentals

This skill picks the scaling mechanism that fixes a measured bottleneck, and says what it costs, how it fails and how to check it. For prompt caching and cost per invocation, follow token-economics-and-caching. For tracing a bad agent answer to its stage, follow agent-production. For the layered AI product around a model, follow product-ai-architecture. For measured evaluation of a change, follow evals-and-testing. For model calls, tools or human approvals run as workflow steps that must survive a crash, a retry or a long wait without doing anything twice, follow agent-workflow-orchestration.

## Start from the bottleneck, not the user count

- Find the bottleneck before adding any mechanism. Measure first: which resource saturates first under load — CPU, memory, disk, database connections, network — and at what request rate.
- A system fails at its scarcest resource, not at its user count. Two apps with 10,000 users can need completely different mechanisms, because one is read-heavy and the other is write-heavy.
- Add one mechanism at a time, and re-measure after each one. Two changes at once leave you unable to say which one helped, and the evals-and-testing skill says the same about any change.
- Never add a mechanism because a bigger company uses it. Add it because a measurement says the bottleneck it fixes is yours.

## When you need this

The user counts below are estimates, not measurements. Use them to guess where to look first, then measure to confirm. A single slow query can force indexing at 100 users, and a read-only static site may never need sharding at a million.

- At about 100 users, one server and one database are enough. Indexing, caching of the hottest reads, and observability from the first deploy matter, because the first real incident arrives with nothing to look at if you add it later.
- At about 10,000 users, add load balancing with at least two replicas, a CDN for static content, rate limiting per user, and replication for read scaling and failover. A message queue starts paying for itself here, because slow work begins to block the request path.
- At about 1,000,000 users, add sharding, consistent hashing, and a deliberate consistency model, because one database can no longer hold the data or the writes. Circuit breakers on every remote call that can hang stop being optional here, because one slow dependency can take down everything that calls it. Split into microservices only when a team or capability needs its own release cadence or scaling, as in the Microservices row below, not because of the user count.
- Do not build for a million users when you have a hundred. Every mechanism costs something to operate, and an unused one is a failure mode you bought for nothing.

## Decision table

Each row is one mechanism. Read the reference file before you add it: it holds the use and do-not-use rules, the failure modes, the vendor numbers (with their read dates) and a worked check.

| The bottleneck you measured | The mechanism | What it costs or how it fails | Reference file |
| --- | --- | --- | --- |
| One replica failing takes the service down, or traffic is uneven | Load balancer | A new hop and single point of failure; a too-shallow health check keeps sending traffic to a broken replica | Read references/load-balancing.md when you add or debug a balancer |
| Repeat traffic for static or public content hits the origin | CDN | Stale content until the TTL; a fragmented cache key lowers the hit rate; private content cached leaks | Read references/cdn.md when content is public and users are spread out |
| Reads far outnumber writes and the result is expensive | Cache | A second copy that goes stale; stampede, penetration, avalanche; a new failure domain | Read references/caching.md when you add a cache or debug stale data |
| One client or tenant can starve the rest | Rate limit | Too tight rejects good traffic; retry storms; the limiter store failing | Read references/rate-limiting.md when you cap callers or see 429s |
| Load varies and stateless replicas can serve any request | Autoscaling (horizontal scaling) | Cost, thrashing, slow scale-up; no help for a single-writer or hot-key bottleneck | Read references/autoscaling.md when adding replicas for load |
| A selective query scans too many rows | Index | Write cost, storage and unused-index bloat; a wrong index type is ignored | Read references/indexing.md when a query is slow |
| Reads outgrow one database, or failover is needed | Replication (read replicas) | Replication lag, failover loss, split brain | Read references/replication.md when you add replicas or choose sync versus async |
| One table or write rate exceeds one machine and most queries share a key | Sharding | Cross-shard queries, a wrong or monotonic shard key, hot shards, painful rebalancing | Read references/sharding.md before you split data |
| Nodes join and leave often in a key-value or cache layer | Consistent hashing | No range scans; uneven rings; a hot key still hotspots its owners | Read references/consistent-hashing.md when you place keys across nodes |
| Replicas or regions serve stale reads | Consistency level (eventual, session, strong) | Read-your-writes and monotonic-read violations, lost updates | Read references/eventual-consistency.md when you choose or debug a consistency level |
| Slow or bursty work blocks the request path | Queue and background jobs | Depth, age, poison messages, duplicates; a second system to run | Read references/queues.md when work can be deferred |
| Retries or at-least-once delivery cause duplicate side effects | Idempotency key | A key store; in-flight races, expired or reused keys | Read references/idempotency.md on every mutating endpoint that charges or creates |
| One team or capability needs its own scaling or release cadence | Microservices | Network calls, partial failure, a distributed monolith | Read references/microservices.md before splitting a monolith |
| One slow dependency exhausts the caller's threads | Circuit breaker and bulkhead | Tuning risk: trips on noise or never trips; half-open floods | Read references/circuit-breakers.md when a remote call can hang |
| You cannot tell how the system fails, or alerts are noisy or silent | Observability, SLOs and burn-rate alerts | Cost, alert fatigue, cardinality explosion, slow burns with no page | Read references/slo-alerting.md when you set SLOs or alerts |

## Build order for a solo builder

- Implement first, in this order: indexing on the queries that actually run, caching of the hottest reads with an invalidation plan, observability from the first deploy, a load balancer with two replicas once you have more than one, and idempotency keys on every mutating endpoint that charges or creates something. These five pay for themselves immediately and cost the least to operate.
- Add next, when a measurement says so: a CDN for static content, rate limiting per user, replication for reads and failover, a message queue for slow work, and a circuit breaker around your slowest dependency.
- Defer until the bottleneck is proven: sharding, consistent hashing, and a deliberate consistency model. These are the most expensive mechanisms here to operate and the hardest to undo, and most solo systems never need them.
- Do not build yourself what a managed service already does well: the load balancer, the CDN, the managed database with replicas, the managed queue, and the managed cache. Your time is the scarcest resource, and a managed service's failure modes are documented, while your own implementation's are discovered in production.
- When you do adopt a managed service, read its quotas and defaults before you depend on them, because the numbers in the reference files are that service's defaults, not universal constants. A different provider's defaults will differ.

## Check before you ship

- Confirm you measured the bottleneck first, and the mechanism you added is the one that fixes it.
- Confirm every cached key has an invalidation rule, every mutating endpoint has an idempotency key where a duplicate would harm, and every rate limit has a Retry-After or reason header.
- Confirm health checks test the real dependency, not just the root path, and the load balancer's fail-open behaviour is understood.
- Confirm the queue has a dead-letter queue, the breaker has a half-open probe limit, and the autoscaler has resource requests set.
- Confirm the SLO, the error budget, and the page versus ticket thresholds are written down, and the burn-rate alerts fire in staging before they are needed in production.
- Confirm the shard key, if you sharded, is the key your queries actually use, and that no single tenant can hotspot one shard.
- Confirm the limits are stated in the release notes, including what the system cannot do and what it will not do without a human.
