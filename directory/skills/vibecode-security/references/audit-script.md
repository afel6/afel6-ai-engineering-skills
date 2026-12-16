# Manual source audit checklist

This bundle contains no executable audit script. These checks guide a manual review of application source, configuration, build artifacts and runtime behavior; simple pattern searches are useful, but they cannot prove that a code path is safe.

## Client storage and public configuration

- Check login and authorization code for tokens stored in `localStorage` or other browser-readable storage. Prefer secure, server-set cookies with `HttpOnly`, `Secure` and an appropriate `SameSite` policy, plus CSRF protection for state-changing requests.
- Inspect values exposed through public build prefixes such as `NEXT_PUBLIC_`, `VITE_`, `EXPO_PUBLIC_`, `REACT_APP_`, `NUXT_PUBLIC_` and `GATSBY_`. Never place a privileged secret in a client bundle.
- Search both source and built assets for credentials, including provider keys, database passwords, redacted credential values and connection strings. Environment access is safer than source literals but still needs least privilege and safe deployment.

## Queries, origins and network bindings

- Trace all SQL construction. Parameterize values, allowlist dynamic identifiers and review raw-query APIs such as `$queryRawUnsafe` or `Prisma.raw` with untrusted input.
- Inspect CORS behavior in the application, reverse proxy and gateway. Wildcard origins combined with credentials are unsafe; verify allowed origins at runtime rather than relying on a source pattern alone.
- Confirm development and local AI services bind to `127.0.0.1` unless remote access is required. If a service must bind to all interfaces, require an authenticated reverse proxy and test access from another device.
- Review URL construction, redirects and server-side fetches for SSRF. A static search may miss destinations assembled at runtime or hidden behind wrappers.

## Rendering, debug settings and passwords

- Review every HTML injection path, including `dangerouslySetInnerHTML`, `innerHTML`, framework equivalents and rendered Markdown. Confirm untrusted input is escaped or passed through a correctly configured sanitizer.
- Check that debug mode and interactive API documentation are disabled where they expose sensitive details in production.
- Do not use fast general-purpose hashes such as MD5 or SHA-1 for passwords. Use a password-specific scheme such as Argon2id, scrypt, bcrypt or PBKDF2 with suitable parameters.

## Cookies and session behavior

- Identify session cookies by their actual use, not only their names. Require `HttpOnly` and `Secure` for session credentials, and choose `SameSite` deliberately.
- Keep CSRF tokens readable only where the client needs them; they are not session credentials.
- Test logout and password-change behavior by replaying the old session against protected endpoints, including from a second device.

## Coverage and evidence

- Review the full application surface, including framework files and generated client assets. Source checks that only inspect selected extensions can miss configuration, templates, proxy rules or build output.
- Treat unreadable files, generated code and code paths hidden behind aliases, dynamic dispatch or helper functions as unresolved until reviewed.
- Record findings without copying secret values or sensitive source lines into logs, tickets or CI comments. A source audit does not rotate a secret or prove runtime access controls; verify those separately in staging.
