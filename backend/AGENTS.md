# Backend instructions

Apply the [repository instructions](../AGENTS.md) and [database rules](../DATABASE_RULES.md). Review FastAPI handlers, config, engine lifecycle and tests together. Preserve liveness independent of PostgreSQL and the sanitized 503 readiness response. Bind SQL values and keep Alembic revisions explicit. Obtain approval before changing schema, CORS or the local provisioning script's security behavior. Use the backend virtual environment for pytest and offline migration checks. Use a disposable database for integration tests.
