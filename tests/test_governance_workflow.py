from pathlib import Path


def test_ci_contains_isolated_adversarial_job():
    root = Path(__file__).resolve().parents[1]
    workflow = (root / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert "adversarial:" in workflow
    assert "tests/test_adversarial.py tests/test_policy.py" in workflow


def test_governance_doc_lists_required_checks():
    root = Path(__file__).resolve().parents[1]
    governance = (root / "docs" / "governance.md").read_text(encoding="utf-8")
    for check in ["Test (Python 3.11)", "Adversarial policy tests", "Dependency audit"]:
        assert check in governance
