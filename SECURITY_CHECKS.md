# Pre-push security checks

Run from the repository root with Python 3.13. First review git status and the exact staged file names. The scan wrapper exports the Git index to a disposable directory. Unstaged and untracked changes are outside this snapshot. Stage only authorized files through the normal review process, or scan an isolated reviewed copy before staging. Repeat on the final push candidate.

```powershell
py -3.13 scripts/check_governance.py
py -3.13 scripts/scan_index.py gitleaks
py -3.13 scripts/scan_index.py semgrep
py -3.13 scripts/scan_index.py trivy
```

Use separately reviewed local binaries on PATH or pass an absolute path with --executable. Verify publisher, release version and digest before use. There is no auto-installer. A missing executable exits nonzero. Run these commands in a restricted development environment and review staged scanner configuration before trusting it.

| Command | Blocking result and coverage |
| --- | --- |
| Gitleaks | Redacted findings or scanner errors in reachable Git history across refs or staged files stop publication. Custom secrets can escape pattern matching. [Gitleaks CLI](https://github.com/gitleaks/gitleaks) |
| Semgrep | Any finding from the two local review rules, parse failure under strict mode or scanner error needs investigation. The rules target interpolated SQLAlchemy text and React raw HTML. Confirm findings manually. They cover selected patterns only. [Semgrep CLI](https://semgrep.dev/docs/cli-reference) |
| Trivy | High or critical dependency or infrastructure configuration findings, or an unavailable advisory database, block a clean result. Permit advisory downloads from approved sources. Ranged Python requirements limit coverage of resolved dependencies. Add image scanning when an image exists. [Trivy filesystem scanning](https://trivy.dev/docs/latest/target/filesystem/) |

Review advisories in the resolved frontend tree with npm audit from frontend. Record the revision or staged tree, command, scanner and database versions when available, findings and disposition. For a false positive, record the rule, path, reviewer, rationale and expiry. Avoid blanket suppressions. Use [incident response](INCIDENT_RESPONSE.md) for a real disclosure.

### Hosted enforcement

The repository currently has local checks. Once the maintainers select GitHub Actions, use read-only contents permission, ordinary pull requests and pushes to main, clean ephemeral runners, full history for the secret scan and no production secrets. Pin third-party actions to verified full commit SHAs. Run the client tests/build, API tests, policy validator and scanners, with stable job names. Require the observed checks using the [branch protection procedure](CODE_REVIEW.md). Local commands alone cannot block a remote push.
