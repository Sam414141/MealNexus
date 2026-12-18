# Threat model

Assets include source integrity, GitHub identity, PostgreSQL credentials, schema history and future customer records. The current client uses placeholders. The boundaries are browser to API, API to PostgreSQL, agent to host tools, developer to GitHub and package registry to build process.

| Actor and path | Possible impact | Control and residual risk |
| --- | --- | --- |
| A contributor embeds instructions in issue text, design material or tool output | Agent discloses source or invokes privileged tools | Bind work to the human request, constrain connector scopes and inspect write payloads. Authorized tools can still be misused. |
| Local process reads dotenv, SSH keys, dumps or logs | Credential leakage and data exfiltration | Isolate credentials with OS permissions and restrict egress. Git ignore rules and scanners cannot protect a compromised host. |
| Dependency publisher or compromised registry supplies install code | Build compromise or privilege escalation | Review provenance, lockfile and scripts, use an unprivileged clean build. Python resolution can drift and unknown advisories remain. |
| Browser user calls future protected API directly | Unauthorized access to other customers' records | Require server-side authorization and negative integration tests before exposing records. Current routing supplies no authorization. |
| Mistaken operator or automation alters schema, repository or infrastructure | Data loss or unreviewed deployment | Separate roles, approvals, protected branches and restore drills. Remote controls and a production recovery owner still need configuration. |

Revisit when adding identity, payments, delivery data, uploads, integrations or deployment. Record the changed boundary and responsible human in the PR.
