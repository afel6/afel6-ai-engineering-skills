# Worked example

Example from one project; the figures are that project's, not targets.

## SovereignFin-3M

- A LangGraph supervisor routes each question to one of three engines: a RAG engine over SEC 10-K filings in Qdrant, a knowledge graph engine and an anomaly engine. It returns a cited answer with a chart when it fits.
- The supervisor is a state machine with named steps and named tools, not an open loop.
- It calls the three engines and nothing else. Each engine has a fixed contract for what it returns.
- Latency is p50 4172 ms and p95 7388 ms (own measurement), measured and published rather than assumed.

## AegisMed-4M

- It serves two clinics with tenant filtered retrieval, a guarded read only SQL runner and PII redaction.
- The SQL runner accepts one plain select over four clinical tables with a 100 row limit and a 5 second timeout, and refuses every other statement.
- 25 attack tests, ATK-01 to ATK-25, probe tenant isolation.
