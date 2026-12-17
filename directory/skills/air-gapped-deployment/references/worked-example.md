# Example from one project

The example is a local-first financial-analysis engine. It runs a LangGraph supervisor that routes questions to retrieval over SEC 10-K filings in a local Qdrant vector store, a PostgreSQL anomaly engine, and a knowledge graph. Only the question plus the retrieved snippets leave the machine, and they go to a free hosted model API by default.

Its local Ollama mode exists but returned a 503 until it was configured, so local mode was a real design goal that was not yet working. Treat that as a warning: a local mode you have not run is a claim, not a feature. A local mode that is only tested by hand breaks silently, so keep it working in CI.

Label this example honestly: it is a local-first system with a hosted fallback, not an air-gapped deployment. Do not cite it as proof of an air-gapped setup. It uses the LOCAL-FIRST profile, but its fallback was on by default, which breaks the profile: the LOCAL-FIRST profile requires the fallback off by default and switched on only by an explicit opt-in. Fix the default before copying the example.

Measured latency on the deployment machine was p50 4172 ms and p95 7388 ms. That is a reporting example, not a target your system must hit.
