---
name: air-gapped-deployment
description: "Use when an AI system must run offline or local-first: STRICT vs LOCAL-FIRST profile, VRAM sizing, choosing a quantization by eval, offline model and package transfer with checksums, egress blocking and telemetry opt-outs, a network-off proof. Not for cloud model hosting or GPU serving tuning, and not for hosted-fallback cost routing (token-economics-and-caching)."
---

# Air-Gapped Deployment

This skill covers what must stay offline, how to size hardware, how to pick a quantized model, how to build the local stack, how to get models and updates in without a network, how to keep private data private, and how to maintain the system once it ships. Copy the method, not any example numbers. Read references/worked-example.md when you want a concrete case of a local-first system with a hosted fallback.

## Pick a profile before you build

- Name the deployment profile in the repo before you build anything, and build only to that profile. There are two profiles, and a system is one or the other, never both.
- STRICT means fully offline: no hosted model path exists in the code or the config, no hosted credentials exist anywhere in the config, and the network-off test must pass for every request. A STRICT system that calls a hosted API has failed, even if the call was convenient.
- LOCAL-FIRST means local by default with a hosted fallback: the fallback is off by default, turning it on needs an explicit opt-in flag or environment variable per deployment, and every fallback request is logged with the time, the user and the reason. A LOCAL-FIRST system whose fallback is on by default is misconfigured, not local-first.
- In the LOCAL-FIRST profile the two controls work together, not as alternatives: the deployment flag enables the possibility of a fallback, and each individual request still needs its own authorization — an explicit opt-in for that request. A request without its own opt-in never falls back, even when the deployment flag is on. When the two disagree, the request loses: the flag being on never overrides a missing per-request authorization, and a per-request opt-in never overrides a flag that is off.
- State the profile in the release notes, because a buyer who needs STRICT cannot accept a LOCAL-FIRST system, however good its latency looks.
- Fallback routing and cost rules belong to the token-economics-and-caching skill; this skill only decides whether a fallback may exist and how it is gated.

## Decide what must stay offline

- Draw the trust boundary before you choose any hardware or model.
- List every kind of data the system touches: documents, database rows, user questions, model weights, prompts, retrieved snippets, logs and caches.
- Mark each item as stays on the machine or may leave, and write the reason next to each mark.
- Treat prompts and logs as data, because a prompt can contain a document excerpt and a log can contain a full question.
- Name the one person who approves any exception to the boundary, and record every exception in writing.
- Decide what happens when the hosted fallback is unavailable: the system refuses, it answers from local retrieval only, or it queues the request.
- Write the boundary down in the repo, so a new team member can read it in one page.

## Size the hardware by measuring, not by guessing

- Estimate VRAM from the model size and the quantization level before you buy anything.
- Use this arithmetic as a starting estimate, not a promise: weights in gigabytes are roughly the parameter count in billions times the bytes per parameter, so an 8 billion parameter model at Q4 is about 4 to 5 gigabytes of weights, and the same model at Q8 is about 8 to 9 gigabytes.
- Add KV cache headroom on top of the weights, roughly 1 to 2 gigabytes for short conversations at 8 billion parameters, and more for long contexts or many parallel users.
- Add the memory the vector store, the database and the operating system need, and keep at least 20 percent of the GPU memory free as headroom.
- Label every sizing number as an estimate until you have measured it on your own hardware.
- Measure tokens per second on your own machine with your own prompts before you commit to a model or a machine.
- Run the measurement with the context length you will actually use, because a long context costs more memory and runs slower than a short one.
- Measure with the number of parallel users you expect, because one user at a time and ten users at a time are different machines.
- Accept CPU only when the model is small, the load is light and the latency target is loose, and measure it the same way before you decide.
- Require a GPU when the model is large, the load is heavy, or the latency target is tight, and say which of those three forced the decision.

## Pick a quantized model by measuring quality

- Understand what quantization does: it stores each weight in fewer bits, so the model file is smaller and runs faster, and each step down costs a little quality.
- Treat Q8 as close to the original model and Q4 as much smaller with a visible quality cost on hard questions.
- Never pick a quantization level by reputation alone.
- Build a small eval set from your own questions first, with expected answers and expected sources, following the evals-and-testing skill.
- Run the same eval set at Q8 and at Q4, and compare the scores side by side.
- Pick the smallest quantization that still passes your eval set, and record the scores that justified the pick.
- Re-run the eval set after every model swap, because a new model at the same size is a new model.
- Pin the exact model file and version you measured, and never let a silent update change it under you.

## Build the local stack

- Run the model with a local runtime such as Ollama, with no hosted model in the default path.
- Run retrieval against a local vector store such as Qdrant, on the same machine or on the same isolated network.
- Run structured data in a local PostgreSQL instance, with the same access rules as the hosted version would have.
- Keep every service on the isolated network, and list every service in one place with its port and its purpose.
- Block outbound network access at the firewall for the machine that holds the data, and do not rely on the application to police itself.
- Confirm the hosted fallback is off by default, and that turning it on needs an explicit action, not a missing setting. In the STRICT profile there is no fallback to turn on at all: confirm no hosted endpoint and no hosted credential exists anywhere in the config.
- Check the opt-in wrap with the egress scanner: it parses the repo and confirms every hosted call sits inside an if whose condition names the opt-in flag (finding AIR-05). The scanner recognises only these opt-in words, matched case-insensitively and also inside a longer name: USE_HOSTED, HOSTED_FALLBACK, ENABLE_HOSTED, ALLOW_HOSTED, FALLBACK_ENABLED, USE_REMOTE, ALLOW_REMOTE, ENABLE_CLOUD, USE_CLOUD, HOSTED_MODEL, ALLOW_HOSTED_FALLBACK. Name your flag with one of them, because a call guarded by any other name, such as LLM_FALLBACK_OPT_IN, still fails AIR-05. Run `python "${CLAUDE_SKILL_DIR}/scripts/airgap-check.py" <app dir> [--allow-host HOST] [--strict] [--json] [--no-evidence]`. Scripts need Python 3.10+ (`python` on Windows; use `python3` if `python` is missing). Read references/airgap-check.md when a finding surprises you or you need to know what the scanner cannot see.
- Exit code 2 means the scan gives no verdict, with or without `--strict`: the path holds no readable code or config file, or the scan could not read part of it (a file that is not UTF-8 text, a broken link, a link that leaves the folder). In the second case it still prints its findings for the files it read, then one line on stderr naming the paths. A link named like a vendored folder (node_modules, .venv, venv) and a virtualenv under another name such as env/ (a pyvenv.cfg beside bin or Scripts) are left out without counting as unreadable, and the report names each skipped virtualenv. Exit code 3 means the script itself crashed. Treat either result as not checked and report the error text.
- Keep the local mode working in CI, because a local mode that is only tested by hand will break silently.

## Prove nothing leaves the machine

- Run a network-off test: disconnect the machine and run the full eval set. In the STRICT profile, confirm every answer still arrives. In the LOCAL-FIRST profile, confirm the system does what the trust boundary says it does when the fallback is unavailable — refuse, answer from local retrieval only, or queue the request — and confirm it never reaches a hosted endpoint.
- Test all four combinations of the deployment flag and per-request consent at runtime, because the rule only holds if every combination behaves: flag on with consent given, flag on with consent absent, flag off with consent given, and flag off with consent absent. Only flag on with consent given may fall back to the hosted model; the other three must stay local — refuse, answer from local retrieval only, or queue — and the fallback log must show no request for them. Record the expected result for each combination before you run the test, and a pass needs all four, not just the one that falls back.
- Keep the four-combination results with the release record, beside the version and the checksum manifest, because the source scanner alone cannot establish the fallback behaviour — it can only show that no hosted path or credential exists in the files. The record must list all four combinations with the outcome observed for each, the date, and the machine it ran on, so a later reader can see the fallback was tested at runtime and not just assumed from a clean scan.
- Check the egress logs after the test, and confirm the only traffic is the traffic you expected, which should be none.
- Search the application logs for any outbound request, any API key in use, and any error that mentions a hosted endpoint.
- Run the same test after every dependency update, because a new library can add a call home.
- Write the test down as a repeatable script, and run it before every release.

## Call-home paths to close

- Hugging Face libraries: set `HF_HUB_OFFLINE=1`. It makes no HTTP calls to the Hub and uses only cached files, and a file missing from the cache raises an error, so a model loaded by hub name fails loudly instead of downloading. Offline mode also disables Hugging Face telemetry. `HF_HUB_DISABLE_TELEMETRY=1` disables telemetry of the Hugging Face libraries (transformers, datasets, gradio and others) on its own.
- vLLM collects usage stats by default. Disable them with `VLLM_NO_USAGE_STATS=1` or `DO_NOT_TRACK=1`, or by creating the file `~/.config/vllm/do_not_track`.
- Qdrant: the self-hosted open-source image collects anonymized usage statistics by default. Turn them off by setting the `QDRANT__TELEMETRY_DISABLED` environment variable to true, setting the config option `telemetry_disabled` to true, or passing the CLI option `--disable-telemetry`.
- Any other dependency: check its own docs for a telemetry switch. The network-off proof catches what you missed.

## Get models and updates in without a network

- Download models and packages on a connected machine that holds no private data.
- Verify the checksum of every file you download, and record the checksum next to the file.
- Transfer the verified files to the offline machine on removable media, and scan the media before you plug it in.
- Pin every version: the model file, the runtime, the vector store, the database and every library.
- Keep a manifest of what is installed on the offline machine, with a version and a checksum for each item.
- Update one thing at a time, and re-run the eval set after each update, so a regression has one suspect.
- Never fetch a model from an unverified link, and never skip the checksum because the download looked fine.
- Load a transferred model into Ollama offline: verify the GGUF file's checksum after transfer, write a Modelfile containing `FROM /path/to/file.gguf` (for a split GGUF keep the shard names and use `FROM /path/to/model-*.gguf`), then run `ollama create <name>` in the folder that holds the Modelfile.
- Ollama does not quantize GGUF models during import, so quantize before transfer, for example with llama.cpp's `llama-quantize`.

## Keep private data private

- Keep prompts, retrieved snippets, logs and caches on the offline disk, and encrypt the disk.
- Redact personal data from retrieved snippets before they reach the model, and test the redaction with examples that contain names, dates of birth and record numbers.
- Keep logs short: record the task, the model version and the latency, and never log a full question or a full answer by default.
- Treat a hosted fallback as a data export, because that is what it is.
- Allow a hosted fallback only as an explicit opt-in per request, never as a silent default — and only in the LOCAL-FIRST profile. The STRICT profile has no fallback. A fallback request carries one tenant's data only: a fallback for Tenant A sends Tenant A's snippets and Tenant A's tenant id, never Tenant B's invoice INV-2077 alongside Tenant A's INV-1042, and the fallback log records the tenant and the document ids, never the document text.
- Send only the question and the retrieved snippets to the fallback, never a raw document and never a database row.
- Log every fallback request with the time, the user and the reason, and review that log weekly.
- Follow the vibecode-security skill (its "Before you build" section) for secrets, network and dependency rules, and the agent-harness-safety skill for approval gates.

## Maintain the system after it ships

- Re-run the eval set after every model swap, every runtime update and every data refresh.
- Track latency p50 and p95 on the deployment machine, not on a developer machine.
- Report latency as measured numbers from your own deployment machine, not as targets copied from another system.
- Keep a short list of the worst recent failures with their questions, so the next review starts from real evidence.
- Review the fallback log weekly, and ask whether each fallback was really needed.
- Rotate credentials and review access every month, and remove access the day someone leaves.
- Run the pre-ship offline checklist below before every release.

## Check before you ship

- Confirm the trust boundary is written down and every exception is recorded.
- Confirm the network-off test passes at the head commit.
- Confirm the eval set passes at the quantization level you ship.
- Confirm every model, runtime and library version is pinned with a checksum.
- Confirm no secret, key or token is stored in the repo or in a client side file.
- Confirm the profile is named in the repo, the STRICT profile has no hosted path or credential anywhere, and the LOCAL-FIRST fallback is off by default and logged when used.
- Confirm the disk is encrypted and the logs contain no full questions or answers.
- Confirm the limits are stated in the release notes, including what is still unmeasured or not yet working.
