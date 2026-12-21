"""Independent sibling requests compared by status, reasoning and prompt tokens.

A ``sibling_requests`` case sends each step as a fresh one-message request and
continues after a 4xx, because a rejection can be the expected outcome of a step.
Relative prompt-token assertions need no tokenizer: they compare counts the
endpoint reports for requests that differ in one stated field.
"""

from __future__ import annotations

from .capture import Observation
from .records import AssertionResult, Case, CaseResult, Rule

_ORACLE_KEYS = {"kind", "siblings", "comparisons"}
_SIBLING_KEYS = {"label", "status", "reasoning", "pending"}
_COMPARISON_KEYS = {
    "metric",
    "relation",
    "left",
    "right",
    "distinct_from",
    "by_more_than",
    "pending",
}
_RELATIONS = ("equal", "exceeds", None)


def infrastructure_status(status: int | None) -> bool:
    """Authentication, payment, rate-limit and server statuses end a case as ERROR."""
    return status is not None and (status in (401, 402, 403, 408, 429) or status >= 500)


def validate_sibling_oracle(steps: list[dict], oracle: dict) -> None:
    def fail(message: str):
        raise ValueError(f"sibling_requests: {message}")

    if set(oracle) - _ORACLE_KEYS:
        fail(f"oracle keys are limited to {sorted(_ORACLE_KEYS)}")
    siblings = oracle.get("siblings")
    if not isinstance(siblings, list) or len(siblings) != len(steps):
        fail("state one sibling expectation per step")
    for step in steps:
        if (
            step.get("kind") != "user"
            or not isinstance(step.get("content"), (str, list))
            or not step["content"]
            or {"replay_from", "mutation", "expect"} & set(step)
        ):
            fail("each sibling step must be an independent user request")
    labels = []
    for spec in siblings:
        if (
            not isinstance(spec, dict)
            or set(spec) - _SIBLING_KEYS
            or "status" not in spec
            or not isinstance(spec.get("label"), str)
            or not spec["label"]
        ):
            fail("a sibling needs a label and a status, and nothing else")
        status = spec["status"]
        if status is not None and (type(status) is not int or not 100 <= status <= 599):
            fail("status is an HTTP status integer or null")
        if "reasoning" in spec and spec["reasoning"] not in (True, False, None):
            fail("reasoning is true, false or null")
        placeholder = status is None or (
            "reasoning" in spec and spec["reasoning"] is None
        )
        if placeholder != ("pending" in spec):
            fail("a null expectation is a calibration placeholder with a pending note")
        if "pending" in spec and (
            not isinstance(spec["pending"], str) or not spec["pending"].strip()
        ):
            fail("pending notes must be nonempty text")
        labels.append(spec["label"])
    if len(labels) != len(set(labels)):
        fail("labels must be unique")
    comparisons = oracle.get("comparisons", [])
    if not isinstance(comparisons, list):
        fail("comparisons must be a list")
    for comparison in comparisons:
        if (
            not isinstance(comparison, dict)
            or set(comparison) - _COMPARISON_KEYS
            or comparison.get("metric") != "prompt_tokens"
            or "relation" not in comparison
            or comparison["relation"] not in _RELATIONS
        ):
            fail("a comparison states metric prompt_tokens and a known relation")
        left, right = comparison.get("left"), comparison.get("right")
        if left not in labels or right not in labels or left == right:
            fail("a comparison names two different sibling labels")
        relation = comparison["relation"]
        distinct = comparison.get("distinct_from", [])
        if "distinct_from" in comparison and (
            relation != "equal"
            or not isinstance(distinct, list)
            or not distinct
            or len(distinct) != len(set(distinct))
            or any(label not in labels or label in (left, right) for label in distinct)
        ):
            fail("distinct_from lists other sibling labels of an equal comparison")
        margin = comparison.get("by_more_than")
        if (relation == "exceeds") != ("by_more_than" in comparison) or (
            relation == "exceeds" and (type(margin) is not int or margin < 0)
        ):
            fail("an exceeds comparison needs a nonnegative integer by_more_than")
        if (relation is None) != ("pending" in comparison):
            fail("a null relation is a calibration placeholder with a pending note")


def _prompt_tokens(observation: Observation) -> int | None:
    usage = observation.usage
    field = "prompt_tokens" if observation.protocol == "chat" else "input_tokens"
    value = usage.get(field) if isinstance(usage, dict) else None
    return value if type(value) is int and value >= 0 else None


def _reasoning_tokens(observation: Observation) -> int | None:
    usage = observation.usage
    if not isinstance(usage, dict):
        return None
    details = usage.get(
        "completion_tokens_details"
        if observation.protocol == "chat"
        else "output_tokens_details"
    )
    value = details.get("reasoning_tokens") if isinstance(details, dict) else None
    return value if type(value) is int else None


def evaluate_sibling_requests(
    case: Case, observations: list[Observation], rules: list[Rule]
) -> CaseResult:
    """Evaluate siblings against already scope-checked applicable rules."""
    from .assertions import _evaluate_standard, _valid_usage, has_execution_error

    assertions: list[AssertionResult] = []
    gating = bool(rules) and all(r.gating and r.maturity == "calibrated" for r in rules)

    def check(id: str, ok: bool | None, reason: str, observed=None) -> None:
        assertions.append(
            AssertionResult(
                id=id,
                status="INCONCLUSIVE" if ok is None else "PASS" if ok else "FAIL",
                reason=reason,
                observed=observed,
                rule_ids=[r.id for r in rules],
                gating=gating,
            )
        )

    def finish(status: str, reason: str | None = None) -> CaseResult:
        return CaseResult(
            case_id=case.id,
            endpoint=observations[0].endpoint if observations else "unbound",
            prompt_id=case.prompt_id,
            repetition=case.repetition,
            status=status,
            reason=reason,
            assertions=assertions,
            metric_observations=[],
            attempt_refs=[],
        )

    if not observations:
        return finish("INCONCLUSIVE", "No observations; planned trial remains unscored")
    errors = [o.transport_error for o in observations if has_execution_error(o)]
    if errors:
        assertions.append(
            AssertionResult(
                id="TRANSPORT_OR_RUNNER_ERROR",
                status="ERROR",
                reason="Transport or assembly failed; partial output retained",
                observed=errors,
            )
        )
        return finish("ERROR", "Transport or runner failure")
    if any(infrastructure_status(o.status_code) for o in observations):
        return finish(
            "ERROR",
            "Authentication, payment, rate limit, or infrastructure HTTP failure",
        )
    structural = case.model_copy(
        update={
            "steps": [{"kind": "continue"}],
            "oracle": {"kind": "structure", "allow_truncation": True},
        }
    )
    accepted: dict[str, Observation] = {}
    for index, spec in enumerate(case.oracle["siblings"]):
        label = spec["label"]
        expected = spec["status"]
        if index >= len(observations):
            check(
                "SIBLING_HTTP_STATUS",
                None,
                f"{label}: request was not sent",
                {"label": label, "expected": expected, "status_code": None},
            )
            continue
        o = observations[index]
        check(
            "SIBLING_HTTP_STATUS",
            None if expected is None else o.status_code == expected,
            f"{label}: "
            + (
                f"pending calibration: {spec['pending']}"
                if expected is None
                else f"HTTP {expected} expected"
            ),
            {"label": label, "expected": expected, "status_code": o.status_code},
        )
        if o.status_code is None or not 200 <= o.status_code < 300:
            continue
        accepted[label] = o
        # Accepted siblings keep the ordinary envelope, terminal and channel checks.
        for item in _evaluate_standard(structural, [o], rules).assertions:
            assertions.append(
                item.model_copy(update={"reason": f"{label}: {item.reason}"})
            )
        if "reasoning" in spec:
            want = spec["reasoning"]
            present = bool(o.reasoning.strip())
            tokens = _reasoning_tokens(o)
            if want is None:
                ok, reason = None, f"pending calibration: {spec['pending']}"
            elif want:
                ok, reason = present, "returned reasoning content is required"
            else:
                ok = (
                    not present
                    and "<think>" not in o.text
                    and "</think>" not in o.text
                    and not tokens
                )
                reason = "no reasoning content, think markers or reasoning tokens"
            check(
                "SIBLING_REASONING",
                ok,
                f"{label}: {reason}",
                {
                    "label": label,
                    "expected": want,
                    "reasoning_present": present,
                    "reasoning_tokens": tokens,
                },
            )
    comparisons = case.oracle.get("comparisons", [])
    counts: dict[str, int] = {}
    referenced = {
        label
        for c in comparisons
        for label in (c["left"], c["right"], *c.get("distinct_from", []))
    }
    for label in (s["label"] for s in case.oracle["siblings"]):
        if label not in referenced or label not in accepted:
            continue
        o = accepted[label]
        value = _prompt_tokens(o)
        check(
            "SIBLING_USAGE",
            value is not None and _valid_usage(o.usage, case.protocol),
            f"{label}: usage must report consistent nonnegative integer counts",
            {"label": label, "prompt_tokens": value},
        )
        if value is not None:
            counts[label] = value
    for comparison in comparisons:
        left, right = comparison["left"], comparison["right"]
        others = comparison.get("distinct_from", [])
        relation = comparison["relation"]
        values = {label: counts.get(label) for label in (left, right, *others)}
        observed = {
            "relation": relation,
            "left": left,
            "right": right,
            "prompt_tokens": values,
        }
        if any(value is None for value in values.values()):
            check(
                "SIBLING_PROMPT_TOKENS",
                None,
                f"{left} vs {right}: every compared sibling must be accepted "
                "with a valid prompt token count",
                observed,
            )
            continue
        difference = values[left] - values[right]
        observed["difference"] = difference
        if relation is None:
            check(
                "SIBLING_PROMPT_TOKENS",
                None,
                f"{left} vs {right}: pending calibration: {comparison['pending']}",
                observed,
            )
        elif relation == "equal":
            ties = [label for label in others if values[label] == values[right]]
            check(
                "SIBLING_PROMPT_TOKENS",
                None if difference == 0 and ties else difference == 0,
                f"{left} must count the same prompt tokens as {right}"
                + (
                    f"; {', '.join(ties)} counts the same too, so the levels "
                    "are not distinguishable"
                    if difference == 0 and ties
                    else ""
                ),
                observed,
            )
        else:
            margin = comparison["by_more_than"]
            check(
                "SIBLING_PROMPT_TOKENS",
                difference > margin,
                f"{left} must count more than {margin} prompt tokens above {right}",
                observed,
            )
    if not rules or any(r.maturity != "calibrated" for r in rules):
        return finish(
            "INCONCLUSIVE",
            "Applicable rules require calibration; observed assertions retained",
        )
    if any(a.status == "FAIL" for a in assertions):
        return finish("FAIL", "Observable assertion failed")
    if any(a.status == "INCONCLUSIVE" for a in assertions) or not assertions:
        return finish("INCONCLUSIVE", "Insufficient observable evidence")
    return finish("PASS")
