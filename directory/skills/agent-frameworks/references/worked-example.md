# Worked example

Example from one project; the figures are that project's, not targets.

Two systems share one shape. SovereignFin-3M answers a financial analyst's question with a LangGraph supervisor that routes to three engines: a RAG engine over SEC 10-K filings in Qdrant, a knowledge graph engine and an anomaly engine. It returns a cited answer, with a chart when it fits. Retrieval scores Recall@5 0.911 with a ticker filter, and verify.py recomputes 72 committed claims with 72 of 72 passing (own measurement). AegisMed-4M serves two clinics with the same shape: a LangGraph supervisor, tenant filtered retrieval, a guarded read only SQL runner and PII redaction, and 25 attack tests named ATK-01 to ATK-25 that probe tenant isolation. Both picked LangGraph. Copy the decision, not the framework.

## Why both picked LangGraph

- Walk the decision questions over SovereignFin-3M. The tool set is fixed at three engines with known inputs. Code must decide the route, because the route is a rule about the question type, not a judgement call. A run is short, but the state must be visible and the answer traceable to its sources, with Recall@5 0.911 with a ticker filter and verify.py recomputing 72 of 72 committed claims (own measurement). That points at a graph, and the safety question is answered by code too: each engine has a fixed contract for what it returns.
- A CrewAI crew would have been the wrong pick for the same system: planning and delegation turns around a fixed three-engine router, non-deterministic output for a router that must be deterministic, and extra model calls on every question. Model-native tool calling would have been wrong for the same reason: the ticker filter and the engine choice would live in the model's judgement instead of in code, and a wrong tool choice would return an answer from the wrong engine with no trace of why.
- Walk the same questions over AegisMed-4M. The tool set is fixed, the route is a rule, and the safety logic must live in code: the tenant filter, the read-only SQL guard with its 100 row limit and 5 second timeout, and PII redaction before any cloud call. The 25 attack tests ATK-01 to ATK-25 exist because the isolation boundary is code, not a prompt. A model-native router could serve as the chat model inside a node, but it must never own the tenant filter, because a wrong tool choice there leaks another clinic's data.
- The lesson that generalises: pick the framework by the strictest requirement, not by the most exciting feature. For both systems the strictest requirement was determinism plus safety in code, and that alone rules out crews and model-native routing, whatever their other strengths are.

## Safety check in that project

Where the agent serves more than one tenant, the attack tests must pass. In AegisMed-4M that means ATK-01 to ATK-25.
