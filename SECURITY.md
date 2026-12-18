# Application security

Report a suspected issue privately to a verified project maintainer. Provide affected revision, component and sanitized impact. Follow [incident response](INCIDENT_RESPONSE.md) for active exposure.

| Surface | Review requirement |
| --- | --- |
| Secrets and network | Keep private configuration on the host. Restrict developer services to loopback. Use TLS, explicit origins and environment-specific credentials before any shared deployment. Treat every Vite-exposed variable as public. |
| Identity and API | Customer routes are placeholders. Before adding protected data, authenticate on the server and authorize role and resource ownership on each operation. Validate request shapes, lengths and bounds. Limit costly requests and return generic errors. CORS permits browser origins and supplies no identity guarantee. |
| Browser output | Render untrusted values as React text. Review any HTML injection sink, URL scheme or third-party script. For cookie-backed mutations require CSRF protection, appropriate SameSite settings and secure session cookies. |
| Database | Bind query values, allowlist dynamic identifiers and separate application, migration and administrator privileges. Keep database errors and credentials out of responses. See [database rules](DATABASE_RULES.md). |
| Future uploads and URL fetches | Bound file sizes, verify type and content, generate storage names, and isolate storage outside served or executable paths. For outbound fetches allowlist destinations, restrict egress and revalidate redirects and resolved addresses. |
| Operations | Review dependencies and install scripts. Limit production access to identified human operators. Monitor error and readiness rates and privileged actions when a deployment exists. Redact secrets and personal data from logs and alerts. |

Git ignores reduce accidental staging. Use OS permissions or a separate agent identity for private dotenv files, database dumps, certificate keys, credential stores and deployment credentials. Review [tool isolation](MCP_SECURITY.md), [dependencies](DEPENDENCY_POLICY.md) and [privacy](DATA_PRIVACY.md).
