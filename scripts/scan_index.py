"""Scan the Git index without traversing private working-directory files."""

import argparse
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scanner", choices=("gitleaks", "semgrep", "trivy"))
    parser.add_argument("--executable", help="Path to a locally verified scanner binary")
    args = parser.parse_args()
    exe = shutil.which(args.executable or args.scanner)
    if not exe:
        parser.exit(2, f"{args.scanner} unavailable; scan did not run.\n")
    exe = str(Path(exe).resolve())
    with tempfile.TemporaryDirectory(prefix="mealnexus-index-") as temp:
        snapshot = Path(temp)
        subprocess.run(["git", "checkout-index", "--all", f"--prefix={snapshot.as_posix()}/"],
                       cwd=ROOT, check=True)
        if any(p.is_symlink() or p.is_junction() for p in snapshot.rglob("*")):
            parser.exit(2, "Linked paths require manual review before a scan.\n")
        if args.scanner == "gitleaks":
            for mode, path, flags in (("git", ROOT, ["--log-opts=--all"]), ("dir", snapshot, [])):
                result = subprocess.run([exe, mode, "--redact=100", "--no-banner", *flags, str(path)],
                                        cwd=snapshot)
                if result.returncode:
                    return result.returncode
        elif args.scanner == "semgrep":
            config = snapshot / "security" / "semgrep.json"
            if not config.is_file():
                parser.exit(2, "Reviewed Semgrep rules must be present in the index.\n")
            result = subprocess.run([exe, "scan", "--config", str(config), "--metrics=off",
                                     "--disable-version-check", "--strict", "--error", "--json",
                                     "--no-git-ignore", "backend", "frontend/src"],
                                    cwd=snapshot, capture_output=True)
            try:
                report = json.loads(result.stdout)
            except ValueError:
                parser.exit(2, f"Semgrep returned no usable report (exit {result.returncode}).\n")
            for finding in report.get("results", []):
                print(f"{finding['check_id']} {finding['path']}:{finding['start']['line']}")
            scanned = len(report.get("paths", {}).get("scanned", []))
            errors = report.get("errors", [])
            print(f"Files scanned: {scanned}. Findings: {len(report.get('results', []))}. Errors: {len(errors)}.")
            if not scanned or errors:
                parser.exit(2, "Semgrep coverage incomplete; review the local scanner diagnostics.\n")
            return result.returncode
        else:
            return subprocess.run([exe, "fs", "--include-dev-deps", "--scanners", "vuln,misconfig", "--severity",
                                   "HIGH,CRITICAL", "--exit-code", "1", "."], cwd=snapshot).returncode
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
