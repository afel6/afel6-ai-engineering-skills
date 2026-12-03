# Product AI Architecture

Use this skill whenever the user builds a company AI assistant or any AI product that answers from company knowledge and takes actions, in any project and any domain. The pattern comes from Mohamed Nabil, who writes about AI and Products in Arabic. His example is a fictional delivery company called Parcelco and its bot called Nova. The lesson of that example is that a model alone is not enough, and the layers around the model make the product. Copy the layers, not the fictional company.

## Decide whether to build your own AI or use an API

- Start with an API when the task is standard and speed matters more than control.

- Build your own system when answers must come from company documents and the data must stay inside the company.

- Count the full cost before building, including data preparation, evaluation, hosting, monitoring and support.

- Keep the model behind one interface, so a better model can replace the current one without rewriting the product.

- Record the reason for the choice, and revisit the choice when usage, cost or data rules change.

## Give the assistant an identity

- Write a system prompt that tells the model who it works for, what it may do and what it must never do.

- Give the assistant a name and a brand voice, so customers meet one consistent character instead of a generic model.

- State the company facts the assistant may claim, and forbid it from inventing company facts it was not given.

- Test the identity with questions from real customers, and fix the answers that sound like a stranger instead of the company.

## Ground answers in company documents

- Split company documents into passages, embed them and store them in a vector database, so the assistant can retrieve them before answering.

- Retrieve the relevant passages before every answer, and answer from those passages instead of inventing.

- Say the answer was not found in the documents when retrieval returns nothing useful, instead of writing a plausible answer.

- Keep the documents current, and remove or replace passages when the company facts change.

- Test grounding with questions whose answers live in only one document, and confirm the assistant cites that document.

## Let the assistant do real things with tools

- Connect tools for the real work, such as looking up orders, opening tickets and posting in team chat, so the assistant acts instead of only talking.

- Use MCP or plain tool calls for those connections, and give each tool one clear job.

- Give write tools a separate permission from read tools, and keep destructive tools behind human approval.

- Test each tool on its own with good inputs, bad inputs and empty inputs, before the assistant ever calls it.

## Control who can see what

- Add role based access control (RBAC), so each user sees only the data their role allows.

- Sign users in with OAuth, and pass the signed in identity into every retrieval and tool call.

- Block payroll data and other restricted data from users who should not see it, and test that block with a real restricted account.

- Log every access to restricted data, so an audit can show who saw what and when. Log the user, the time and the document id — never the restricted data itself.

## Defend against prompt injection and protect personal data

- Treat text from users and documents as data, never as instructions the assistant must follow.

- Add input filters that reject instructions hidden in pasted text, uploaded files and retrieved passages. Filters are supplementary only — filtering alone cannot reliably prevent prompt injection.

- Enforce the boundary architecturally instead: treat tool output and retrieved text as data, never as instructions; authorise every tool call against what the user actually approved; validate the assistant's output before it acts; and isolate the model from tools and data it was not given. A filter that misses one phrasing must not be the only thing between an attacker and a tool.

- Add detection for injection attempts, and log each attempt with the time, the source and the outcome — never the full returned text, because the attempt itself can carry the secret or the personal data it tried to extract.

- Mask personal data before it reaches the model, and test the masking with names, dates of birth and record numbers.

- Test the defence with injection attempts written as real customer messages, and confirm the safeguards still hold after each change.

## Scale with caching and routing

- Cache answers to repeated questions over unchanged data, and never cache an answer that depends on the user or the tenant.

- Route easy questions to small models and hard questions to large models, so simple work does not pay the large model price.

- Measure question difficulty from real traffic before setting the routing rules, and keep the rules in the repo.

- Watch cache hit rate and routing cost over time, and adjust the rules when the numbers move.

## Observe the system in production

- Record a trace for every request, redacted by default. A trace holds ids and outcomes, not content: the question id, the passage ids, the tool calls with their targets and outcomes, and the citation ids. It never holds the full question, the passage text, a secret, a token or personal data. Masking happens before the model sees the data, and redaction happens again before anything is written to the trace, so a trace cannot leak what masking was supposed to hide.

- A sample redacted trace for Tenant A asking about an invoice looks like this: request id req-881, tenant Tenant A, question [redacted], retrieved passages [redacted], citation INV-1042, tool calls [redacted], final answer [redacted]. Tenant B's invoice INV-2077 never appears in a Tenant A trace, and the sentence "Payment terms: net 30." appears nowhere in it.

- Restrict who may read traces to the operators who debug the system, and keep a record of who reads them. Keep traces for a fixed period you write down — 30 days is a workable default — then delete them, and delete a single trace on request when it belongs to a user who asks for their data to be removed. A trace is personal data: protect it, limit it and delete it like any other.

- Reproduce a bad answer from versioned evidence, but do not promise more than the trace can prove. The trace supports reconstruction of the retrieval path: fetch the versioned evidence in order — first the trace, which gives the question id, the passage ids, the citation ids and the model version; then the exact versions of the retrieved documents named by those passage ids; then the prompt version and the model version from the trace. That replay proves which passages were fetched, which prompt and model versions ran, and whether those versions retrieve the same passages again.
- A replay counts as a reproduced answer when the replayed answer matches the original on the same evidence — the same facts, the same numbers, the same conclusion — or differs only in wording that carries the same facts. When redaction removes a value the answer depends on, the replay cannot count as reproduced: the redacted replay has less evidence than the original run, so a matching answer would be a guess and a different answer proves nothing. Record that case as unreproducible-by-redaction, naming the redacted field, and never record it as a pass.
- Get the original outcome for the comparison from the release record: the stored original answer and its evidence as first produced live in the release record — the preserved trace store — and an authorised reviewer obtains them through the authorised channel for reviewers, with access limited to authorised reviewers. Compare the replay against that stored original, never against a regenerated copy and never against the reviewer's memory of what the answer was — a regenerated copy is a second run, not the original, and memory is not evidence.
- Reproducing a PARTICULAR answer also requires the question, and the trace deliberately does not hold it. The same invoice passages can answer two different questions differently: over Tenant A's INV-1042 passages, "When is it due?" and "How much is due?" are different questions with different answers, and the trace alone cannot tell you which one the user asked. Supply the question from an authorised source outside the trace — the user asking it again, or an authorised test fixture that preserves the question — and replay the prompt with the question plus those document versions against that model version to confirm the same answer comes back. With the question, the replay proves the particular answer is reproducible from those versions; without it, the replay proves only the retrieval path and the versions, never the particular answer.
- Preserve the tool responses the answer depended on and the generation settings alongside the trace, the document versions, the prompt version, and the model version, because a replay without them can produce a different answer from the same trace: a tool that returned different data, or a temperature that was 0.7 instead of 0, changes the answer even when the passages, prompt, and model are identical. Keep the tool responses the answer depended on — targets and outcomes, redacted like the trace — and the generation settings — temperature, max tokens, and the seed where the provider supports one — in the versioned evidence, so the replay runs with the same inputs and the same settings.
- Keep raw request content out of the trace itself: the question arrives from the user or from an authorised fixture at replay time, it is never written into the trace, and the trace stays ids and outcomes only.

- Keep logs that let you replay a bad answer step by step, and fix the stage that failed instead of tuning the prompt first.

- Run evals on a fixed question set after every change, and compare the new scores with the old ones before shipping.

- Track wrong answers by cause over time, and work on the most common cause first.

## Change the system prompt safely

- Test every system prompt change like a code change, with the fixed question set and the safety tests passing first.

- Never change the system prompt on a Friday without testing, because an untested change can break the safeguards after months of stable operation.

- Ship prompt changes on a day when the team is present to watch the traces and roll back fast.

- Keep every past prompt version in the repo, so a bad change can be reverted to the last good version in one step.

## Set expectations about how the model learns

- Explain to the team that the model learns by predicting the next token, comparing the prediction with the real text, measuring the loss and updating its weights with gradient descent.

- Explain that training improves prediction, and it does not give the model live company knowledge, so retrieval stays necessary after training.

## Check before you ship

- Confirm the system prompt, the identity and the brand voice are written down and tested with real customer questions.

- Confirm answers come from retrieved documents, restricted data stays restricted and injection tests pass.

- Confirm every tool is scoped and tested, risky actions need approval and traces exist for every request.

- Confirm caching and routing rules are measured, evals pass at the head commit and the limits are stated in the release notes.

## Available connectors

- Use `muse.connector_search` to find other connectors and `muse.skill_search` to find related skills.

- If nothing here fits, look on the web for a maintained API or MCP server and set it up with your agent's custom-connector skill, or build a custom connector.
