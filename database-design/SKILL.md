---
name: database-design
description: "Use when designing or reviewing a Postgres (PostgreSQL) schema, migration, slow query, pool or transaction: constraints, enum vs lookup, JSONB vs columns, timestamptz, lock-safe DDL, EXPLAIN (ANALYZE, BUFFERS), PgBouncer modes, isolation and 40001 retries, RLS. Not for ORM migration code (ecc:database-migrations) or a quick index lookup (ecc:postgres-patterns)."
---

# Database Design

This skill is Postgres-first and hands-on: every section ends with a worked check you can run against a real Postgres, or a local Postgres in Docker, and names the exact command, view or log line to look at.

This skill is the practice to system-design-fundamentals' theory. That skill covers indexing types, replication lag, sharding keys and consistent hashing at the concept level; this skill does not repeat those sections, it points at them and tells you what to type. For deploying a migration, follow safe-deployment, the sibling skill for rollout, rollback and verification; this skill covers what the migration contains, not how it ships. For tenant filtering and row-level security, the rule from rag-quality applies unchanged: a tenant filter is unconditional and never traded for recall or performance, and the same holds for a row-level security policy here. For guarded SQL access from an agent, follow agent-production: a read-only runner, a single plain select, a row limit and a timeout, and refuse every other statement.

Start from the queries, not the tables. A schema that fits the writes and fights the reads is a schema you will rewrite under load.

## Start from the queries, not the tables

- List the queries before you draw the tables. (Full detail in `references/worked-checks.md`.)
- Design for the hot query, not the average query. One query running a thousand times a minute with a sequential scan matters more than a hundred queries running once a day.
- A table you only ever read by its primary key needs almost no design. A table you filter, join, aggregate and paginate needs its access patterns written down first, because each pattern pulls the schema in a different direction.
- Do not normalise first and measure later, and do not denormalise first and regret later. Write the queries, then choose the shape that serves them, then check the failure modes below.

## Schema design

**Normalisation versus denormalisation**

- Normalisation means each fact lives in exactly one place: one row for a customer, one row for an order, a foreign key from order to customer. (Full detail in `references/worked-checks.md`.)
- Use normalisation when the data is written in more than one place, when correctness matters more than read speed, when the same fact is updated independently of the rows that reference it, and when you cannot name every read pattern in advance. (Full detail in `references/worked-checks.md`.)
- Denormalise when a read pattern is measured slow, the join is the proven bottleneck, the duplicated data changes rarely or is derived from a single writer, and you have a written invalidation rule for the copy. (Full detail in `references/worked-checks.md`.)
- Do not denormalise because a query looks complicated, because a join feels slow without a measurement, or because an ORM makes joins awkward. (Full detail in `references/worked-checks.md`.)
- The trade-off is write correctness for read speed. Normalised writes are one row, one place, one truth. Denormalised reads are one row, no join, but every write must now update every copy, in the same transaction, or accept that copies disagree for a while.

**Keys and constraints as the last line of defence**

- The database is the last line of defence for your data, because it is the only layer every writer passes through. (Full detail in `references/worked-checks.md`.)
- Put a primary key on every table. Use a generated identity or a UUID, never a meaningful business value that can change, such as an email address or a slug. A key that changes forces every referencing row to change with it.
- Put a foreign key on every reference, with an explicit ON DELETE rule you chose, not the default. (Full detail in `references/worked-checks.md`.)
- Put a UNIQUE constraint on every value that must be unique, including the natural key alongside a surrogate primary key. (Full detail in `references/worked-checks.md`.)
- Put a CHECK constraint on every invariant the data must always satisfy, such as a price that cannot be negative, an end date that cannot precede a start date, or a status that must come from a fixed set. (Full detail in `references/worked-checks.md`.)
- Use NOT NULL for every column that must always have a value, and decide the default at the same time. A nullable column that your code always fills is a column waiting for a NULL from a writer that did not get the message.
- Use DEFERRABLE constraints only when a single statement cannot satisfy the constraint mid-transaction, such as a circular reference or a reordering, and document why. (Full detail in `references/worked-checks.md`.)
- Do not rely on application code alone for uniqueness, referential integrity, or range checks. (Full detail in `references/worked-checks.md`.)
- The trade-off is write friction for data you can trust. Every constraint is a write that can fail, and a failed write is a user-facing error. The alternative is data you cannot trust, which fails silently and everywhere.

**Enums versus lookup tables**

- A Postgres enum type is a fixed set of named values stored as 4 bytes, ordered by the order they were declared, and checked by the database on every write. A lookup table is a normal table with one row per value, referenced by foreign key.
- Use an enum when the set is small, stable, and owned by the code, such as an order status with five values that changes once a year. The database enforces it, the values are readable in the data, and no join is needed to display them.
- Use a lookup table when the set changes at runtime, when values carry extra data such as a display name, a sort order, an active flag, or a translation, when users or admins must add values without a deploy, or when you need to count or report over the set. (Full detail in `references/worked-checks.md`.)
- Do not use an enum for values that arrive from outside your control, such as a payment provider's status codes, because a new value from the provider becomes a failed insert instead of a new row. (Full detail in `references/worked-checks.md`.)
- Know the sharp edges before you choose an enum. (Full detail in `references/worked-checks.md`.)
- The trade-off is enforcement and simplicity for flexibility. An enum is enforced everywhere with no join; a lookup table can grow, carry metadata, and be managed without a deploy.

**JSONB versus columns**

- JSONB is a binary JSON value stored in a column: structured, indexable with a GIN index, queryable with operators, and schemaless inside the column. A regular column is typed, constrained, indexed by B-tree, and visible to every tool that reads the schema.
- Use a column when the field is filtered, joined, sorted, aggregated, constrained, or needed by reporting, because a column gets a B-tree index, a CHECK constraint, a NOT NULL, and a type the planner understands. (Full detail in `references/worked-checks.md`.)
- Use JSONB with a GIN index when you do filter inside the document, and index the specific paths you query rather than the whole document when you can. A GIN index over a large JSONB document is bigger and slower to maintain than a B-tree over one column.
- Do not store a field in JSONB because you are unsure whether it deserves a column. (Full detail in `references/worked-checks.md`.)
- Do not use JSONB as a way to avoid migrations. A schema change you refuse to make does not disappear; it moves into application code, where it is untyped, untested by the database, and different in every service that reads the column.
- The trade-off is flexibility for everything the database normally gives you: types, constraints, indexes, planner statistics, and tools that read the schema. JSONB keeps the flexibility and gives up most of the rest.

**Timestamps and timezones**

- Store every moment something happened as timestamptz, timestamp with time zone. (Full detail in `references/worked-checks.md`.)
- The name misleads: timestamptz does not store a time zone. (Full detail in `references/worked-checks.md`.)
- Both types take 8 bytes and have microsecond resolution, per the PostgreSQL docs, so the correct type costs nothing in space. (Full detail in `references/worked-checks.md`.)
- Set the session TimeZone explicitly in the application, and store and compare in UTC. (Full detail in `references/worked-checks.md`.)
- Know that now() returns the start of the current transaction, per the PostgreSQL docs, so every call to now() inside one transaction returns the same instant. (Full detail in `references/worked-checks.md`.)
- Do not store dates as text, do not store epoch seconds in an integer column when a timestamptz column does the job, and do not let the application format a timestamp into a string before storing it, because the string carries no type and the next reader must guess the zone. (Full detail in `references/worked-checks.md`.)

## Migrations

**Expand and contract**

- Expand and contract is the only safe shape for a schema change on a live database. (Full detail in `references/worked-checks.md`.)
- A backward-compatible migration is one the old code can run against and the new code can run against, in either order. (Full detail in `references/worked-checks.md`.)
- A destructive change never ships in the same deploy as the code that needs it. (Full detail in `references/worked-checks.md`.)
- Run each migration in its own transaction when the statements allow it, so a failure rolls the whole migration back instead of leaving half a schema. (Full detail in `references/worked-checks.md`.)
- Do not run a migration that rewrites a table without knowing the table size and the lock it takes. (Full detail in `references/worked-checks.md`.)
- The trade-off is deploy count for safety. (Full detail in `references/worked-checks.md`.)
- Numbers, from the PostgreSQL docs: a standard CREATE INDEX takes a single table scan under a write-blocking lock; CREATE INDEX CONCURRENTLY takes two scans, no write lock, requires more total work and takes significantly longer, and only one concurrent index build can run on a table at a time. (Full detail in `references/worked-checks.md`.)

**Migration failure modes to plan for**

- A migration can fail in the middle, can succeed on one database and fail on another, and can succeed and still be wrong. Plan for all three.
- Make every migration re-runnable or make the runner record applied migrations and never re-run them. (Full detail in `references/worked-checks.md`.)
- Never edit a migration that has already run in production. A changed migration file means staging and production ran different SQL under the same name, and no one can say what the schema is. Write a new migration that fixes the old one.
- Back up before a destructive migration, and test the rollback, not just the migration. A migration with no tested rollback is a one-way door, and the time to discover that is not during the incident.
- Keep migrations small and single-purpose. (Full detail in `references/worked-checks.md`.)

## Query tuning with EXPLAIN

- Run EXPLAIN (ANALYZE, BUFFERS) on a copy of production data and read it bottom up: a large gap between estimated and actual rows means stale statistics, so fix those before you add an index or force a plan. (Full detail in `references/worked-checks.md`.)
- Read references/explain.md when reading a plan, tuning a slow query, or finding slow and unused work in the pg_stat views.

## Connection pooling

- Size the pool from the database's cores, divided across application instances, and add a server-side pooler instead of raising max_connections. (Full detail in `references/worked-checks.md`.)
- Read references/pooling.md when sizing a pool, choosing a PgBouncer mode, or debugging connection timeouts.

## Transactions and isolation levels

- Use read committed by default, repeatable read for a consistent multi-statement view, and serializable only for invariants that span rows. (Full detail in `references/worked-checks.md`.)
- Read references/isolation.md when handling lost updates, write skew, 40001 retries or long transactions.

## When to denormalise

- Denormalise only for a measured slow read, and give every copy a written invalidation rule: the event, the refresh and the staleness. (Full detail in `references/worked-checks.md`.)
- Read references/denormalisation.md when adding a materialised view, a counter cache or any duplicated column.

## Row-level security and tenant isolation

- Row-level security is a policy on a table that filters rows by the current session's context, such as a tenant id set at the start of the request. (Full detail in `references/worked-checks.md`.)
- Enable it with ALTER TABLE ... ENABLE ROW LEVEL SECURITY, and write a policy that reads the tenant from a transaction-scoped setting, for example USING (tenant_id = NULLIF(current_setting('app.current_tenant', true), '')::uuid). The application sets it inside an explicit transaction on every request with SELECT set_config('app.current_tenant', $1, true) (or SET LOCAL with a literal), never with a plain SET or set_config(..., false). A session-level value outlives the request. On a pooled connection it is inherited by the next borrower, and in PgBouncer transaction mode it can land on another client's server connection entirely (see references/pooling.md). SET LOCAL outside a transaction block only warns and has no effect, so an autocommit request is unscoped. A policy that references a value the application never sets has three possible outcomes, depending on how it is written: it denies everything, it allows everything, or it raises an error (current_setting without missing_ok errors on an unknown setting). Test each one.
- Superusers and roles with BYPASSRLS always bypass row-level security, and table owners bypass it too unless the table has ALTER TABLE ... FORCE ROW LEVEL SECURITY. (Full detail in `references/worked-checks.md`.)
- A view over a row-level security table runs as the view owner unless it is created with security_invoker set to true, per the PostgreSQL docs. (Full detail in `references/worked-checks.md`.)
- The rule from rag-quality applies here without exception: a tenant filter is unconditional and never traded for recall or performance. (Full detail in `references/worked-checks.md`.)
- Do not use row-level security as a substitute for a tenant column and a filter in the application. (Full detail in `references/worked-checks.md`.)

## Executable standard

- `${CLAUDE_SKILL_DIR}/scripts/db-check.py` scans SQL migration files for unsafe patterns (DB-01 to DB-14) and names the file and line of each finding. It is Experimental: its false-positive and false-negative rates are unproven, so run it in CI as a non-blocking report and read its findings; do not fail the build on it until its checks are validated.
- Run `python "${CLAUDE_SKILL_DIR}/scripts/db-check.py" <migrations-dir>`, and with `--strict` to make warnings fail the run too; it prints text, or JSON with `--json` (`--no-evidence` leaves the quoted SQL out of either), and exits 0 when clean, 1 on a failing check, and 2 when it gives no verdict: the folder holds no readable `.sql` file (it does not read Python or other migration formats), or part of the folder could not be read, with or without `--strict`. Scripts need Python 3.10+ (`python` on Windows; use `python3` if `python` is missing). Use `${CLAUDE_SKILL_DIR}/scripts/db-waivers.example.json` (a DB-02 waiver for one migration file) as the starter template when waiving a reviewed finding with `--waivers`; a waiver matches when its id and its file, relative to the scanned folder, both match the finding.
- Exit code 3 means the script itself crashed. Treat the result, and exit code 2, as not checked and report the error text.
- The script reads migrations for unsafe changes, not for schema quality. Its one schema-quality check is DB-14: a column named after a table the scanned files create (`user_id` beside `users`) with no REFERENCES and no FOREIGN KEY. It does not see a missing foreign key on a column named otherwise (`owner_id`, `created_by`), it does not check that a foreign key column has an index, and it does not judge normal form, types or constraints. Review those against this skill by hand.
- What the script cannot check, and you must: whether a DROP COLUMN was genuinely preceded by a deprecation, whether an index is the right index rather than merely a concurrent one, whether a migration was tested against production-sized data, whether a rollback was tested, and whether the deploy order matches expand and contract. (Full detail in `references/worked-checks.md`.)
- Worked check: run `python "${CLAUDE_SKILL_DIR}/scripts/db-check.py" <migrations-dir>` against your migrations directory, then run it with `--strict`, and confirm both exit codes. Run `--self-test` to confirm the script still passes its own two examples. Then write one unsafe migration fixture and one safe fixture for each check, run the script against both, and confirm the unsafe one fails and the safe one passes. The repo's test suite does exactly this.
- Read references/db-check.md when you need the rule list DB-01 to DB-14 and what each one flags, or when the migrations are for SQLite or another engine that is not PostgreSQL.

## What this skill deliberately does not cover

- Indexing types, replication lag, sharding keys and consistent hashing at the concept level live in system-design-fundamentals; this skill uses them and does not repeat them.
- Migration deployment, rollout, rollback verification and deploy order live in safe-deployment; this skill covers what a migration contains, not how it ships.
- Tenant-filtered retrieval and citation mechanics live in rag-quality, and the retrieval permission model (ACLs on chunks, trimming, cache scope) in permission-aware-retrieval; this skill writes the RLS policies they rely on and does not repeat their retrieval checks.
- Guarded SQL access from an agent, including the read-only runner, lives in agent-production.
- Choosing a database engine, Postgres versus MySQL versus a document store versus a key-value store, is not covered here. This skill assumes PostgreSQL and says so in its description; references/db-check.md says which script checks still hold on SQLite. An engine choice needs its own comparison with measured workloads.
- Backup, point-in-time recovery, and high-availability failover are not covered here. They are operational concerns with their own runbooks, and a schema skill that pretends to cover them would do both jobs badly.

## Worked checks and failure modes

- Read `references/worked-checks.md` for the detailed worked checks and on-call failure modes moved out of this file to keep context load under 5,000 tokens.
