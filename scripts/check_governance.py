"""Check governance file inventory, relative links and representative Git ignore rules."""

import re
import subprocess
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[1]
POLICIES = (
    "AGENTS.md", "AI_AGENT_POLICY.md", "ANTI_HALLUCINATION.md", "CHANGE_APPROVAL.md",
    "CODE_REVIEW.md", "SECURITY.md", "DEPENDENCY_POLICY.md", "DATABASE_RULES.md",
    "TESTING_RULES.md", "MCP_SECURITY.md", "THREAT_MODEL.md", "RECOVERY_POLICY.md",
    "DATA_PRIVACY.md", "DEPLOYMENT_POLICY.md", "AUDIT_POLICY.md", "INCIDENT_RESPONSE.md",
    "frontend/AGENTS.md", "backend/AGENTS.md", "SECURITY_CHECKS.md",
)
SUPPORT = ("scripts/check_governance.py", "scripts/scan_index.py", "security/semgrep.json")
LINK = re.compile(r"\[[^\]]+\]\(([^)]+)\)")


def main():
    errors = []
    references = {}
    for name in (*POLICIES, "POLICY_INDEX.md"):
        path = ROOT / name
        if not path.is_file():
            errors.append(f"Missing {name}")
            continue
        references[name] = set()
        for target in LINK.findall(path.read_text(encoding="utf-8")):
            if target.startswith(("https://", "http://", "#")):
                continue
            destination = (path.parent / unquote(target.split("#")[0])).resolve()
            if not destination.is_relative_to(ROOT) or not destination.exists():
                errors.append(f"{name}: invalid link {target}")
            else:
                references[name].add(destination.relative_to(ROOT).as_posix())
    for parent, required in (("POLICY_INDEX.md", (*POLICIES, *SUPPORT)),
                             ("AGENTS.md", (*POLICIES[1:], "POLICY_INDEX.md"))):
        for missing in sorted(set(required) - references.get(parent, set())):
            errors.append(f"{parent}: missing reference to {missing}")
    for path, expected in (
        ("backend/.env", 0), ("frontend/.env.local", 0), (".env.production", 0),
        ("credentials.json", 0), ("backup.dump", 0), ("private.pem", 0), (".ssh/id_ed25519", 0),
        ("backend/.env.example", 1), ("frontend/.env.example", 1),
    ):
        result = subprocess.run(["git", "check-ignore", "-q", "--no-index", "--", path], cwd=ROOT)
        if result.returncode != expected:
            errors.append(f"Unexpected ignore result for {path}")
    tracked_ignored = subprocess.check_output(
        ["git", "ls-files", "-ci", "--exclude-standard"], cwd=ROOT
    )
    if tracked_ignored:
        errors.append("The index contains ignored files; inspect filenames before publication.")
    for error in errors:
        print(error)
    if not errors:
        print("Policy inventory, relative links, index coverage and ignore checks passed.")
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
