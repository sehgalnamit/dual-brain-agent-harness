from __future__ import annotations

import pytest

from src.common.safe_eval import UnsafeExpressionError, safe_eval_bool


@pytest.mark.parametrize(
    "expression,facts,expected",
    [
        ("amount_claimed <= 1000", {"amount_claimed": 500}, True),
        ("amount_claimed <= 1000", {"amount_claimed": 5000}, False),
        ("fraud_score < 0.2 and policy_active == True", {"fraud_score": 0.1, "policy_active": True}, True),
        ("fraud_score < 0.2 and policy_active == True", {"fraud_score": 0.5, "policy_active": True}, False),
        ("policy_active == False", {"policy_active": False}, True),
        ("not policy_active", {"policy_active": False}, True),
        ("claim_type in ['fatality', 'total_loss']", {"claim_type": "fatality"}, True),
        ("claim_type in ['fatality', 'total_loss']", {"claim_type": "fender_bender"}, False),
        ("days_since_loss > 365", {"days_since_loss": 400}, True),
        ("missing_field == True", {}, False),
    ],
)
def test_safe_eval_bool_supported_grammar(expression, facts, expected):
    assert safe_eval_bool(expression, facts) is expected


@pytest.mark.parametrize(
    "expression",
    [
        "__import__('os').system('echo hi')",
        "open('/etc/passwd').read()",
        "[x for x in range(10)]",
        "facts.__class__",
        "lambda x: x",
    ],
)
def test_safe_eval_bool_rejects_unsafe_expressions(expression):
    with pytest.raises(UnsafeExpressionError):
        safe_eval_bool(expression, {"facts": {}})


def test_safe_eval_bool_missing_name_is_none_not_error():
    # Missing facts should be usable defensively (e.g. `flag == True`) rather than raising.
    assert safe_eval_bool("flag == True", {}) is False
    assert safe_eval_bool("flag == None", {}) is True
