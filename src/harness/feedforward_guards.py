"""Feedforward guards: pre-execution RBAC and schema/policy validation.

Cross-reference: "Deterministic Harness & Feedforward/Feedback Gates" --
these checks run *before* any tool call or model-authored action is
executed, and they are independent of the model: an agent cannot talk its
way past an RBAC denial or a malformed payload because the check is pure
Python against the domain config, not another prompt.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

__all__ = ["FeedforwardGuards", "RBACViolation", "SchemaViolation"]


class RBACViolation(PermissionError):
    """Raised when a role attempts to invoke a tool it is not permitted to use."""


class SchemaViolation(ValueError):
    """Raised when a tool payload is missing required fields or has the wrong type."""


class FeedforwardGuards:
    """Pre-execution gate: RBAC enforcement + required-field schema validation."""

    def __init__(self, domain_config: dict[str, Any]) -> None:
        self.domain_config = domain_config
        self._role_tools: dict[str, set[str]] = {
            role.get("name"): set(role.get("allowed_tools", []))
            for role in domain_config.get("policy", {}).get("rbac", {}).get("roles", [])
        }

    def check_rbac(self, role: str, tool_name: str) -> None:
        """Raise ``RBACViolation`` unless ``role`` is explicitly allowed to call ``tool_name``.

        Fail-closed: an unknown role is denied every tool, not granted the union of all roles.
        """
        allowed = self._role_tools.get(role)
        if allowed is None:
            raise RBACViolation(f"Unknown role '{role}' has no RBAC entry; denying tool '{tool_name}'.")
        if tool_name not in allowed:
            raise RBACViolation(f"Role '{role}' is not permitted to call tool '{tool_name}'.")

    def validate_schema(self, payload: Mapping[str, Any], required_fields: Mapping[str, type]) -> None:
        """Raise ``SchemaViolation`` if ``payload`` is missing or mistypes any required field."""
        missing = [field for field in required_fields if field not in payload]
        if missing:
            raise SchemaViolation(f"Payload is missing required field(s): {', '.join(missing)}")

        wrong_type = [
            field
            for field, expected_type in required_fields.items()
            if not isinstance(payload[field], expected_type)
        ]
        if wrong_type:
            raise SchemaViolation(f"Payload field(s) have the wrong type: {', '.join(wrong_type)}")

    def enforce(
        self,
        role: str,
        tool_name: str,
        payload: Mapping[str, Any],
        required_fields: Mapping[str, type] | None = None,
    ) -> None:
        """Convenience wrapper: run RBAC then (optionally) schema validation, in order."""
        self.check_rbac(role, tool_name)
        if required_fields:
            self.validate_schema(payload, required_fields)
