from scripts.check_governance_config import REQUIRED_CHECKS


def test_governance_required_checks_are_documented():
    from pathlib import Path

    root = Path.cwd()
    ci = (root / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    governance = (root / "docs" / "governance.md").read_text(encoding="utf-8")

    for check in REQUIRED_CHECKS:
        if check.startswith("Test (Python"):
            assert "python-version" in ci
        else:
            assert check in ci
        assert check in governance
