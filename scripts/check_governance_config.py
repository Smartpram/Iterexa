import sys
from pathlib import Path


REQUIRED_CHECKS = (
    "Test (Python 3.11)",
    "Test (Python 3.12)",
    "Test (Python 3.13)",
    "Adversarial policy tests",
    "Security architecture tests",
    "Dependency audit",
    "Docker sandbox integration",
)


def main() -> int:
    root = Path.cwd()
    ci = (root / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    governance = (root / "docs" / "governance.md").read_text(encoding="utf-8")

    missing = []
    for check in REQUIRED_CHECKS:
        if check.startswith("Test (Python"):
            covered_in_ci = "python-version" in ci
        else:
            covered_in_ci = check in ci
        if not covered_in_ci or check not in governance:
            missing.append(check)

    if missing:
        print("Missing governance coverage:")
        for check in missing:
            print(f"- {check}")
        return 1

    print("Governance source configuration is complete.")
    print("External branch protection still requires GitHub repository settings.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
