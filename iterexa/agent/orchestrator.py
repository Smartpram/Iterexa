from collections.abc import Callable

from iterexa.observability.schema import AUDIT_SCHEMA_VERSION


class TaskOrchestrator:
    """Retry-capable orchestration wrapper around a task execution callable."""

    def __init__(
        self,
        run_once: Callable[[dict], dict],
        max_retries: int = 1,
        emit_event: Callable[[dict], None] | None = None,
    ):
        if max_retries < 0:
            raise ValueError("max_retries must be non-negative")
        self.run_once = run_once
        self.max_retries = max_retries
        self.emit_event = emit_event
        self.audit_schema_version = AUDIT_SCHEMA_VERSION

    def _emit(self, event: dict) -> None:
        if self.emit_event is not None:
            payload = dict(event)
            payload.setdefault("audit_schema_version", self.audit_schema_version)
            self.emit_event(payload)

    def run(self, task_payload: dict) -> dict:
        attempts = 0
        last_result: dict | None = None
        task_id = task_payload.get("task", {}).get("task_id") or task_payload.get("task_id") or "unknown-task"

        self._emit(
            {
                "type": "audit_schema_descriptor",
                "schema": "iterexa.audit",
                "version": self.audit_schema_version,
            }
        )

        self._emit({"type": "orchestration_started", "task_id": task_id, "max_retries": self.max_retries})

        while attempts <= self.max_retries:
            attempts += 1
            self._emit({"type": "orchestration_attempt", "task_id": task_id, "attempt": attempts})
            try:
                result = self.run_once(task_payload)
            except Exception as exc:  # noqa: BLE001 - orchestration boundary
                last_result = {
                    "status": "runtime_error",
                    "error": str(exc),
                    "attempt": attempts,
                }
                self._emit(
                    {
                        "type": "orchestration_error",
                        "task_id": task_id,
                        "attempt": attempts,
                        "message": str(exc),
                    }
                )
                if attempts > self.max_retries:
                    break
                self._emit({"type": "orchestration_retry", "task_id": task_id, "attempt": attempts + 1})
                continue

            result = dict(result)
            result["attempt"] = attempts

            if result.get("status") in {"accepted", "paused_for_approval"}:
                self._emit(
                    {
                        "type": "orchestration_finished",
                        "task_id": task_id,
                        "status": result.get("status"),
                        "attempt": attempts,
                    }
                )
                return result

            # Retry budget/time/path-policy transient outcomes only.
            if result.get("status") in {"budget_exhausted", "wall_timeout"} and attempts <= self.max_retries:
                last_result = result
                self._emit(
                    {
                        "type": "orchestration_retry",
                        "task_id": task_id,
                        "attempt": attempts + 1,
                        "reason": result.get("status"),
                    }
                )
                continue

            self._emit(
                {
                    "type": "orchestration_finished",
                    "task_id": task_id,
                    "status": result.get("status"),
                    "attempt": attempts,
                }
            )
            return result

        if last_result is None:
            last_result = {"status": "runtime_error", "error": "unknown orchestration failure", "attempt": attempts}

        self._emit(
            {
                "type": "orchestration_finished",
                "task_id": task_id,
                "status": last_result.get("status", "runtime_error"),
                "attempt": last_result.get("attempt", attempts),
            }
        )
        return last_result
