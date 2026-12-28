"""Audit event schema metadata shared across emitters and sinks."""

# Increment only for breaking changes to persisted audit event structure.
AUDIT_SCHEMA_VERSION = 1
AUDIT_SCHEMA_NAME = "iterexa.audit"

COMMON_REQUIRED_FIELDS = ["type", "audit_schema_version"]
TASK_SCOPED_REQUIRED_FIELDS = ["task_id"]
VERIFICATION_TELEMETRY_FIELDS = ["acceptance_attempts_total", "acceptance_backoff_seconds_total"]
SECURITY_TELEMETRY_FIELDS = ["security_passed", "security_blocking_rule_ids"]


def build_audit_schema_descriptor() -> dict:
	"""Return a self-describing schema event for downstream consumers."""
	return {
		"type": "audit_schema_descriptor",
		"audit_schema_version": AUDIT_SCHEMA_VERSION,
		"schema": AUDIT_SCHEMA_NAME,
		"version": AUDIT_SCHEMA_VERSION,
		"common_required_fields": list(COMMON_REQUIRED_FIELDS),
		"task_scoped_required_fields": list(TASK_SCOPED_REQUIRED_FIELDS),
		"verification_telemetry_fields": list(VERIFICATION_TELEMETRY_FIELDS),
		"security_telemetry_fields": list(SECURITY_TELEMETRY_FIELDS),
	}
