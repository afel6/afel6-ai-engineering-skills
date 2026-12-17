# Manual egress and credential review

This bundle contains no egress scanner. Review source, configuration, dependency metadata and runtime behavior manually; a text search alone cannot prove that a call is guarded or that data stays local.

## Review outbound paths

- Inventory network clients, model SDKs, telemetry, package registries, update mechanisms, subprocesses and helper functions that can make outbound requests. Include calls hidden behind wrappers and values assembled dynamically.
- For each destination, determine whether it is a local service or an external host. Check configured base URLs and default endpoints of SDKs that do not require an explicit URL.
- In `STRICT`, confirm there is no hosted request path or hosted credential in the shipped configuration. In `LOCAL-FIRST`, confirm hosted fallback is disabled by default, requires both deployment-level enablement and per-request authorization, and logs each authorized fallback.
- Inspect every call site of a helper that can contact a host. Verify the authorization check encloses the request itself; a flag mentioned elsewhere, an early return, or a comment is not a guard. Confirm the deployment setting cannot override missing per-request consent.
- Treat URLs in source strings, configuration and lockfiles as leads for review, not proof of a runtime request. Conversely, dynamically constructed URLs or SDK defaults may hide a destination from simple text searches.

## Review credentials and dependencies

- Search source and configuration for hardcoded API keys, passwords, private keys, authorization headers and tokens, including values assigned to environment variables in code. Keep credentials in a secret store or environment supplied at deployment, not in source.
- Distinguish dummy values used only by local services from real credentials, and confirm examples and tests cannot be mistaken for production secrets.
- Review lockfiles and package sources because installing dependencies may contact external registries. Use an approved local mirror or verified offline cache where required, and pin versions and checksums for offline deployments.
- Review generated, vendored and ignored directories separately; their omission from a source review does not prove they are safe or absent from the shipped image.

## Prove runtime behavior

- Test the network-off behavior against the full evaluation set. In `STRICT`, every expected local path should work without an external connection. In `LOCAL-FIRST`, unavailable fallback must follow the documented refusal, local-only or queue behavior.
- Exercise all four combinations of deployment enablement and per-request consent. Only both enabled and consented may use hosted fallback; the other three must remain local.
- Inspect egress logs after the test and confirm no unexpected requests occurred. Repeat after dependency updates and before release.
- Record the deployment profile, expected and observed result for each combination, date, machine and tested commit in the release record.
