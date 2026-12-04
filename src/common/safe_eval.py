"""A restricted, dependency-free boolean expression evaluator.

Domain configs express System 1 routing rules, System 2 escalation triggers,
and gate thresholds as plain-English-ish boolean expressions (e.g.
``"amount_claimed <= 1000 and fraud_score < 0.2"``). We deliberately do not
use Python's ``eval()`` against untrusted/operator-edited YAML: instead we
parse the expression into an AST and only allow a small, explicitly
whitelisted grammar. Anything outside that grammar (function calls, imports,
attribute access, comprehensions, ...) raises ``UnsafeExpressionError`` before
any code runs.

This keeps the harness deterministic and auditable: a reviewer can read a
rule's condition string and know exactly what it can and cannot do.
"""

from __future__ import annotations

import ast
from collections.abc import Mapping
from typing import Any

__all__ = ["UnsafeExpressionError", "safe_eval_bool"]

_ALLOWED_BOOLOPS = (ast.And, ast.Or)
_ALLOWED_CMPOPS = (ast.Eq, ast.NotEq, ast.Lt, ast.LtE, ast.Gt, ast.GtE, ast.In, ast.NotIn)
_ALLOWED_UNARYOPS = (ast.Not, ast.USub)


class UnsafeExpressionError(ValueError):
    """Raised when a rule/condition expression uses a disallowed construct."""


def safe_eval_bool(expression: str, facts: Mapping[str, Any]) -> bool:
    """Evaluate ``expression`` as a boolean against ``facts`` using a restricted grammar.

    Supported: boolean literals/names/numbers/strings, comparisons (==, !=, <,
    <=, >, >=, in, not in), boolean ``and``/``or``/``not``, unary minus, and
    parentheses. Missing names in ``facts`` evaluate to ``None`` rather than
    raising, so rules can be written defensively (``flag == True``).

    Raises:
        UnsafeExpressionError: if the expression contains anything outside
            the supported grammar (calls, attribute access, subscripts,
            lambdas, comprehensions, imports, etc.).
    """
    try:
        tree = ast.parse(expression, mode="eval")
    except SyntaxError as exc:  # pragma: no cover - defensive
        raise UnsafeExpressionError(f"Could not parse expression: {expression!r}") from exc

    result = _eval_node(tree.body, facts)
    return bool(result)


def _eval_node(node: ast.AST, facts: Mapping[str, Any]) -> Any:
    if isinstance(node, ast.BoolOp):
        if not isinstance(node.op, _ALLOWED_BOOLOPS):
            raise UnsafeExpressionError(f"Unsupported boolean operator: {node.op!r}")
        values = [_eval_node(v, facts) for v in node.values]
        return all(values) if isinstance(node.op, ast.And) else any(values)

    if isinstance(node, ast.UnaryOp):
        if not isinstance(node.op, _ALLOWED_UNARYOPS):
            raise UnsafeExpressionError(f"Unsupported unary operator: {node.op!r}")
        operand = _eval_node(node.operand, facts)
        return (not operand) if isinstance(node.op, ast.Not) else (-operand)

    if isinstance(node, ast.Compare):
        left = _eval_node(node.left, facts)
        for op, comparator in zip(node.ops, node.comparators):
            if not isinstance(op, _ALLOWED_CMPOPS):
                raise UnsafeExpressionError(f"Unsupported comparison operator: {op!r}")
            right = _eval_node(comparator, facts)
            if not _apply_cmp(op, left, right):
                return False
            left = right
        return True

    if isinstance(node, ast.Name):
        return facts.get(node.id)

    if isinstance(node, ast.Constant):
        return node.value

    if isinstance(node, (ast.List, ast.Tuple, ast.Set)):
        return [_eval_node(elt, facts) for elt in node.elts]

    raise UnsafeExpressionError(f"Unsupported expression node: {type(node).__name__}")


def _apply_cmp(op: ast.cmpop, left: Any, right: Any) -> bool:
    if isinstance(op, ast.Eq):
        return left == right
    if isinstance(op, ast.NotEq):
        return left != right
    if isinstance(op, ast.Lt):
        return _safe_order(left) < _safe_order(right)
    if isinstance(op, ast.LtE):
        return _safe_order(left) <= _safe_order(right)
    if isinstance(op, ast.Gt):
        return _safe_order(left) > _safe_order(right)
    if isinstance(op, ast.GtE):
        return _safe_order(left) >= _safe_order(right)
    if isinstance(op, ast.In):
        return left in right
    if isinstance(op, ast.NotIn):
        return left not in right
    raise UnsafeExpressionError(f"Unsupported comparison operator: {op!r}")  # pragma: no cover


def _safe_order(value: Any) -> Any:
    """Treat a missing fact (``None``) as the lowest possible value for ordering ops."""
    if value is None:
        return float("-inf")
    return value
