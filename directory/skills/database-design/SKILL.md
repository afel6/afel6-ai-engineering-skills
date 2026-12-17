---
name: database-design
description: "Use when designing or reviewing a Postgres (PostgreSQL) schema, migration, slow query, pool or transaction: constraints, enum vs lookup, JSONB vs columns, timestamptz, lock-safe DDL, EXPLAIN (ANALYZE, BUFFERS), PgBouncer modes, isolation and 40001 retries, RLS. Not for ORM-specific migration code or a quick index lookup."
---

# Database Design

This skill is Postgres-first and hands-on: its checks are meant to run against a real Postgres, or a local Postgres in a container, and name the view, setting or log line to look at.

This skill is the practice to system-design-fundamentals' theory. That skill covers indexing types, replication lag, sharding keys and consistent hashing at the concept level; this skill does not repeat those sections, it points at them and tells you what to type. For deploying a migration, follow safe-deployment, the sibling skill for rollout, rollback and verification; this skill covers what the migration contains, not how it ships. For tenant filtering and row-level security, the rule from rag-quality applies unchanged: a tenant filter is unconditional and never traded for recall or performance, and the same holds for a row-level security policy here. For guarded SQL access from an agent, follow agent-production: a read-only runner, a single plain select, a row limit and a timeout, and refuse every other statement.

Start from the queries, not the tables. A schema that fits the writes and fights the reads is a schema you will rewrite under load.

## Start from the queries, not the tables

- List the queries before you draw the tables.
- Design for the hot query, not the average query. One query running a thousand times a minute with a sequential scan matters more than a hundred queries running once a day.
- A table you only ever read by its primary key needs almost no design. A table you filter, join, aggregate and paginate needs its access patterns written down first, because each pattern pulls the schema in a different direction.
- Do not normalise first and measure later, and do not denormalise first and regret later. Write the queries, then choose the shape that serves them, then check the failure modes below.

## Schema design

**Normalisation versus denormalisation**

- Normalisation means each fact lives in exactly one place: one row for a customer, one row for an order, a foreign key from order to customer.
- Use normalisation when the data is written in more than one place, when correctness matters more than read speed, when the same fact is updated independently of the rows that reference it, and when you cannot name every read pattern in advance.
- Denormalise when a read pattern is measured slow, the join is the proven bottleneck, the duplicated data changes rarely or is derived from a single writer, and you have a written invalidation rule for the copy.
- Do not denormalise because a query looks complicated, because a join feels slow without a measurement, or because an ORM makes joins awkward.
- The trade-off is write correctness for read speed. Normalised writes are one row, one place, one truth. Denormalised reads are one row, no join, but every write must now update every copy, in the same transaction, or accept that copies disagree for a while.

**Keys and constraints as the last line of defence**

- The database is the last line of defence for your data, because it is the only layer every writer passes through.
- Put a primary key on every table. Use a generated identity or a UUID, never a meaningful business value that can change, such as an email address or a slug. A key that changes forces every referencing row to change with it.
- Put a foreign key on every reference, with an explicit ON DELETE rule you chose, not the default.
- Put a UNIQUE constraint on every value that must be unique, including the natural key alongside a surrogate primary key.
- Put a CHECK constraint on every invariant the data must always satisfy, such as a price that cannot be negative, an end date that cannot precede a start date, or a status that must come from a fixed set.
- Use NOT NULL for every column that must always have a value, and decide the default at the same time. A nullable column that your code always fills is a column waiting for a NULL from a writer that did not get the message.
- Use DEFERRABLE constraints only when a single statement cannot satisfy the constraint mid-transaction, such as a circular reference or a reordering, and document why.
- Do not rely on application code alone for uniqueness, referential integrity, or range checks.
- The trade-off is write friction for data you can trust. Every constraint is a write that can fail, and a failed write is a user-facing error. The alternative is data you cannot trust, which fails silently and everywhere.

**Enums versus lookup tables**

- A Postgres enum type is a fixed set of named values stored as 4 bytes, ordered by the order they were declared, and checked by the database on every write. A lookup table is a normal table with one row per value, referenced by foreign key.
- Use an enum when the set is small, stable, and owned by the code, such as an order status with five values that changes once a year. The database enforces it, the values are readable in the data, and no join is needed to display them.
- Use a lookup table when the set changes at runtime, when values carry extra data such as a display name, a sort order, an active flag, or a translation, when users or admins must add values without a deploy, or when you need to count or report over the set.
- Do not use an enum for values that arrive from outside your control, such as a payment provider's status codes, because a new value from the provider becomes a failed insert instead of a new row.
- Know the sharp edges before you choose an enum.
- The trade-off is enforcement and simplicity for flexibility. An enum is enforced everywhere with no join; a lookup table can grow, carry metadata, and be managed without a deploy.

**JSONB versus columns**

- JSONB is a binary JSON value stored in a column: structured, indexable with a GIN index, queryable with operators, and schemaless inside the column. A regular column is typed, constrained, indexed by B-tree, and visible to every tool that reads the schema.
- Use a column when the field is filtered, joined, sorted, aggregated, constrained, or needed by reporting, because a column gets a B-tree index, a CHECK constraint, a NOT NULL, and a type the planner understands.
- Use JSONB with a GIN index when you do filter inside the document, and index the specific paths you query rather than the whole document when you can. A GIN index over a large JSONB document is bigger and slower to maintain than a B-tree over one column.
- Do not store a field in JSONB because you are unsure whether it deserves a column.
- Do not use JSONB as a way to avoid migrations. A schema change you refuse to make does not disappear; it moves into application code, where it is untyped, untested by the database, and different in every service that reads the column.
- The trade-off is flexibility for everything the database normally gives you: types, constraints, indexes, planner statistics, and tools that read the schema. JSONB keeps the flexibility and gives up most of the rest.

**Timestamps and timezones**

- Store every moment something happened as timestamptz, timestamp with time zone.
- The name misleads: timestamptz does not store a time zone.
- Both types take 8 bytes and have microsecond resolution, per the PostgreSQL docs, so the correct type costs nothing in space.
- Set the session TimeZone explicitly in the application, and store and compare in UTC.
- Know that now() returns the start of the current transaction, per the PostgreSQL docs, so every call to now() inside one transaction returns the same instant.
- Do not store dates as text, do not store epoch seconds in an integer column when a timestamptz column does the job, and do not let the application format a timestamp into a string before storing it, because the string carries no type and the next reader must guess the zone.

## Migrations

**Expand and contract**

- Expand and contract is the only safe shape for a schema change on a live database.
- A backward-compatible migration is one the old code can run against and the new code can run against, in either order.
- A destructive change never ships in the same deploy as the code that needs it.
- Run each migration in its own transaction when the statements allow it, so a failure rolls the whole migration back instead of leaving half a schema.
- Do not run a migration that rewrites a table without knowing the table size and the lock it takes.
- The trade-off is deploy count for safety.
- Numbers, from the PostgreSQL docs: a standard CREATE INDEX takes a single table scan under a write-blocking lock; CREATE INDEX CONCURRENTLY takes two scans, no write lock, requires more total work and takes significantly longer, and only one concurrent index build can run on a table at a time.

**Migration failure modes to plan for**

- A migration can fail in the middle, can succeed on one database and fail on another, and can succeed and still be wrong. Plan for all three.
- Make every migration re-runnable or make the runner record applied migrations and never re-run them.
- Never edit a migration that has already run in production. A changed migration file means staging and production ran different SQL under the same name, and no one can say what the schema is. Write a new migration that fixes the old one.
- Back up before a destructive migration, and test the rollback, not just the migration. A migration with no tested rollback is a one-way door, and the time to discover that is not during the incident.
- Keep migrations small and single-purpose.

## Query tuning with EXPLAIN

- Run EXPLAIN (ANALYZE, BUFFERS) on a copy of production data and read it bottom up: a large gap between estimated and actual rows means stale statistics, so fix those before you add an index or force a plan.

## Connection pooling

- Size the pool from the database's cores, divided across application instances, and add a server-side pooler instead of raising max_connections.

## Transactions and isolation levels

- Use read committed by default, repeatable read for a consistent multi-statement view, and serializable only for invariants that span rows.

## When to denormalise

- Denormalise only for a measured slow read, and give every copy a written invalidation rule: the event, the refresh and the staleness.

## Row-level security and tenant isolation

- Row-level security is a policy on a table that filters rows by the current session's context, such as a tenant id set at the start of the request.
- Enable it with ALTER TABLE ... ENABLE ROW LEVEL SECURITY, and write a policy that reads the tenant from a transaction-scoped setting, for example a USING clause that compares tenant_id with a custom current_tenant setting under an app prefix, read with current_setting and missing_ok true, turned into NULL when empty with NULLIF, and cast to uuid. The application sets it inside an explicit transaction on every request with set_config, is_local true and the tenant as a bound parameter (or SET LOCAL with a literal), never with a plain SET or set_config with is_local false. A session-level value outlives the request. On a pooled connection it is inherited by the next borrower, and in PgBouncer transaction mode it can land on another client's server connection entirely. SET LOCAL outside a transaction block only warns and has no effect, so an autocommit request is unscoped. A policy that references a value the application never sets has three possible outcomes, depending on how it is written: it denies everything, it allows everything, or it raises an error (current_setting without missing_ok errors on an unknown setting). Test each one.
- Superusers and roles with BYPASSRLS always bypass row-level security, and table owners bypass it too unless the table has ALTER TABLE ... FORCE ROW LEVEL SECURITY.
- A view over a row-level security table runs as the view owner unless it is created with security_invoker set to true, per the PostgreSQL docs.
- The rule from rag-quality applies here without exception: a tenant filter is unconditional and never traded for recall or performance.
- Do not use row-level security as a substitute for a tenant column and a filter in the application.

## Manual migration review

This bundle contains no migration checker; do not treat an omitted, unreadable or non-SQL migration as reviewed.

The review criteria cover unsafe schema changes, including destructive operations, and a narrow naming-based foreign-key check. They do not prove schema quality: manually review foreign keys with non-obvious names, indexes, normalization, types, constraints and production-scale behavior.

For each rule, create a safe and an unsafe migration example in the project that owns the migrations. Confirm the unsafe case is caught and the safe one is accepted. Record reviewed exceptions with the rule, file, reason, owner and expiry; verify the exception still applies before each release.

The review cannot establish whether a deprecation truly preceded a column removal, whether an index is the right index rather than merely concurrent, whether production-sized data was tested, whether rollback was exercised, or whether deploy order follows expand-and-contract. Verify these separately.

## What this skill deliberately does not cover

- Indexing types, replication lag, sharding keys and consistent hashing at the concept level live in system-design-fundamentals; this skill uses them and does not repeat them.
- Migration deployment, rollout, rollback verification and deploy order live in safe-deployment; this skill covers what a migration contains, not how it ships.
- Tenant-filtered retrieval and citation mechanics live in rag-quality, and the retrieval permission model (ACLs on chunks, trimming, cache scope) in permission-aware-retrieval; this skill writes the RLS policies they rely on and does not repeat their retrieval checks.
- Guarded SQL access from an agent, including the read-only runner, lives in agent-production.
- Choosing a database engine, Postgres versus MySQL versus a document store versus a key-value store, is not covered here. An engine choice needs its own comparison with measured workloads.
- Backup, point-in-time recovery, and high-availability failover are not covered here. They are operational concerns with their own runbooks, and a schema skill that pretends to cover them would do both jobs badly.
