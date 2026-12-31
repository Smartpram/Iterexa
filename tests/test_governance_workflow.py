from pathlib import Path


def test_ci_contains_isolated_adversarial_job():
    root = Path(__file__).resolve().parents[1]
    workflow = (root / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert "adversarial:" in workflow
    assert "tests/test_adversarial.py tests/test_policy.py" in workflow


def test_governance_doc_lists_required_checks():
    root = Path(__file__).resolve().parents[1]
    governance = (root / "docs" / "governance.md").read_text(encoding="utf-8")
    for check in [
        "Test (Python 3.11)",
        "Adversarial policy tests",
        "Dependency audit",
        "Security architecture tests",
        "Docker sandbox integration",
    ]:
        assert check in governance


def test_ci_docker_job_cannot_pass_by_skipping():
    root = Path(__file__).resolve().parents[1]
    workflow = (root / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    docker_job = workflow.split("docker-sandbox:", 1)[1].split("\n  security-architecture:", 1)[0]
    assert "ITEREXA_REQUIRE_DOCKER: '1'" in docker_job
    assert "tests/test_docker_integration.py" in docker_job
