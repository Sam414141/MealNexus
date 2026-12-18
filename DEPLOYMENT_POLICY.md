# Deployment control

The repository contains a development foundation. A production target, delivery pipeline, release owner and rollback target must be identified before release. Keep development, staging and production databases, secrets and identities separate.

Before deployment the release owner records the revision, artifact identity, environment, relevant tests and scans, migration compatibility, backup evidence, rollback trigger and operator. A second developer reviews sensitive changes. Require explicit human approval for the target and release. Agents cannot autonomously deploy to production.

The human operator verifies liveness, database readiness and a representative workflow after release. If acceptance fails, halt rollout and follow the approved rollback plan. Record time, actor, approval, outcomes and follow-up in the release record. See [recovery](RECOVERY_POLICY.md) and [audit](AUDIT_POLICY.md).
