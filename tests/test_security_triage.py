import pytest

from iterexa.security_triage import SecurityTriageLedger


def test_security_triage_ledger_records_and_transitions_findings(tmp_path):
    ledger = SecurityTriageLedger(tmp_path / "findings.json")

    created = ledger.record(
        finding_id="SEC-2026-001",
        rule_id="SEC-PATCH-002",
        severity="high",
        title="Credential detected",
        regression_test="tests/test_security_architecture.py::test_security_gate_blocks_hard_coded_credentials",
    )
    triaged = ledger.transition("SEC-2026-001", "triaged", reference="internal-ticket-1")
    remediated = ledger.transition("SEC-2026-001", "remediated", reference="commit-abc123")

    assert created["status"] == "open"
    assert triaged["status_reference"] == "internal-ticket-1"
    assert remediated["status"] == "remediated"
    assert SecurityTriageLedger(tmp_path / "findings.json").get("SEC-2026-001")["regression_test"]


def test_security_triage_ledger_rejects_unsafe_or_duplicate_records(tmp_path):
    ledger = SecurityTriageLedger(tmp_path / "findings.json")
    with pytest.raises(ValueError, match="safe identifier"):
        ledger.record(finding_id="../escape", rule_id="SEC-1", severity="high", title="Bad")

    ledger.record(finding_id="SEC-1", rule_id="SEC-PATCH-1", severity="low", title="Finding")
    with pytest.raises(ValueError, match="already exists"):
        ledger.record(finding_id="SEC-1", rule_id="SEC-PATCH-1", severity="low", title="Duplicate")


def test_security_triage_ledger_rejects_unknown_transitions(tmp_path):
    ledger = SecurityTriageLedger(tmp_path / "findings.json")
    with pytest.raises(KeyError, match="finding not found"):
        ledger.transition("SEC-404", "triaged")
    with pytest.raises(ValueError, match="status"):
        ledger.transition("SEC-404", "closed")


def test_security_triage_ledger_rejects_backward_lifecycle_transition(tmp_path):
    ledger = SecurityTriageLedger(tmp_path / "findings.json")
    ledger.record(finding_id="SEC-1", rule_id="SEC-PATCH-1", severity="low", title="Finding")
    ledger.transition("SEC-1", "triaged")
    ledger.transition("SEC-1", "remediated")

    with pytest.raises(ValueError, match="cannot move backwards"):
        ledger.transition("SEC-1", "triaged")


@pytest.mark.parametrize("contents", ["{not json", "[]", '{"SEC-1": null}'])
def test_security_triage_ledger_refuses_to_overwrite_corrupt_state(tmp_path, contents):
    path = tmp_path / "findings.json"
    path.write_text(contents, encoding="utf-8")
    ledger = SecurityTriageLedger(path)

    with pytest.raises(ValueError, match="unreadable or corrupt"):
        ledger.record(finding_id="SEC-2", rule_id="SEC-PATCH-2", severity="high", title="Finding")

    assert path.read_text(encoding="utf-8") == contents
