# incident-response — Worked Checks and Failure Modes

## Declare early, and set severity by user impact

- Failure modes, and what on-call sees: severity negotiated mid-incident is the team arguing about SEV-2 versus SEV-3 while users are locked out, so nothing gets paged and nothing gets communicated. Severity set from effort is a hard bug called SEV-1 because it is hard to fix, which pages executives for a minor issue and trains everyone to ignore the next SEV-1. Severity never revisited is a SEV-1 that was really a SEV-3, still holding a war room open three hours later while the team burns out.

## Declare early, and set severity by user impact

- Worked check: open your last five incidents in your incident tracker or issue tracker, and re-grade each one against the ladder above using only the user impact recorded at the time. If two of the five change level, your definitions are being applied by feel, not by impact. Rewrite the level definitions with your own product's core paths named, for example login, checkout, and the main API, and the user percentage that separates each level, then pin that page where the on-call engineer can reach it in one click during a page.

## Assign roles, and keep them separate

- Failure modes, and what on-call sees: the commander debugging is the incident channel going silent for twenty minutes while the commander reads logs, and everyone else waiting for direction that never comes. The shadow operator is an engineer making production changes without telling the operations lead, so the timeline records a fix that nobody can explain and a second fix that conflicts with the first. The missing handoff is a commander going to sleep and a new shift discovering hours later that nobody is in charge.

## Assign roles, and keep them separate

- Worked check: open your on-call rotation in your paging tool, PagerDuty or Opsgenie or whatever you use, and confirm it names a primary on-call, a secondary, and a designated incident commander for this week, not just one person. Then open your last SEV-1 or SEV-2 incident document and check that it names a commander, an operations lead, and a communications lead as three different people. If the same name holds all three roles, the roles were not actually split, and the next incident needs a second person paged at declaration time, not an hour in.

## Communicate, and never go silent

- Failure modes, and what on-call sees: the silent incident is a status page that still says "All systems operational" an hour into a SEV-1, while support tickets pile up and executives learn about it from a customer. The speculative update is a status page that names a cause that turns out to be wrong, so the correction becomes a second incident in the press. The two-stories incident is an internal channel saying "database failover failed" and a status page saying "brief network blip," and an engineer pasting the internal message publicly.

## Communicate, and never go silent

- Worked check: open your status page admin console and your last SEV-1 or SEV-2 status page history, and measure the gap between the first alert time in your monitoring tool and the first public status update. If the gap is more than 30 minutes, which is an illustrative threshold, set your own, your declaration-to-status-page path is too slow: pre-write the "investigating" template, give the communications lead standing permission to post it without waiting for the commander to finish triage, and re-run this check after the next incident.


## Declare early, and set severity by user impact

- Declare an incident when any of these is true, from the Google SRE Book chapter on managing incidents, read directly: you need a second team to fix the problem, the outage is visible to customers, or the issue is unsolved after an hour of concentrated analysis. Declare early and downgrade freely: the SRE Book says it is better to declare early and close the incident as a false alarm than to spin up the incident framework hours into a worsening problem.


## Declare early, and set severity by user impact

- When you cannot tell which level applies, declare the higher one. PagerDuty's rule, read directly from their page, is that if you are unsure which level an incident is, treat it as the higher one, because over-responding and downgrading later is cheap and under-responding is not. Record the initial severity and the reason in the incident document, and review the classification in the postmortem.


## Declare early, and set severity by user impact

- Severity is not priority. PagerDuty's page makes the distinction explicitly: severity is the technical measure of impact on the system, priority is the business assessment of how quickly it needs fixing. A critical database crash in a development environment is high severity and low priority. Keep both fields, or severity starts carrying priority's job and inflates.


## Declare early, and set severity by user impact

- Numbers, from PagerDuty's severity page, read directly: PagerDuty claims that properly classifying incidents can improve resolution times by as much as 40 percent. That is PagerDuty's own claim on their page, not a measured result from this skill's research, so treat it as a vendor claim, not a fact. Their worked example of a specific definition is a SEV-1 where login and shopping cart services are unavailable for more than 50 percent of users, preventing all transactions, with an estimated revenue loss of over 100,000 dollars per hour. That example is illustrative, a template for writing your own definitions, not a threshold you must copy.


## Assign roles, and keep them separate

- Use the Incident Command System roles from the Google SRE Book chapter on managing incidents, read directly. Google adapted the system from emergency response, and the SRE Book is explicit about that lineage. The four roles are incident commander, operations lead, communications lead, and planning lead. Add a scribe when the incident is large enough that the commander cannot both coordinate and record.


## Assign roles, and keep them separate

- The incident commander holds the high-level state about the incident, structures the response, assigns responsibilities by need and priority, removes roadblocks that stop operations working, and makes the decision when consensus stalls. The commander holds every role that has not been delegated yet, so in the first minutes the commander is also operations and communications, until those roles are handed out.


## Assign roles, and keep them separate

- The incident commander does not debug. This is the single most important rule in this skill. The moment the coordinator dives into a terminal, nobody is tracking the overall state, delegating tasks, or deciding when to escalate. PagerDuty's incident response guide states the same rule, as reported in secondary summaries of that guide rather than read in the original: delegate all repair actions, the incident commander is not a resolver. If the commander is the only person who can fix the problem, the commander hands command to someone else first, then takes the operations role.


## Assign roles, and keep them separate

- The operations lead works with the commander to respond by applying operational tools to the problem. The operations team is the only group modifying the system during an incident, per the SRE Book, read directly. Nobody else deploys, changes config, restarts a service, or runs a query against production without the operations lead knowing. One uncoordinated change during an incident is how the SRE Book's unmanaged incident ends: a well-meaning engineer deploys a fix to production mid-incident and the remaining servers die within seconds.


## Assign roles, and keep them separate

- The communications lead is the public face of the response. Their duties include issuing periodic updates to the incident team and stakeholders, and may extend to keeping the incident document accurate and up to date, per the SRE Book. The communications lead writes the updates, the commander approves external messages before they go out, and responders are shielded from stakeholder questions so they can work.


## Assign roles, and keep them separate

- The planning lead supports operations on longer-term issues: filing bugs, arranging handoffs, ordering food, and tracking how the system has diverged from normal so it can be reverted once the incident is resolved, per the SRE Book. On a small team this role is often folded into the commander, and that is fine, as long as someone is tracking what changed.


## Assign roles, and keep them separate

- The commander does not need to be the most senior engineer or the best debugger. The commander needs to keep the picture straight, make decisions, and keep people coordinated. Rotate the role across incidents so more than one person can hold it, and let people practice the other roles too: the SRE Book closes its chapter by advising teams to change roles around, so every member gains familiarity with each one.


## Assign roles, and keep them separate

- Hand off command explicitly, never by drift. The SRE Book's handoff rule, read directly, is that the outgoing commander briefs the incoming commander fully, by phone or video if remote, then says out loud, "You are now the incident commander, okay?", and does not leave until receiving a firm acknowledgment. Then the handoff is communicated to everyone working on the incident, so it is clear at all times who is leading. A commander who silently leaves a channel has not handed off anything.


## Assign roles, and keep them separate

- Numbers: no sourced headcount rule exists in the primary sources read, so this is a team-policy judgement, not a sourced number. One commander, one operations lead, and one communications lead is the minimum full structure for a SEV-1, and a scribe is added when the incident lasts long enough that the commander cannot record and coordinate at once. Do not present a larger roster as a requirement: a five-person team runs a SEV-1 with three people in roles and two as responders.


## Communicate, and never go silent

- Open one incident channel and one live incident document at declaration, and keep every update in them. The SRE Book calls the live incident document the commander's most important responsibility, and says it should be editable by several people concurrently, with the most important information at the top. Side conversations in direct messages are where timeline facts go to die: if it is not in the channel or the document, it did not happen.


## Communicate, and never go silent

- Post the first update fast, even when you know almost nothing. An uncertain update beats silence: "We are investigating elevated checkout errors affecting some users. Next update in 30 minutes." Silence is read as nobody knowing, nobody caring, or both, and support and executives will fill the silence by interrupting the responders, which is exactly what the communications lead exists to prevent.


## Communicate, and never go silent

- Every update answers four questions: what is broken, who is affected, what you are doing about it, and when the next update comes. Never include a cause you have not confirmed, never name an individual as the cause, and never give an ETA you cannot keep. "We are rolling back the last deploy and expect checkout to recover within 15 minutes" is a claim about an action and its expected effect; "we expect full resolution by 4 p.m." is a promise about an unknown.


## Communicate, and never go silent

- Status-page wording stays in plain language, no jargon, no internal service names, no blame. Write "Checkout is unavailable for some customers" rather than "the payments service is returning 500s on the charge endpoint." Say what users can and cannot do right now, and say what the workaround is if one exists. Update the status page when the state changes, investigating, identified, monitoring, resolved, and at every promised time even if the news is that nothing has changed: "No change since the last update, investigation continues, next update in 30 minutes."


## Communicate, and never go silent

- Internal updates are more detailed than external ones, and the two never contradict each other. Internal updates name the suspected system, the mitigation being tried, and the confidence level. External updates name the user-visible symptom and the next update time. If the external update says "monitoring" while the internal channel says "still broken," someone will notice, and trust is harder to restore than the service.


## Communicate, and never go silent

- The communications lead drafts, the commander approves external messages before they go out, and support gets the same wording so every customer hears one story. The SRE Book's managed incident shows this working: the commander sends the first email to a prearranged list, follows up as alerts fire, and asks an external communications representative to start drafting user messaging while the technical work continues.


## Communicate, and never go silent

- Use this cadence as an illustrative starting point, and set your own numbers in writing before the next incident. Internal incident-channel updates every 15 minutes for a SEV-1 and every 30 minutes for a SEV-2. External status-page updates every 30 minutes for a SEV-1 and every hour for a SEV-2, and immediately on any state change. PagerDuty's published practice, as reported in a secondary summary of their incident response docs rather than read in the original, is a first public notice within 5 minutes and updates at least every 20 minutes for the first two hours, so treat those two figures as second-hand, not verified here.


## Communicate, and never go silent

- Numbers: the cadence figures in this section are illustrative team policy, not sourced numbers, except for the PagerDuty figures flagged above as second-hand. No primary source read for this skill prescribes a universal update interval, because the right interval depends on severity and audience, so write yours down and test it in a drill rather than copying a vendor's number.

