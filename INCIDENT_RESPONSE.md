# Incident response

Stop the affected operation, isolate its credentials or runner, and privately notify a verified maintainer. Preserve sanitized timestamps, revisions, tool names and affected object identifiers. Assign one developer to containment and the other to evidence and coordination when available.

| Incident | Immediate action |
| --- | --- |
| Secret leaked | Human owner revokes or rotates it, invalidates sessions and reviews use since exposure. Removing a file leaves history and copies. Coordinate any history rewrite separately. |
| Unauthorized action or prompt injection | Stop the agent session and revoke affected connector permissions. Identify the source, scopes and writes. Review downstream changes before restoring access. |
| Dependency compromise | Suspend affected builds and releases, isolate artifacts, identify versions and restore a reviewed dependency in a clean environment. Rotate credentials accessible to the build. |
| Data exposure | Restrict access, determine affected data and recipients, preserve redacted evidence and route notification decisions to the responsible human. |
| Production incident | Human operator pauses rollout, assesses impact and executes the approved rollback or recovery plan. Obtain explicit authorization before any production restore. |

Verify containment, re-run relevant checks, document the timeline and recurrence controls, assign owners and review closure with the other developer. See [recovery](RECOVERY_POLICY.md) and [audit](AUDIT_POLICY.md).
