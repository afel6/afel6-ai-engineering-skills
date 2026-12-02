# Vibe Code Safety

Use this skill whenever you build, change, review or ship software with an AI coding assistant, in any project and any domain. It keeps secrets out of shipped code, keeps dev servers off the network, keeps dependencies patched on a schedule, and keeps access tied to one login per person. The secrets rules come from Ryan Naghib, and the network exposure and patch gap rules come from Matt Murphy.

## Keep secrets out of shipped code

- Never put an API key in frontend JavaScript, because anyone can open DevTools, read the Network tab and copy the key from an Authorization header.

- Never put an API key in a mobile app bundle, because a key inside a shipped .ipa file can be extracted from main.jsbundle.

- Never treat a .env file as hiding a key, because a .env file only keeps the key out of the repo and does nothing once the key ships in client code.

- Treat a leaked key as a bill you will pay, because anyone who finds the key can use it and the charges land on you.

- Keep every API key on your own server, and let the client call your server instead of calling the provider directly.

- Set a per-user limit on every proxied call, so one user cannot spend your whole quota.

- Run secret scanning on the repo, so a key that slips into a commit is caught before it spreads.

- Keep one list of every key and where it lives, and update the list whenever a key is added, moved or removed.

## Keep dev servers off the network

- Treat 0.0.0.0 as public, not as localhost, because 127.0.0.1 answers only your own machine while 0.0.0.0 answers on every network interface.

- Audit everything listening on your machine, and flag any AI server bound to 0.0.0.0.

- Bind a local AI server back to 127.0.0.1, using OLLAMA_HOST for Ollama, because the Ollama API has no login of its own.

- Never expose a dev server to the network by default, and check the bind address before sharing any local URL.

- Put a reverse proxy such as Nginx or Caddy in front of a server that other machines truly need, and make the proxy demand a key.

- Prove the exposure is closed from the outside, by testing from another device with a key and without a key.

## Patch dependencies on a schedule

- Keep a full inventory of every app, package, version, framework and MCP server in the project.

- Treat every security patch as a countdown, because a machine can read the patch and write the exploit from it.

- Set automated patch testing on a clock with deadlines, so patches are tested and applied instead of piling up.

- Let new releases age before installing them, unless a release carries a specific security fix.

- Never install a release in its first hour.

- Pin packages by hash, so a later download cannot silently change what you installed.

- Turn on alerts for outdated packages, and treat each alert as a task with a deadline.

## Protect the branch and the team

- Protect the main branch, so no one can push to it directly or bypass review.

- Give each teammate their own login, and never share one account between people.

- Give each person and each agent the least access they need to do their job, and nothing more.

- Remove access as soon as someone leaves.

## Available connectors

- Use `muse.connector_search` to find other connectors and `muse.skill_search` to find related skills.

- If nothing here fits, look on the web for a maintained API or MCP server and set it up with [Custom Connectors and MCPs](/opt/muse/skills/custom-connector-setup/SKILL.md), or build a custom connector.
