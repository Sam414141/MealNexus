# Working on MealNexus

Inspect git status, the request, relevant source, callers, tests and manifests before editing. Use feature branches for development and preserve existing user changes. Follow existing conventions, keep changes minimal and related, and preserve functionality. Never silently delete a feature, overwrite user work, expose secrets or manufacture a test result. Ask before destructive operations. Commit or push only with explicit authorization.

Read the applicable policies before work. Identify unknowns, plan the change, review the complete diff including new files, run relevant checks and report actual results using the evidence policy. For navigation see the [policy index](POLICY_INDEX.md).

- Start with [authority](AI_AGENT_POLICY.md), [evidence and completion statuses](ANTI_HALLUCINATION.md), [approval](CHANGE_APPROVAL.md) and [review](CODE_REVIEW.md).
- For implementation consult [frontend rules](frontend/AGENTS.md), [backend rules](backend/AGENTS.md), [database rules](DATABASE_RULES.md), [dependencies](DEPENDENCY_POLICY.md), [testing](TESTING_RULES.md) and [security checks](SECURITY_CHECKS.md).
- For trust boundaries consult [application security](SECURITY.md), [tool access](MCP_SECURITY.md), [threats](THREAT_MODEL.md) and [privacy](DATA_PRIVACY.md).
- For operational decisions consult [recovery](RECOVERY_POLICY.md), [deployment](DEPLOYMENT_POLICY.md), [audit](AUDIT_POLICY.md) and [incident response](INCIDENT_RESPONSE.md).
