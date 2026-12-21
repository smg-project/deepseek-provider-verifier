"""Independent sibling requests compared by status, reasoning and prompt tokens.

Responses come from tests/fixtures/siblings/synthetic-bodies.json. Those bodies
are synthetic placeholders, never official captures; each test sets the
prompt-side token count it needs.
"""

import copy
import json
from pathlib import Path

import httpx
import pytest
from pydantic import ValidationError
from test_acceptance_facets import observed  # noqa: F401
from test_assertions import rule
from test_runner import run

from deepseek_provider_verifier.acceptance_facets import derive_facets
from deepseek_provider_verifier.cli import _run_context
from deepseek_provider_verifier.planner import build_manifest
from deepseek_provider_verifier.records import (
    CaseTemplate,
    Config,
    Endpoint,
    Profile,
    ProfilePreset,
    RunSettings,
)

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = json.loads(
    (ROOT / "tests/fixtures/siblings/synthetic-bodies.json").read_text()
)
PROMPT = "Reply with only the word amber."


def test_fixture_bodies_are_labelled_synthetic():
    assert FIXTURES["provenance"].startswith("SYNTHETIC.")
    assert "Not captured from DeepSeek" in FIXTURES["provenance"]


def body(protocol, kind, prompt_tokens=None, **usage):
    value = copy.deepcopy(FIXTURES[protocol][kind])
    if prompt_tokens is not None:
        counts = value["usage"]
        prompt, output = (
            ("prompt_tokens", "completion_tokens")
            if protocol == "chat"
            else ("input_tokens", "output_tokens")
        )
        counts[prompt] = prompt_tokens
        counts["total_tokens"] = prompt_tokens + counts[output]
        counts.update(usage)
    return value


def effort(protocol, value):
    return (
        {"reasoning_effort": value}
        if protocol == "chat"
        else {"reasoning": {"effort": value}}
    )


def step(protocol, value, content=PROMPT):
    return {
        "kind": "user",
        "content": content,
        "reasoning_controls": {} if value is None else effort(protocol, value),
    }


def sibling_manifest(protocol, steps, oracle, *, calibrated=True, mode="thinking"):
    r = rule(
        id="sibling",
        protocol=protocol,
        assertion_id="case_oracle",
        maturity="calibrated" if calibrated else "diagnostic",
        gating=calibrated,
    )
    profile = Profile(
        id="synthetic",
        models=["synthetic-fixture-model"],
        rules=[r],
        presets={
            "siblings": ProfilePreset(
                max_requests_per_protocol=10,
                max_requests_per_endpoint=10,
                max_total_requests=10,
                max_requests_per_conversation=4,
                max_retries=0,
                concurrency=1,
                case_deadline_seconds=300,
                mode_max_output_tokens={"non_thinking": 256, "thinking": 512},
            )
        },
    )
    config = Config(
        run=RunSettings(
            profile=profile.id,
            suite="siblings",
            protocols=[protocol],
            max_attempts_per_endpoint=10,
        ),
        endpoints={
            "candidate": Endpoint(
                name="candidate",
                base_url="http://fixture.test/v1",
                model="synthetic-fixture-model",
                model_release="synthetic-v1",
                api_key_env="FIXTURE_KEY",
            )
        },
    )
    template = CaseTemplate(
        id="X01",
        protocol=protocol,
        modes=[mode],
        streams=[False],
        rule_ids=[r.id],
        steps=steps,
        required=True,
        max_requests=len(steps),
        max_output_tokens={mode: 256},
        oracle=oracle,
    )
    return build_manifest(config, profile, [template])


def alias_case(protocol, **kwargs):
    """minimal must count like low, and low must differ from high."""
    return sibling_manifest(
        protocol,
        [step(protocol, "low"), step(protocol, "minimal"), step(protocol, "high")],
        {
            "kind": "sibling_requests",
            "siblings": [
                {"label": "low", "status": 200, "reasoning": True},
                {"label": "minimal", "status": 200, "reasoning": True},
                {"label": "high", "status": 200, "reasoning": True},
            ],
            "comparisons": [
                {
                    "metric": "prompt_tokens",
                    "relation": "equal",
                    "left": "minimal",
                    "right": "low",
                    "distinct_from": ["high"],
                }
            ],
        },
        **kwargs,
    )


def serve(protocol, replies, requests=None):
    """Reply to the n-th request with replies[n] = (status, kind, prompt_tokens)."""
    sent = [] if requests is None else requests

    def handler(request):
        sent.append(json.loads(request.content))
        status, kind, tokens, *usage = replies[len(sent) - 1]
        return httpx.Response(
            status, json=body(protocol, kind, tokens, **(usage[0] if usage else {}))
        )

    return handler


def outcome(result):
    (case,) = result.case_results
    return case, {
        a.id: [x.status for x in case.assertions if x.id == a.id]
        for a in case.assertions
    }


@pytest.mark.parametrize("protocol", ["chat", "responses"])
def test_siblings_are_independent_requests_with_their_own_controls(protocol):
    m = alias_case(protocol)
    requests = []
    result = run(
        m,
        serve(
            protocol,
            [(200, "thinking", 20), (200, "thinking", 20), (200, "thinking", 25)],
            requests,
        ),
    )
    key = "messages" if protocol == "chat" else "input"
    assert [r[key] for r in requests] == [[{"role": "user", "content": PROMPT}]] * 3
    if protocol == "chat":
        assert [r["reasoning_effort"] for r in requests] == ["low", "minimal", "high"]
        assert all("thinking" not in r for r in requests)
    else:
        assert [r["reasoning"] for r in requests] == [
            {"effort": "low"},
            {"effort": "minimal"},
            {"effort": "high"},
        ]
    assert result.budget_usage == {"candidate": 3}
    case, statuses = outcome(result)
    assert case.status == "PASS" and result.exit_code == 0
    assert statuses["SIBLING_HTTP_STATUS"] == ["PASS"] * 3
    assert statuses["SIBLING_REASONING"] == ["PASS"] * 3
    assert statuses["SIBLING_PROMPT_TOKENS"] == ["PASS"]
    comparison = next(a for a in case.assertions if a.id == "SIBLING_PROMPT_TOKENS")
    assert comparison.observed["prompt_tokens"] == {
        "minimal": 20,
        "low": 20,
        "high": 25,
    }
    assert comparison.gating


@pytest.mark.parametrize("protocol", ["chat", "responses"])
@pytest.mark.parametrize(
    "replies,status,failed,inconclusive",
    [
        # minimal counted like high: the alias was mapped to the wrong level.
        (
            [(200, "thinking", 20), (200, "thinking", 25), (200, "thinking", 25)],
            "FAIL",
            {"SIBLING_PROMPT_TOKENS"},
            set(),
        ),
        # low and high count alike, so equality cannot tell the levels apart.
        (
            [(200, "thinking", 20), (200, "thinking", 20), (200, "thinking", 20)],
            "INCONCLUSIVE",
            set(),
            {"SIBLING_PROMPT_TOKENS"},
        ),
        # minimal was served without thinking.
        (
            [(200, "thinking", 20), (200, "non_thinking", 20), (200, "thinking", 25)],
            "FAIL",
            {"SIBLING_REASONING"},
            set(),
        ),
        # minimal was rejected: no comparison is possible.
        (
            [(200, "thinking", 20), (400, "rejected", None), (200, "thinking", 25)],
            "FAIL",
            {"SIBLING_HTTP_STATUS"},
            {"SIBLING_PROMPT_TOKENS"},
        ),
    ],
)
def test_alias_comparison_outcomes(protocol, replies, status, failed, inconclusive):
    requests = []
    result = run(alias_case(protocol), serve(protocol, replies, requests))
    assert len(requests) == 3, "a rejected sibling must not stop later siblings"
    case, _ = outcome(result)
    assert case.status == status
    assert {a.id for a in case.assertions if a.status == "FAIL"} == failed
    assert {a.id for a in case.assertions if a.status == "INCONCLUSIVE"} == (
        inconclusive
    )


@pytest.mark.parametrize("protocol", ["chat", "responses"])
def test_diagnostic_rules_keep_measurements_but_never_gate(protocol):
    result = run(
        alias_case(protocol, calibrated=False),
        serve(
            protocol,
            [(200, "thinking", 20), (200, "thinking", 25), (200, "thinking", 25)],
        ),
    )
    case, _ = outcome(result)
    assert case.status == "INCONCLUSIVE" and result.exit_code == 2
    assert "calibration" in case.reason
    assert any(
        a.id == "SIBLING_PROMPT_TOKENS" and a.status == "FAIL" and not a.gating
        for a in case.assertions
    )


@pytest.mark.parametrize("protocol", ["chat", "responses"])
@pytest.mark.parametrize("status", [401, 402, 403, 408, 429, 500, 503])
def test_infrastructure_failures_stop_the_case_as_error(protocol, status):
    requests = []
    result = run(
        alias_case(protocol),
        serve(protocol, [(status, "rejected", None)] * 3, requests),
    )
    assert len(requests) == 1
    case, _ = outcome(result)
    assert case.status == "ERROR" and not case.completed


@pytest.mark.parametrize("protocol", ["chat", "responses"])
def test_transport_failure_stops_the_case_as_error(protocol):
    calls = []

    def handler(request):
        calls.append(request)
        raise httpx.ConnectError("synthetic connection failure")

    case, _ = outcome(run(alias_case(protocol), handler))
    assert len(calls) == 1 and case.status == "ERROR"


def rejection_case(protocol, expected):
    return sibling_manifest(
        protocol,
        [step(protocol, "turbo"), step(protocol, "HIGH")],
        {
            "kind": "sibling_requests",
            "siblings": [
                {"label": "turbo", "status": expected},
                {"label": "HIGH", "status": expected},
            ]
            if expected is not None
            else [
                {"label": "turbo", "status": None, "pending": "record status"},
                {"label": "HIGH", "status": None, "pending": "record status"},
            ],
        },
        mode="non_thinking",
    )


@pytest.mark.parametrize("protocol", ["chat", "responses"])
@pytest.mark.parametrize(
    "expected,replies,status",
    [
        (400, [(400, "rejected", None)] * 2, "PASS"),
        (400, [(400, "rejected", None), (200, "thinking", 20)], "FAIL"),
        (400, [(422, "rejected", None)] * 2, "FAIL"),
        (None, [(400, "rejected", None), (200, "thinking", 20)], "INCONCLUSIVE"),
    ],
)
def test_expected_status_and_calibration_placeholder(
    protocol, expected, replies, status
):
    requests = []
    result = run(rejection_case(protocol, expected), serve(protocol, replies, requests))
    case, _ = outcome(result)
    assert len(requests) == 2 and case.status == status
    observed_statuses = [
        a.observed for a in case.assertions if a.id == "SIBLING_HTTP_STATUS"
    ]
    assert [o["status_code"] for o in observed_statuses] == [r[0] for r in replies]
    assert [o["expected"] for o in observed_statuses] == [expected] * 2


def reasoning_case(protocol, expected):
    return sibling_manifest(
        protocol,
        [step(protocol, "none")],
        {
            "kind": "sibling_requests",
            "siblings": [{"label": "none", "status": 200, "reasoning": expected}]
            if expected is not None
            else [
                {
                    "label": "none",
                    "status": 200,
                    "reasoning": None,
                    "pending": "record reasoning",
                }
            ],
        },
        mode="non_thinking",
    )


@pytest.mark.parametrize("protocol", ["chat", "responses"])
@pytest.mark.parametrize(
    "expected,reply,status",
    [
        (False, (200, "non_thinking", 10), "PASS"),
        (False, (200, "thinking", 10), "FAIL"),
        # Hidden reasoning still counts as thinking when it is reported.
        (False, (200, "non_thinking", 10, {"reasoning_tokens": 3}), "FAIL"),
        (True, (200, "non_thinking", 10), "FAIL"),
        (None, (200, "thinking", 10), "INCONCLUSIVE"),
    ],
)
def test_reasoning_expectation(protocol, expected, reply, status):
    if len(reply) == 4:
        details = (
            "completion_tokens_details"
            if protocol == "chat"
            else "output_tokens_details"
        )
        reply = (*reply[:3], {details: reply[3]})
    case, _ = outcome(run(reasoning_case(protocol, expected), serve(protocol, [reply])))
    assert case.status == status
    check = next(a for a in case.assertions if a.id == "SIBLING_REASONING")
    assert check.observed["expected"] is expected


def marker_case(protocol, relation=("exceeds", 1)):
    marker = "\n".join(["<｜User｜>"] * 4)
    plain = "\n".join(["function"] * 4)
    comparison = {"metric": "prompt_tokens", "left": "marker", "right": "plain"}
    if relation is None:
        comparison.update(relation=None, pending="record the difference")
    else:
        comparison.update(relation=relation[0], by_more_than=relation[1])
    return sibling_manifest(
        protocol,
        [
            {"kind": "user", "content": f"Sample:\n{plain}\n{PROMPT}"},
            {"kind": "user", "content": f"Sample:\n{marker}\n{PROMPT}"},
        ],
        {
            "kind": "sibling_requests",
            "siblings": [
                {"label": "plain", "status": 200},
                {"label": "marker", "status": 200},
            ],
            "comparisons": [comparison],
        },
        mode="non_thinking",
    )


@pytest.mark.parametrize("protocol", ["chat", "responses"])
@pytest.mark.parametrize(
    "plain,marker,status",
    [(30, 42, "PASS"), (30, 32, "PASS"), (30, 31, "FAIL"), (30, 30, "FAIL")],
)
def test_literal_marker_must_raise_prompt_tokens_by_more_than_one(
    protocol, plain, marker, status
):
    requests = []
    m = marker_case(protocol)
    result = run(
        m,
        serve(
            protocol,
            [(200, "non_thinking", plain), (200, "non_thinking", marker)],
            requests,
        ),
    )
    # Without controls, sibling steps keep the case mode's request defaults.
    if protocol == "chat":
        assert all(r["thinking"] == {"type": "disabled"} for r in requests)
        assert all("reasoning_effort" not in r for r in requests)
    else:
        assert all(r["reasoning"] == {"effort": "none"} for r in requests)
    case, _ = outcome(result)
    assert case.status == status
    comparison = next(a for a in case.assertions if a.id == "SIBLING_PROMPT_TOKENS")
    assert comparison.observed["difference"] == marker - plain


@pytest.mark.parametrize("protocol", ["chat", "responses"])
def test_record_only_comparison_is_a_calibration_placeholder(protocol):
    case, _ = outcome(
        run(
            marker_case(protocol, relation=None),
            serve(protocol, [(200, "non_thinking", 30), (200, "non_thinking", 40)]),
        )
    )
    comparison = next(a for a in case.assertions if a.id == "SIBLING_PROMPT_TOKENS")
    assert comparison.status == "INCONCLUSIVE"
    assert comparison.observed["difference"] == 10
    assert case.status == "INCONCLUSIVE"


@pytest.mark.parametrize("protocol", ["chat", "responses"])
def test_missing_usage_fails_usage_and_leaves_comparison_unmeasured(protocol):
    sent = []

    def handler(request):
        sent.append(request)
        value = body(protocol, "non_thinking", 30)
        if len(sent) == 2:
            del value["usage"]
        return httpx.Response(200, json=value)

    case, _ = outcome(run(marker_case(protocol), handler))
    assert case.status == "FAIL"
    usage = [a for a in case.assertions if a.id == "SIBLING_USAGE"]
    assert [a.status for a in usage] == ["PASS", "FAIL"]
    comparison = next(a for a in case.assertions if a.id == "SIBLING_PROMPT_TOKENS")
    assert comparison.status == "INCONCLUSIVE"


@pytest.mark.parametrize("protocol", ["chat", "responses"])
def test_accepted_siblings_keep_structural_protocol_checks(protocol):
    sent = []

    def handler(request):
        sent.append(request)
        value = body(protocol, "non_thinking", 30 + len(sent) * 10)
        if len(sent) == 2:
            value.pop("id")
        return httpx.Response(200, json=value)

    case, _ = outcome(run(marker_case(protocol), handler))
    assert case.status == "FAIL"
    envelope = [a for a in case.assertions if a.id == "RESPONSE_ENVELOPE"]
    assert [a.status for a in envelope] == ["PASS", "FAIL"]
    assert envelope[1].reason.startswith("marker: ")


@pytest.mark.parametrize("protocol", ["chat", "responses"])
def test_expected_rejection_is_not_a_protocol_facet_failure(protocol, observed):  # noqa: F811
    m = rejection_case(protocol, 400)
    result = run(m, serve(protocol, [(400, "rejected", None)] * 2))
    result = result.model_copy(update={"report": _run_context(m, result, "verified")})
    facets = {f.name: f.status for f in derive_facets(m, result, observed)}
    assert facets == {"protocol": "PASS", "raw_contract": "PASS"}


GOOD_ORACLE = {
    "kind": "sibling_requests",
    "siblings": [
        {"label": "low", "status": 200, "reasoning": True},
        {"label": "minimal", "status": 200, "reasoning": True},
    ],
    "comparisons": [
        {
            "metric": "prompt_tokens",
            "relation": "equal",
            "left": "minimal",
            "right": "low",
        }
    ],
}


def _template(oracle, steps=None):
    return CaseTemplate(
        id="X03",
        protocol="chat",
        modes=["thinking"],
        streams=[False],
        rule_ids=["fixture"],
        steps=steps
        or [
            {"kind": "user", "content": PROMPT},
            {"kind": "user", "content": PROMPT},
        ],
        required=True,
        max_requests=2,
        max_output_tokens={"thinking": 256},
        oracle=oracle,
    )


def test_valid_sibling_oracle_is_accepted():
    _template(GOOD_ORACLE)


def _mutated(path, value):
    oracle = copy.deepcopy(GOOD_ORACLE)
    target = oracle
    for key in path[:-1]:
        target = target[key]
    if value is KeyError:
        del target[path[-1]]
    else:
        target[path[-1]] = value
    return oracle


@pytest.mark.parametrize(
    "oracle",
    [
        _mutated(["siblings"], GOOD_ORACLE["siblings"][:1]),
        _mutated(["siblings", 1, "label"], "low"),
        _mutated(["siblings", 1, "label"], ""),
        _mutated(["siblings", 1, "status"], KeyError),
        _mutated(["siblings", 1, "status"], "200"),
        _mutated(["siblings", 1, "status"], None),
        _mutated(["siblings", 1, "reasoning"], None),
        _mutated(["siblings", 1, "reasoning"], "yes"),
        _mutated(["siblings", 1, "pending"], "nothing is pending"),
        _mutated(["siblings", 1, "extra"], True),
        _mutated(["comparisons", 0, "right"], "high"),
        _mutated(["comparisons", 0, "right"], "minimal"),
        _mutated(["comparisons", 0, "metric"], "completion_tokens"),
        _mutated(["comparisons", 0, "relation"], "less"),
        _mutated(["comparisons", 0, "relation"], None),
        _mutated(["comparisons", 0, "relation"], KeyError),
        _mutated(["comparisons", 0, "distinct_from"], ["low"]),
        _mutated(["comparisons", 0, "distinct_from"], ["max"]),
        _mutated(["comparisons", 0, "by_more_than"], 1),
        _mutated(["comparisons"], "none"),
        _mutated(["status_class"], 4),
    ],
)
def test_invalid_sibling_oracles_are_rejected(oracle):
    with pytest.raises(ValidationError, match="sibling"):
        _template(oracle)


@pytest.mark.parametrize(
    "comparison",
    [
        {"metric": "prompt_tokens", "relation": "exceeds", "left": "a", "right": "b"},
        {
            "metric": "prompt_tokens",
            "relation": "exceeds",
            "left": "a",
            "right": "b",
            "by_more_than": -1,
        },
        {
            "metric": "prompt_tokens",
            "relation": "exceeds",
            "left": "a",
            "right": "b",
            "by_more_than": 1,
            "distinct_from": [],
        },
    ],
)
def test_invalid_exceeds_comparisons_are_rejected(comparison):
    oracle = {
        "kind": "sibling_requests",
        "siblings": [{"label": "a", "status": 200}, {"label": "b", "status": 200}],
        "comparisons": [comparison],
    }
    with pytest.raises(ValidationError, match="sibling"):
        _template(oracle)


@pytest.mark.parametrize(
    "bad_step",
    [
        {"kind": "continue"},
        {"kind": "user"},
        {"kind": "user", "content": PROMPT, "replay_from": 0},
        {"kind": "user", "content": PROMPT, "mutation": "omit_reasoning"},
    ],
)
def test_sibling_steps_must_be_independent_user_requests(bad_step):
    with pytest.raises(ValidationError, match="sibling"):
        _template(GOOD_ORACLE, steps=[{"kind": "user", "content": PROMPT}, bad_step])


def test_sibling_steps_may_carry_content_part_lists():
    # Vision siblings send part lists so that only the image differs.
    parts = [{"type": "text", "text": PROMPT}]
    _template(
        GOOD_ORACLE,
        steps=[{"kind": "user", "content": parts}, {"kind": "user", "content": parts}],
    )


@pytest.mark.parametrize("content", [[], "", {"type": "text", "text": PROMPT}, 42])
def test_sibling_content_must_be_nonempty_text_or_parts(content):
    with pytest.raises(ValidationError, match="sibling"):
        _template(
            GOOD_ORACLE,
            steps=[
                {"kind": "user", "content": PROMPT},
                {"kind": "user", "content": content},
            ],
        )
