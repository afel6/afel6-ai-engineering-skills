# database-design — Worked Checks and Failure Modes

## Start from the queries, not the tables

- Worked check: pick the five most frequent queries in your application, from pg_stat_statements if you have it, and for each one write the filter columns, the join columns and the sort columns on one line. If you cannot name the filter columns for a query, you do not yet know what index it needs. The pg_stat_statements query is in references/explain.md.

## Schema design

- Failure modes, and what on-call sees: a duplicated status column that one code path updates and another forgets shows as two screens disagreeing about the same order, with no error anywhere, because both copies are valid rows. A denormalised total that is updated by application code instead of the database shows as totals drifting after a failed request or a retry, because the retry ran the increment twice. A schema normalised past the point of use shows as every page load running five joins and the slow query log filling with the same join pattern.

## Schema design

- Worked check: pick one duplicated column and run a query that counts rows where the copy disagrees with the source, for example a stored order total compared against the sum of its line items. Any nonzero count is a live inconsistency, and the query that finds it belongs in a scheduled check, not in a one-off investigation.

## Schema design

- Failure modes, and what on-call sees: a missing unique constraint shows as duplicate accounts, duplicate orders, or duplicate charges, discovered by a customer, not by a monitor, because nothing errored. A missing foreign key shows as orphan rows after a delete, and reports that silently undercount. A CASCADE you did not intend shows as a single delete wiping a whole tree of rows, discovered after the fact from a backup.

## Schema design

- Worked check: list the constraints on your most important table with a query against information_schema.table_constraints and information_schema.key_column_usage, and for each foreign key check pg_constraint for its delete rule. Any reference without a foreign key, and any unique business value without a unique index, is a gap to close. Then try inserting a duplicate of a unique value and a child row with a nonexistent parent in a transaction you roll back, and confirm both fail: if either succeeds, the constraint is missing.

## Schema design

- Failure modes, and what on-call sees: a new status from an external system shows as failed inserts with an invalid input value for enum error, and every write stops until the enum is extended. An enum value added and used in the same transaction shows as the migration failing at the statement that uses it, because the new value cannot be used until the transaction commits. A lookup table without a foreign key shows as rows referencing values that were deleted, which is the same orphan problem as a missing foreign key above.

## Schema design

- Worked check: run SELECT enumlabel FROM pg_enum joined to pg_type for your enum types, and count the values and their declaration order. If any enum has more than about ten values, or values that arrived from an external system, it is a lookup table wearing an enum's clothes. Then check your migration runner: if it wraps migrations in a transaction, confirm no migration uses an enum value in the same transaction that adds it, because that fails. db-check.py (DB-06) flags a new enum value used, as the same quoted literal, later in the same explicit BEGIN ... COMMIT block that added it; it cannot see a transaction your migration runner opens for you, so check those migrations by hand.

## Schema design

- Failure modes, and what on-call sees: a JSONB field that grew into a filter shows as a query that cannot use an index and scans the table, with the planner estimating badly because it has no statistics inside the document. A JSONB document with a missing or mistyped field shows as a query returning no rows or wrong rows with no error, because the operator simply does not match. A GIN index on a wide JSONB column shows as write latency climbing, because every update rewrites the inverted entries.

## Schema design

- Worked check: for each JSONB column, run a query counting rows where a field you filter on is missing or has an unexpected type, using jsonb_typeof. Any nonzero count is data the schema would have rejected. Then run EXPLAIN on the query that filters inside the document: if it shows a sequential scan and a GIN index exists, check whether the operator in the query matches an operator the GIN index supports, because a GIN index only helps queries written in its operators.

## Schema design

- Failure modes, and what on-call sees: a plain timestamp column fed by DEFAULT now() shows as reports shifting by an hour at a daylight saving boundary, or by the server's zone offset the day someone changes the server zone, with no error and no schema change to blame. A timestamptz compared against a plain timestamp shows as rows missing from a range query, because the comparison converts one side and not the other. An AT TIME ZONE applied twice shows as values shifted by the zone offset in exactly one direction, because the operator converts in both directions depending on its input type.

## Schema design

- Worked check: list every timestamp column in your schema from information_schema.columns and count how many are timestamp without time zone. Each one is a column to justify or convert. Then run SHOW TimeZone in your application session and in psql, and compare: if they differ, the same timestamptz value displays differently in the two sessions, and any code that compares displayed strings instead of instants is wrong.

## Migrations

- Failure modes, and what on-call sees: a NOT NULL column added without a default shows as the migration failing on existing rows, or, if the table was empty in staging, as the first real insert failing in production. A plain CREATE INDEX on a large table shows as writes queueing and timing out for the whole build, because the standard build locks out writes; the PostgreSQL docs say very large tables can take many hours to be indexed. A DROP COLUMN shipped with the code that needs the new shape shows as the old instances erroring on every request during a rolling deploy, with errors that stop the moment the rollout finishes, which is the signature of a deploy-order bug. A concurrent index build that fails leaves an INVALID index behind, per the PostgreSQL docs, which still enforces a uniqueness constraint if it was a unique build, and must be dropped before retrying. A migration that ran halfway and was retried shows as duplicate object errors, because the first run created the object and the second run tries again: migrations must be written to be re-runnable, or the runner must record what already applied.

## Migrations

- Worked check: before running a migration, run SELECT pg_size_pretty(pg_total_relation_size('your_table')) for every table it touches, and list the locks each statement takes from the PostgreSQL docs lock table. Any statement taking ACCESS EXCLUSIVE on a table larger than you can afford to lock needs the expand-and-contract route. After running it, query pg_stat_activity for the migration's session and pg_locks for the locks it holds, and confirm the migration finished with no lock still held and no INVALID index left behind by querying pg_index where indisvalid is false.

## Migrations

- Worked check: run your migrations against a copy of production data, not an empty database, and time each one. A migration that takes seconds on an empty table and minutes on a full one is a migration whose lock duration you have not measured. Then run the rollback for the same migration against the same copy and confirm the schema returns to its prior state.

## Row-level security and tenant isolation

- Failure modes, and what on-call sees: a policy that references an unset session variable shows as every query returning no rows or failing with an unrecognized configuration parameter error, both loud and quickly found, or as every query returning all rows, or another tenant's rows when a session-level value was left on a pooled connection, which is silent and found by a customer. A view without security_invoker shows as a report containing another tenant's rows, with no error, because the view ran as its owner. A policy that is enabled but has no policy at all shows as every query returning no rows, because the default with row-level security enabled and no policy is deny.

## Row-level security and tenant isolation

- Worked check: run every step as the application's own role. A check run as a superuser, a BYPASSRLS role or the non-forced owner sees every row and proves nothing. First confirm SELECT rolsuper, rolbypassrls FROM pg_roles WHERE rolname = current_user; returns false, false, and check ownership with SELECT relrowsecurity, relforcerowsecurity, pg_get_userbyid(relowner) AS owner FROM pg_class WHERE relname = '<table>'; if current_user is the owner, relforcerowsecurity must be true. Then set the session context to tenant A, insert a row as tenant B through a second session, and query the table as tenant A: the row must not appear. Then query the same table through each view that reads it, as a user who is not the view owner: any row from another tenant appearing in a view is a security_invoker gap. Then run the same test with the session context unset: the result must be no rows or an error, never all rows. Then test a reused connection: through the application's real pool (and PgBouncer if used), on one connection, begin a transaction, set the tenant to A, query, and commit. Then begin a new transaction on the same connection that sets no tenant, and query. The result must be no rows or an error, never tenant A's rows. Repeat with the tenant set by the application's real code path, so a plain SET or set_config(..., false) is caught.


## Schema design

- Do not use an enum for values that arrive from outside your control, such as a payment provider's status codes, because a new value from the provider becomes a failed insert instead of a new row. Do not use a text column with a CHECK constraint listing the values when the list is long, because the constraint text becomes the list and editing it is a migration anyway.


## Schema design

- Know the sharp edges before you choose an enum. ALTER TYPE ... ADD VALUE can run inside a transaction block, but per the PostgreSQL docs the new value cannot be used until that transaction commits, so add the value in one migration and use it in a later one. ALTER TYPE ... RENAME VALUE renames a value in place and keeps its sort position. Removing a value is not supported and needs a migration that rewrites the column. An enum value is ordered by declaration order, not alphabetically, so inserting a value in the middle later does not reorder existing values.


## Schema design

- Use a column when the field is filtered, joined, sorted, aggregated, constrained, or needed by reporting, because a column gets a B-tree index, a CHECK constraint, a NOT NULL, and a type the planner understands. Use JSONB when the shape varies per row, the fields are rarely filtered, the data is opaque to the database and only read back whole, or the schema is genuinely unknowable in advance, such as a third-party webhook payload you store for audit.


## Schema design

- Do not store a field in JSONB because you are unsure whether it deserves a column. Unsure fields that later need filtering become a migration under load, and a JSONB query that scans documents is a sequential scan with extra steps. Do not store money, dates, or identifiers in JSONB, because the database cannot type-check them there, and a string where a number belongs becomes a runtime error in a query, not a rejected write.


## Schema design

- The name misleads: timestamptz does not store a time zone. Per the PostgreSQL docs, an input value is converted to UTC and stored that way, and the original zone is not retained; on output the stored instant is converted back to the session TimeZone. Plain timestamp stores exactly the digits you gave it and nothing else, and the docs say Postgres will silently ignore any time zone indication in its input.


## Migrations

- Expand and contract is the only safe shape for a schema change on a live database. Expand: add the new column, table, or index without removing or changing anything old, in a backward-compatible way. Deploy the code that writes both the old and the new shape and reads the new one with a fallback. Contract: once every writer and reader is on the new shape, remove the old column, table, or index in a later deploy. The pattern is described in the pganalyze engineering blog on zero-downtime migrations, and it is the shape every check in this section assumes.


## Migrations

- A backward-compatible migration is one the old code can run against and the new code can run against, in either order. Add a column as nullable, or with a default, never as NOT NULL without a default, because the old code does not know the column exists and cannot fill it. Add a table without requiring it. Add an index concurrently. Rename by adding the new name, copying, switching readers, then dropping the old name.


## Migrations

- A destructive change never ships in the same deploy as the code that needs it. Dropping a column the old code still reads breaks the old code the moment the migration runs, and during a rolling deploy the old code is still serving traffic. The drop goes in a later deploy, after the old code is gone, and only after you have confirmed nothing reads the column any more.


## Migrations

- Run each migration in its own transaction when the statements allow it, so a failure rolls the whole migration back instead of leaving half a schema. Know the exceptions: CREATE INDEX CONCURRENTLY cannot run inside a transaction block, per the PostgreSQL docs, so a migration containing it must run outside a transaction, or the statement goes into its own migration. ALTER TYPE ... ADD VALUE can run inside one, but the new value cannot be used until the transaction commits, so add the value in one migration and use it in a later one.


## Migrations

- Do not run a migration that rewrites a table without knowing the table size and the lock it takes. ALTER TABLE ... ALTER COLUMN ... TYPE takes an ACCESS EXCLUSIVE lock, which blocks every read and write until it finishes, and per the PostgreSQL docs it normally rewrites the whole table and its indexes. The docs give one exception: if the USING clause leaves the contents unchanged and the old type is binary coercible to the new one (for example varchar to text), the table is not rewritten. Indexes are still rebuilt unless Postgres can verify they would be logically equivalent, and a collation change always forces an index rebuild. Check which case you are in before choosing between a direct ALTER and expand and contract. Adding a column with a non-volatile default does not rewrite the table since PostgreSQL 11, per the PostgreSQL 11 release notes, which is the one case where a fast default is safe. Adding a foreign key validates every existing row under a lock unless you add it as NOT VALID and validate it separately afterwards.


## Migrations

- Numbers, from the PostgreSQL docs: a standard CREATE INDEX takes a single table scan under a write-blocking lock; CREATE INDEX CONCURRENTLY takes two scans, no write lock, requires more total work and takes significantly longer, and only one concurrent index build can run on a table at a time. A failed concurrent build leaves the index marked INVALID. Adding a column with a non-volatile default has required no table rewrite since PostgreSQL 11.


## Transactions and isolation levels

- Use read committed by default, repeatable read for a consistent multi-statement view, and serializable only for invariants that span rows. Retry a 40001 serialization failure by rerunning the whole transaction from BEGIN, with backoff and a bound, and set idle_in_transaction_session_timeout, lock_timeout and statement_timeout so a stuck transaction fails.


## Row-level security and tenant isolation

- Superusers and roles with BYPASSRLS always bypass row-level security, and table owners bypass it too unless the table has ALTER TABLE ... FORCE ROW LEVEL SECURITY, per the PostgreSQL docs. So the application must connect as a role that is not a superuser, has no BYPASSRLS and does not own the table, or the table must have FORCE ROW LEVEL SECURITY.


## Row-level security and tenant isolation

- The rule from rag-quality applies here without exception: a tenant filter is unconditional and never traded for recall or performance. A query that drops the tenant filter to go faster is a query that leaks. Test isolation with attack tests that try to cross tenants, the same way rag-quality tests retrieval isolation, and keep them in the test suite.


## Executable standard

- What the script cannot check, and you must: whether a DROP COLUMN was genuinely preceded by a deprecation, whether an index is the right index rather than merely a concurrent one, whether a migration was tested against production-sized data, whether a rollback was tested, and whether the deploy order matches expand and contract. A passing run means only that the implemented checks passed.


## Start from the queries, not the tables

- List the queries before you draw the tables. For each one write down what it filters on, what it joins, what it sorts by, how often it runs, and how stale its answer may be. The filter columns decide the indexes, the join columns decide the keys, and the staleness decides whether a cache or a materialised view is even allowed.


## Schema design

- Normalisation means each fact lives in exactly one place: one row for a customer, one row for an order, a foreign key from order to customer. Third normal form, the usual target, means every non-key column depends on the key, the whole key, and nothing but the key, so an update to a fact touches one row and cannot leave two copies disagreeing.


## Schema design

- Use normalisation when the data is written in more than one place, when correctness matters more than read speed, when the same fact is updated independently of the rows that reference it, and when you cannot name every read pattern in advance. Money, inventory, permissions and anything audited belong normalised.


## Schema design

- Denormalise when a read pattern is measured slow, the join is the proven bottleneck, the duplicated data changes rarely or is derived from a single writer, and you have a written invalidation rule for the copy. A duplicated column without an invalidation rule is not a design, it is a future inconsistency.


## Schema design

- Do not denormalise because a query looks complicated, because a join feels slow without a measurement, or because an ORM makes joins awkward. A join on indexed foreign keys over cached pages is cheap; the cost you feel is usually a missing index, not the join. Read the EXPLAIN output before you copy a column.


## Schema design

- The database is the last line of defence for your data, because it is the only layer every writer passes through. Application code can be bypassed by a migration, a backfill script, a second service, or a manual fix at 2am. A constraint cannot be bypassed without dropping it, which leaves a trace.


## Schema design

- Put a foreign key on every reference, with an explicit ON DELETE rule you chose, not the default. The default is NO ACTION, which blocks the delete; CASCADE deletes the children silently; SET NULL leaves orphans that your code must handle. Choose per relationship and write the reason in a comment.


## Schema design

- Put a UNIQUE constraint on every value that must be unique, including the natural key alongside a surrogate primary key. An email address that must be unique needs a unique index, not a check in application code, because two concurrent requests can both pass the application check and both insert.


## Schema design

- Put a CHECK constraint on every invariant the data must always satisfy, such as a price that cannot be negative, an end date that cannot precede a start date, or a status that must come from a fixed set. A CHECK constraint is enforced for every writer, including the one you have not written yet.


## Schema design

- Use DEFERRABLE constraints only when a single statement cannot satisfy the constraint mid-transaction, such as a circular reference or a reordering, and document why. A deferred constraint that is never checked until commit hides the error further from the cause.


## Schema design

- Do not rely on application code alone for uniqueness, referential integrity, or range checks. Do not add a constraint you cannot explain, because a constraint that blocks a legitimate write at 2am is an incident, and the person on call needs to know whether it is protecting data or blocking business.


## Schema design

- Use a lookup table when the set changes at runtime, when values carry extra data such as a display name, a sort order, an active flag, or a translation, when users or admins must add values without a deploy, or when you need to count or report over the set. A lookup table is data; an enum is schema.


## Schema design

- Store every moment something happened as timestamptz, timestamp with time zone. Store a wall-clock reading that must mean the same thing in every zone, such as a daily alarm time or a future appointment entered as local time, as plain timestamp. Those are the only two cases, and the first one is nearly all of your columns.


## Schema design

- Both types take 8 bytes and have microsecond resolution, per the PostgreSQL docs, so the correct type costs nothing in space. The PostgreSQL wiki page called Don't Do This lists using timestamp without time zone alongside its advice against char(n) and money: it is a known trap, not a style choice.


## Schema design

- Set the session TimeZone explicitly in the application, and store and compare in UTC. A server whose TimeZone changes shifts every plain timestamp comparison and every timestamptz display, and the rows written before and after the change sit on different baselines.


## Schema design

- Know that now() returns the start of the current transaction, per the PostgreSQL docs, so every call to now() inside one transaction returns the same instant. Use clock_timestamp() only when you genuinely need the wall-clock time at the moment of the call, such as measuring elapsed time inside a long transaction.


## Schema design

- Do not store dates as text, do not store epoch seconds in an integer column when a timestamptz column does the job, and do not let the application format a timestamp into a string before storing it, because the string carries no type and the next reader must guess the zone.


## Migrations

- The trade-off is deploy count for safety. Expand and contract takes two or three deploys where a single destructive migration takes one, and it leaves dead columns sitting in the schema between deploys. The single deploy is faster until it takes the site down, and then it is the most expensive deploy you have ever shipped.


## Migrations

- Make every migration re-runnable or make the runner record applied migrations and never re-run them. A migration that creates a table without IF NOT EXISTS and is retried after a partial failure errors on the second run, and the operator must then decide by hand what already applied.


## Migrations

- Keep migrations small and single-purpose. One migration, one change, so a failure names the change that failed and a rollback removes exactly that change. A migration that adds three tables, two indexes and a column rename is five migrations hiding in one file.


## Query tuning with EXPLAIN

- Run EXPLAIN (ANALYZE, BUFFERS) on a copy of production data and read it bottom up: a large gap between estimated and actual rows means stale statistics, so fix those before you add an index or force a plan. Find the costly queries with pg_stat_statements and the unused indexes with pg_stat_user_indexes.


## Connection pooling

- Size the pool from the database's cores, divided across application instances, and add a server-side pooler instead of raising max_connections. PgBouncer modes: session keeps every session feature, transaction multiplexes but breaks SET, LISTEN, temporary tables and advisory locks, and statement allows autocommit only.


## When to denormalise

- Denormalise only for a measured slow read, and give every copy a written invalidation rule: the event, the refresh and the staleness. Use materialised views, refreshed concurrently, and trigger-maintained counter caches that are recomputed on a schedule to catch drift.


## Row-level security and tenant isolation

- Row-level security is a policy on a table that filters rows by the current session's context, such as a tenant id set at the start of the request. Use it when several tenants share one table and a query must never return another tenant's rows, even if the application forgets the filter.


## Row-level security and tenant isolation

- A view over a row-level security table runs as the view owner unless it is created with security_invoker set to true, per the PostgreSQL docs. A view without security_invoker can expose rows the querying user must never see, because the policy is evaluated as the owner. The vibecode-security skill covers auditing for this.


## Row-level security and tenant isolation

- Do not use row-level security as a substitute for a tenant column and a filter in the application. The policy is a safety net for a forgotten filter, not the filter itself. An application that relies on the policy alone cannot see the filter in its queries, cannot test it in isolation, and cannot explain a missing row without reading the policy.

