# Dependency changes

Prefer existing APIs. Before adding a package, document the need, alternatives, exact registry name, publisher, upstream repository, maintenance, license and advisories. Have a developer review new packages and install scripts before execution. Treat repository or postinstall scripts as executable code. Inspect unfamiliar packages in isolation with lifecycle scripts disabled until reviewed.

For the frontend reconcile package.json with package-lock.json, review transitive changes, use npm ci on a clean checkout and inspect npm ls --depth=0. Run npm audit with the lockfile and document results. Avoid automatic forced upgrades.

For Python compare requirements.txt and requirements-dev.txt with pip show and pip check in the backend virtual environment. Python requirements currently permit version drift and have no lockfile. Record resolved versions for a release and establish an approved reproducible lock before production. pip check checks dependency consistency only. Assess resolved versions against a vulnerability database. Prioritize reachable high-impact issues and document time-limited exceptions. Obtain [approval](CHANGE_APPROVAL.md) for major or materially risky upgrades.
