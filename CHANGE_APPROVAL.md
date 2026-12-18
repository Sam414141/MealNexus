# Change approval

Obtain explicit human approval before changing authentication, authorization, security configuration, database schema or data, infrastructure, production settings, significant dependencies, deployment, destructive files or SQL, or published Git history. Commit, push, branch deletion and remote settings also require explicit authorization. Use fresh approval when the environment, target or impact expands. Silence is never approval.

State the exact target and environment, proposed operation, expected effect, data affected, verification and recovery path. An explicit task request can authorize the named work. Preserve its scope in the PR or local task record. A reviewer accepting a design does not authorize a production operation. For high-impact changes the second developer reviews the diff before merge. See [recovery](RECOVERY_POLICY.md) and [deployment](DEPLOYMENT_POLICY.md).
