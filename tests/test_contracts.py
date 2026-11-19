import pytest

from iterexa.serving.contracts import TaskRequestEnvelope, TaskResponseEnvelope


def test_task_request_envelope_accepts_valid_payload():
    envelope = TaskRequestEnvelope.from_dict({"task": {"task_id": "t1"}})
    assert envelope.task["task_id"] == "t1"


def test_task_request_envelope_rejects_invalid_shape():
    with pytest.raises(ValueError, match="request.task"):
        TaskRequestEnvelope.from_dict({"not_task": {}})


def test_task_response_envelope_as_dict():
    envelope = TaskResponseEnvelope(
        task_id="t2",
        status="accepted",
        trajectory_path=".trajectories/t2.json",
        bundle={"task_id": "t2", "status": "accepted"},
    )
    payload = envelope.as_dict()

    assert payload["task_id"] == "t2"
    assert payload["status"] == "accepted"
