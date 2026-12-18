# Review and merge

Review the whole change against the acceptance criteria, including generated lockfiles and new untracked files intended for the PR. Check correctness, failure paths, concurrency, performance, maintainability, backward compatibility, unintended side effects, security boundaries, bundled client settings, migrations, dependencies and regression evidence. Review test assertions alongside the implementation. Identify outstanding risks and who owns them.

For two developers, the author opens the PR and the other developer reviews sensitive changes. Resolve blocking findings before merge. Record exceptions with owner, rationale, expiry and compensating check.

### Configure GitHub after the remote exists

A repository administrator opens Settings → Branches → Add branch protection rule, targets main, requires a pull request and one approving review, dismisses stale approvals, requires conversation resolution and applies protections to administrators where supported. Keep force pushes and deletions disabled. Select required status checks only after the selected jobs have actually reported on this repository. Until then attach local check results to the PR. Verify enforcement with an ordinary feature PR. Availability depends on plan and visibility. [GitHub branch protection instructions](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-protected-branches/managing-a-branch-protection-rule)

Confirm write-enabled reviewer identities before adding CODEOWNERS for agent policies, workflows, migrations, permissions and dependency manifests. Enable required code-owner review once the owners can review each other's changes. A local commit author or connected account alone does not establish ownership.
