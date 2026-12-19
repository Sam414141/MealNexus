"""Check centralized documentation, relative links and representative Git ignore rules."""

import re
import subprocess
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[1]
DOCUMENTS = ("README.md", "AGENTS.md", "PROJECT.md")
POLICY_SECTIONS = (
    "Development workflow", "Authority and approvals", "Frontend",
    "Backend and database", "Tests and dependencies",
    "Application security and data privacy", "Tool access and threat model",
    "Review and pre-push security", "Audit, incident response and recovery", "Deployment",
)
LINK = re.compile(r"\[[^\]]+\]\(([^)]+)\)")


def main():
    errors = []
    references = {}
    for name in DOCUMENTS:
        path = ROOT / name
        if not path.is_file():
            errors.append(f"Missing {name}")
            continue
        content = path.read_text(encoding="utf-8")
        if name == "AGENTS.md":
            headings = set(re.findall(r"^## (.+)$", content, re.MULTILINE))
            for missing in sorted(set(POLICY_SECTIONS) - headings):
                errors.append(f"{name}: missing policy section {missing}")
        references[name] = set()
        for target in LINK.findall(content):
            if target.startswith(("https://", "http://", "#")):
                continue
            destination = (path.parent / unquote(target.split("#")[0])).resolve()
            if not destination.is_relative_to(ROOT) or not destination.exists():
                errors.append(f"{name}: invalid link {target}")
            else:
                references[name].add(destination.relative_to(ROOT).as_posix())
    for parent, required in (
        ("README.md", ("AGENTS.md", "PROJECT.md")),
        ("AGENTS.md", ("README.md", "PROJECT.md", "scripts/scan_index.py", "security/semgrep.json")),
        ("PROJECT.md", ("README.md", "AGENTS.md")),
    ):
        for missing in sorted(set(required) - references.get(parent, set())):
            errors.append(f"{parent}: missing reference to {missing}")
    for path, expected in (
        ("backend/.env", 0), ("backend/.env.admin-local", 0),
        ("backend/razorpay-keys.env", 0),
        ("frontend/.env.local", 0), (".env.production", 0),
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
        print("Central documentation, policy sections, relative links and ignore checks passed.")
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
