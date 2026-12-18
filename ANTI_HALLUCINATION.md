# Evidence before implementation

1. Read the request and acceptance criteria. Inspect actual source, callers, manifests, lockfiles and example configuration before naming files, symbols, APIs, schema objects, environment variables or dependencies.
2. Verify interfaces against installed code, signatures or version-matched upstream documentation. Check installed versions with npm ls or python -m pip show. For API changes inspect the FastAPI handler and test the request and response. For schema claims inspect revisions and, if authorized, a disposable database.
3. Label material claims **verified** (observed), **documented** (source named), **assumed** (reason given) or **unknown**. Ask when an unknown affects permissions, data integrity or intended behavior. An older design is evidence of design intent only.
4. Plan the smallest change and its verification. Preserve existing behavior and test assertions. Keep deliberate UI prototypes identified as such. Never substitute fake production behavior, fabricate a dependency, weaken a failing test or guess at a missing business rule.
5. Review the complete diff, including new files. Run applicable tests, lint, type and build checks. Surface errors, skipped checks and unsupported environments.

In the handoff include task summary, inspected and modified paths, implementation, commands, observed evidence, passing and failing checks, checks omitted with reason, assumptions, limitations and security impact. Use **COMPLETED AND VERIFIED** only for work covered by relevant verification. Use **IMPLEMENTED BUT NOT FULLY VERIFIED** for unverified controls, **PARTIALLY COMPLETED** for outstanding implementation, and **BLOCKED** when work cannot proceed.
