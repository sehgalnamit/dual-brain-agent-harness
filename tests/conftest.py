from __future__ import annotations

import pytest

from src.common.domain_config import load_domain_config


@pytest.fixture
def domain_config_obj():
    return load_domain_config("configs/domain_insurance_claims.yaml")


@pytest.fixture
def domain_config(domain_config_obj):
    return domain_config_obj.raw
