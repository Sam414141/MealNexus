# Verification by change

Run the unit and regression checks for each affected component. From frontend run npm test and npm run build. From backend run the virtual environment's python -m pytest -q, python -m pip check, python -m alembic heads and python -m alembic upgrade head --sql. The [Windows setup](README.md) gives path-specific commands.

The frontend tests render routes in memory. For navigation, forms or client/API contracts add browser or end-to-end coverage appropriate to the changed behavior. Backend readiness tests simulate database outcomes. For migrations, transactions or query changes run a separate PostgreSQL integration check on an approved disposable database. Include failure cases, access denial, invalid inputs and response redaction where relevant.

Run configured linters and type checkers on changed code. This JavaScript/Python baseline defines neither. Record this gap; a successful build or compile check does not establish type safety. Use [security checks](SECURITY_CHECKS.md) for publication and dependency changes. Capture actual exit status, versions, scope and skipped checks in [audit evidence](AUDIT_POLICY.md).
