"""Loads and lightly validates a domain adapter YAML config.

Every module in ``src/context``, ``src/harness``, and ``src/finops`` is driven
by one of these config dicts -- swapping domains (Insurance, FinTech,
Healthcare, Enterprise Support, ...) is a YAML edit, never a code change.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

__all__ = ["DomainConfig", "load_domain_config"]

_REQUIRED_TOP_LEVEL_KEYS = ("domain", "ontology", "policy", "routing", "finops", "gates")


@dataclass(frozen=True)
class DomainConfig:
    """Thin, typed wrapper around the raw domain YAML dict.

    Kept intentionally permissive (``raw`` is the source of truth) so cloners
    can add domain-specific keys without touching this loader.
    """

    path: Path
    raw: dict[str, Any]

    @property
    def id(self) -> str:
        return self.raw["domain"]["id"]

    @property
    def name(self) -> str:
        return self.raw["domain"]["name"]

    @property
    def ontology(self) -> dict[str, Any]:
        return self.raw["ontology"]

    @property
    def policy(self) -> dict[str, Any]:
        return self.raw["policy"]

    @property
    def routing(self) -> dict[str, Any]:
        return self.raw["routing"]

    @property
    def finops(self) -> dict[str, Any]:
        return self.raw["finops"]

    @property
    def gates(self) -> dict[str, Any]:
        return self.raw["gates"]

    def allowed_tools(self, role: str) -> list[str]:
        for entry in self.policy.get("rbac", {}).get("roles", []):
            if entry.get("name") == role:
                return list(entry.get("allowed_tools", []))
        return []


def load_domain_config(path: str | Path) -> DomainConfig:
    """Load a domain YAML file and validate required top-level sections exist.

    Raises:
        FileNotFoundError: if ``path`` does not exist.
        ValueError: if a required top-level section is missing.
    """
    config_path = Path(path)
    if not config_path.exists():
        raise FileNotFoundError(f"Domain config not found: {config_path}")

    with config_path.open("r", encoding="utf-8") as fh:
        raw = yaml.safe_load(fh) or {}

    missing = [key for key in _REQUIRED_TOP_LEVEL_KEYS if key not in raw]
    if missing:
        raise ValueError(
            f"Domain config {config_path} is missing required section(s): {', '.join(missing)}"
        )

    return DomainConfig(path=config_path, raw=raw)
