# Recovery and rollback

Use feature branches for implementation. Before major edits inspect git status and record the base commit, modified paths and rollback point. Preserve unrelated and uncommitted user work. Ask before staging user work, stashing, resetting, cleaning, deleting or rewriting history. Prefer a reviewed revert on shared branches.

Before a risky database change, the designated human operator takes a PostgreSQL custom-format backup with pg_dump against the explicitly verified target. Store it encrypted outside the repository with restricted access. Record PostgreSQL version, database, Alembic revision, timestamp and backup owner. Check the archive with pg_restore --list and rehearse an actual restore into a fresh isolated database. Verify row counts, constraints, revisions and app readiness. Listing alone is insufficient.

Document the rollback trigger, reversible steps or forward fix, responsible person, recovery timing and potential data loss in the change record. Restoring into production requires separate explicit human authorization and a verified destination. Preserve evidence and record results after recovery.
