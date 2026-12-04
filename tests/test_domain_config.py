from __future__ import annotations

import pytest

from src.common.domain_config import load_domain_config


def test_load_domain_config_insurance_claims():
    config = load_domain_config("configs/domain_insurance_claims.yaml")
    assert config.id == "insurance_claims"
    assert "Claim" in [o["name"] for o in config.ontology["objects"]]
    assert config.allowed_tools("claims_adjuster") == [
        "lookup_policy",
        "lookup_claim_history",
        "calculate_reserve",
        "draft_decision",
    ]
    assert config.allowed_tools("nonexistent_role") == []


def test_load_domain_config_template_is_valid():
    config = load_domain_config("configs/domain_template.yaml")
    assert config.id == "your_domain_id"
    assert config.routing["system1"]["rules"]


def test_load_domain_config_missing_file_raises():
    with pytest.raises(FileNotFoundError):
        load_domain_config("configs/does_not_exist.yaml")


def test_load_domain_config_missing_section_raises(tmp_path):
    bad_config = tmp_path / "bad.yaml"
    bad_config.write_text("domain:\n  id: x\n  name: X\n", encoding="utf-8")
    with pytest.raises(ValueError, match="missing required section"):
        load_domain_config(bad_config)
