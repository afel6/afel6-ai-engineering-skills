---
name: incident-response
description: "Use when setting up or improving how a team runs incidents and on-call: severity ladder by user impact, commander/ops/comms roles and handoff, update cadence, one-action runbooks, blameless postmortems with owned actions, tabletop drills. Not for triage and status updates during a live outage (engineering:incident-response) or rollout plans (safe-deployment)."
---

# Incident Response

During a live outage, use engineering:incident-response for triage and status updates.

This skill designs and improves the incident process: severity, roles, communication, runbooks, postmortems and drills. It starts where alerting ends: the page has fired, now what do you do. For alerting, SLOs, error budgets and burn-rate alerts follow system-design-fundamentals, which also covers the four golden signals.

The lifecycle is detect, declare and triage, mobilize, mitigate, resolve, then learn. Detection is the alert or the user report. Declaration is a human saying out loud that this is an incident and giving it a severity. Mobilization is assigning roles and opening one channel. Mitigation stops the user impact. Resolution fixes the underlying cause. Learning is the postmortem. The order matters: mitigation comes before resolution, and communication runs through all of it, not at the end. An incident where everyone debugs at once, nobody communicates, and nobody writes anything down is not a faster incident. It is the unmanaged incident the Google SRE Book opens its managing-incidents chapter with, where well-meaning engineers make uncoordinated changes, leaders demand ETAs nobody can give, and the service dies completely.

This skill does not repeat the other skills. For the rollback itself, follow safe-deployment, which owns the rollback mechanics; here rollback is a mitigation decision, not a procedure. Before launch, an incident is survivable only with a tested rollback (safe-deployment), wired alerts (system-design-fundamentals), a runbook and a pre-written status page (the 'Check before you ship' list below); launch-security-checklist is the security go/no-go gate and only requires that a rollback is ready. For a failing AI agent, follow agent-production for failure tracing, budgets and handoff; during an incident the agent's trace log is one of your timeline sources, and the incident commander still coordinates while someone else reads it.

## Declare early, and set severity by user impact

- The decision this section answers is whether this event is an incident, and how bad it is. Answer it in the first minutes, not after an hour of quiet debugging.
- Declare an incident when any of these is true, from the Google SRE Book chapter on managing incidents, read directly: you need a second team to fix the problem, the outage is visible to customers, or the issue is unsolved after an hour of concentrated analysis. (Full detail in `references/worked-checks.md`.)
- The person who spots the problem declares it and holds command until a commander takes over. Do not wait for the most senior person or the on-call manager to declare it. Whoever declares first is the commander until the handoff, and the handoff is explicit, covered in the roles section below.
- Set severity from observed user impact, never from technical complexity, effort, or who caused it. A one-line config change that takes down checkout for everyone is a SEV-1. A deep database bug that affects one internal dashboard is not.
- Use this ladder, adapted from PagerDuty's five-level model, read directly from PagerDuty's severity classification page. PagerDuty uses five levels; a small team can merge SEV-4 and SEV-5 into one low level, and the definitions below keep PagerDuty's wording for the top levels.
- SEV-1, critical. A core path is unavailable for all or most users, or there is confirmed data loss, data corruption, or a security breach. Response: page the primary on-call, the incident commander and the communications lead immediately, at any hour. Notify executives. Update the public status page. A postmortem is required.
- SEV-2, major. A core path is unavailable for a subset of users, or a core function is significantly impaired for many users, with no full outage. Response: major incident response with an incident commander and a dedicated channel. Notify stakeholders and update the status page. A postmortem is required.
- SEV-3, minor. A limited degradation with a clear workaround, or a stability issue that needs the owning team now to prevent escalation. Response: a high-urgency page to the owning service team, no full incident command structure. A postmortem is optional, a short written note is enough.
- SEV-4, low. No customer-facing degradation, a bug with a workaround, or degraded performance on a non-critical feature. Response: a low-urgency page or a ticket for the owning team. No postmortem.
- SEV-5, cosmetic. No functional impact on any customer. Response: a ticket in the backlog. No page, no postmortem.
- SEV-1 and SEV-2 are major incidents. Atlassian's incident handbook draws the same line: its SEV-1 is a service down for all customers and its SEV-2 is a service down for a subset, both major incidents, while SEV-3 is not.
- When you cannot tell which level applies, declare the higher one. (Full detail in `references/worked-checks.md`.)
- Severity is not priority. (Full detail in `references/worked-checks.md`.)
- Re-evaluate severity as understanding changes, in both directions. A SEV-2 that turns out to affect all users becomes a SEV-1. A SEV-1 that turns out to be one broken feature for a few users becomes a SEV-2. Announce every change in the incident channel and on the status page, with the reason.
- Do not use severity as a punishment or a status symbol. If declaring a SEV-1 gets someone blamed, people will declare SEV-3s during SEV-1s, and you will learn about the real severity from your customers.
- The trade-off is over-response against under-response. Declaring early costs a few people an hour and a status page update. Declaring late costs users, trust, and the hours when a second team could already have been working.
- Numbers, from PagerDuty's severity page, read directly: PagerDuty claims that properly classifying incidents can improve resolution times by as much as 40 percent. (Full detail in `references/worked-checks.md`.)

## Assign roles, and keep them separate

- The decision this section answers is who does what during the incident. Answer it before anyone touches production, because an incident with no roles is five people debugging the same thing and nobody communicating.
- Use the Incident Command System roles from the Google SRE Book chapter on managing incidents, read directly. (Full detail in `references/worked-checks.md`.)
- The incident commander holds the high-level state about the incident, structures the response, assigns responsibilities by need and priority, removes roadblocks that stop operations working, and makes the decision when consensus stalls. (Full detail in `references/worked-checks.md`.)
- The incident commander does not debug. (Full detail in `references/worked-checks.md`.)
- The operations lead works with the commander to respond by applying operational tools to the problem. (Full detail in `references/worked-checks.md`.)
- The communications lead is the public face of the response. (Full detail in `references/worked-checks.md`.)
- The planning lead supports operations on longer-term issues: filing bugs, arranging handoffs, ordering food, and tracking how the system has diverged from normal so it can be reverted once the incident is resolved, per the SRE Book. (Full detail in `references/worked-checks.md`.)
- The scribe captures timeline events, decisions, and actions in the live incident document as they happen. Without a scribe, the timeline is reconstructed from memory later, and memory after the fact is unreliable, covered in the timeline section below.
- The commander does not need to be the most senior engineer or the best debugger. (Full detail in `references/worked-checks.md`.)
- Hand off command explicitly, never by drift. (Full detail in `references/worked-checks.md`.)
- Do not use the role structure for a SEV-4 or a SEV-5. One person fixes it and files a ticket. Do use it for every SEV-1 and SEV-2, even when the team is two people: one person commands and communicates, the other operates, and you swap if the operator is the only one who can fix it.
- The trade-off is coordination overhead against chaos. Roles cost a few minutes to assign and feel formal on a small team. Without them, five people duplicate each other's work, two people change the same system in opposite directions, and nobody tells the users anything.
- Numbers: no sourced headcount rule exists in the primary sources read, so this is a team-policy judgement, not a sourced number. (Full detail in `references/worked-checks.md`.)

## Communicate, and never go silent

- The decision this section answers is who gets told what, when, and in which channel. Answer it at declaration time, because the first question every stakeholder asks is not what broke, it is whether anyone knows and when they will hear more.
- Open one incident channel and one live incident document at declaration, and keep every update in them. (Full detail in `references/worked-checks.md`.)
- Tell internal stakeholders first, then users. Internal updates go to the incident channel and to a prearranged mailing list or stakeholder channel, so executives and support hear it from you, not from social media. External updates go to the status page and to support, never from an individual engineer's personal account.
- Post the first update fast, even when you know almost nothing. (Full detail in `references/worked-checks.md`.)
- Every update answers four questions: what is broken, who is affected, what you are doing about it, and when the next update comes. (Full detail in `references/worked-checks.md`.)
- Status-page wording stays in plain language, no jargon, no internal service names, no blame. (Full detail in `references/worked-checks.md`.)
- Internal updates are more detailed than external ones, and the two never contradict each other. (Full detail in `references/worked-checks.md`.)
- The communications lead drafts, the commander approves external messages before they go out, and support gets the same wording so every customer hears one story. (Full detail in `references/worked-checks.md`.)
- Use this cadence as an illustrative starting point, and set your own numbers in writing before the next incident. (Full detail in `references/worked-checks.md`.)
- Do not stop communicating when the service recovers. Post a monitoring update, then a resolved update with the duration and the affected scope, then a link to the postmortem when it is published. Users who never hear the resolution assume it is still broken.
- The trade-off is responder time against stakeholder trust. Every update costs the communications lead a few minutes. Every missing update costs the responders interruptions from people asking for an update, and costs the company trust it cannot buy back during the incident.
- Numbers: the cadence figures in this section are illustrative team policy, not sourced numbers, except for PagerDuty's first-notice and update-interval figures, which `references/worked-checks.md` gives and flags as second-hand.

## Write the runbook before the incident

- Write one runbook per known failure mode, from the last incident, with exactly one outcome per failure path, one owner and one last-tested date. Read references/runbooks.md when writing or reviewing a runbook.

## Triage, then stop the bleeding

- Stop the user impact first, understand the cause second: roll back the last change, shed load or disable the failing feature, fail over, or degrade gracefully, in that order of preference, and preserve the evidence while you mitigate. During a live outage use engineering:incident-response. Read references/triage.md when writing a runbook's mitigation steps or reviewing how an incident was triaged.

## Keep the timeline as it happens

- Record every action, decision and impact change in the live incident document as it happens, failed actions included, with a timestamp in one timezone (usually UTC) and a source on every row; never reconstruct it from memory. Read references/timeline.md when setting up the incident document or reviewing a postmortem timeline.

## After the incident, and practice

- Postmortem: write a blameless one for every SEV-1 and SEV-2, with owned, dated action items in the normal backlog. Read references/postmortem.md when writing or reviewing a postmortem.
- Error budget: after an incident, read the remaining budget; if it is spent, freeze changes except urgent fixes until it is earned back. Read references/error-budget-policy.md when deciding whether to freeze deploys after an incident.
- Drills: practise with a monthly tabletop and a quarterly game day, each with a written debrief. Read references/drills.md when planning a tabletop or game day.
- Lessons: public postmortems (GitHub 2018, Cloudflare 2019 and 2025) show small changes propagating fast with no check at the boundary. Read references/lessons-from-postmortems.md when looking for patterns to test in your own system.

## Check before you ship, and before the next incident

- Confirm the severity ladder is written down with your own product's core paths and user percentages named, and the on-call engineer can reach it in one click during a page.
- Confirm the on-call rotation names a primary, a secondary, and a designated incident commander, and that the last SEV-1 or SEV-2 split commander, operations lead, and communications lead across three different people.
- Confirm the status-page template is pre-written, the communications lead can post an investigating update without waiting for triage to finish, and the gap between the first alert and the first public update on the last incident was under 30 minutes, an illustrative threshold, set your own.
- Confirm every runbook names the alert, the confirming metric or log, one mitigation action per condition, who to page if it fails, and a last-tested date within the last three months, an illustrative interval, set your own.
- Confirm the incident document template exists, with UTC timestamps, a severity field, a roles field, and a timeline, and that the last postmortem timeline has a timestamp, a source, and a result on every action row.
- Confirm the postmortem triggers are written down, the last three postmortems have action items with owners, dates, and linked issues, and no action item is past its due date.
- Confirm the SLO dashboard shows the remaining error budget and the burn rate, and the postmortem states whether deploys freeze or continue, with the condition that ends the freeze.
- Confirm a tabletop exercise ran in the last month and a game day ran in the last quarter, each with a written debrief and one owned action item.

## What this skill does not cover

- Alerting design, SLOs, error budgets and burn-rate thresholds: system-design-fundamentals.
- Rollback mechanics, deploy strategy and staged rollouts: safe-deployment. This skill decides when to roll back, not how.
- Pre-launch security go/no-go gate: launch-security-checklist.
- Agent failure tracing, approval gates and token budgets: agent-production.
- Security incident response, legal notification and data-breach handling: follow your organisation's security process. A confirmed breach is a SEV-1 here for severity and communication.

## Worked checks and failure modes

- Read `references/worked-checks.md` for the detailed worked checks and on-call failure modes moved out of this file to keep context load under 5,000 tokens.
