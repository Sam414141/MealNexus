# PostgreSQL and Alembic

Coding agents may inspect migration files and run offline checks. Direct production database access is prohibited. A human operator owns production changes and restores. Treat the proposed application schema as pending until approved. Every schema or data change needs [approval](CHANGE_APPROVAL.md) for its target.

Use an isolated local or disposable integration database with synthetic data. Use bound values in SQLAlchemy or psycopg and approved identifiers for dynamic SQL. Group dependent writes in a transaction and handle rollback, retries and concurrency. Review operations requiring autocommit separately. Keep database administrator credentials out of app configuration.

Record the current revision and heads. Review generated SQL, locks, data backfills and behavior of older application versions. Exercise upgrade and downgrade on a disposable copy where reversible. For irreversible changes document a forward fix or tested restore, backup owner and expected data loss before approval. Follow [recovery](RECOVERY_POLICY.md).
