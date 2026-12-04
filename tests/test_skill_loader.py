from __future__ import annotations

import pytest

from src.context.skill_loader import SkillLoader


@pytest.fixture
def loader():
    return SkillLoader("configs/skills")


def test_discover_returns_metadata_for_bundled_skills(loader):
    metadata = loader.discover()
    skill_ids = {m.skill_id for m in metadata}
    assert "insurance_claims" in skill_ids
    assert "domain_template" in skill_ids


def test_discover_only_reads_frontmatter_not_full_body(loader):
    metadata = loader.discover()
    insurance = next(m for m in metadata if m.skill_id == "insurance_claims")
    assert insurance.description  # non-empty
    assert "insurance" in insurance.description.lower() or "claim" in insurance.description.lower()
    assert insurance.domain_config_path is not None
    assert str(insurance.domain_config_path).replace("\\", "/") == "configs/domain_insurance_claims.yaml"


def test_load_reads_full_body(loader):
    skill = loader.load("insurance_claims")
    assert "Insurance Claims Triage Skill" in skill.body
    assert skill.metadata.skill_id == "insurance_claims"


def test_load_unknown_skill_raises(loader):
    with pytest.raises(FileNotFoundError):
        loader.load("not_a_real_skill")


def test_load_reference_reads_bundled_file(loader):
    reference = loader.load_reference("insurance_claims", "reference.md")
    assert "fraud" in reference.lower()


def test_load_reference_missing_file_raises(loader):
    with pytest.raises(FileNotFoundError):
        loader.load_reference("domain_template", "reference.md")  # template pack has no reference.md


def test_select_relevant_matches_on_description_keyword_overlap(loader):
    relevant = loader.select_relevant("I need to triage an insurance claim for fraud")
    assert relevant is not None
    assert relevant.skill_id == "insurance_claims"


def test_select_relevant_returns_none_for_unrelated_query(loader):
    relevant = loader.select_relevant("what is the weather like in paris today")
    assert relevant is None


def test_discover_on_missing_directory_returns_empty_list():
    loader = SkillLoader("configs/skills_that_do_not_exist")
    assert loader.discover() == []
