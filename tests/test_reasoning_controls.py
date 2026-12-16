"""Explicit reasoning controls, without changing any existing request payload."""

import copy
import hashlib
import json
from pathlib import Path

import httpx
import pytest
from pydantic import ValidationError

from deepseek_provider_verifier.catalog import load_cases
from deepseek_provider_verifier.records import Case, CaseTemplate, Endpoint
from deepseek_provider_verifier.runner import _request

ROOT = Path(__file__).resolve().parents[1]
ENDPOINT = Endpoint(
    name="fixture",
    base_url="http://fixture.test/v1",
    model="fixture-model",
    model_release="synthetic",
    auth_none=True,
)
# Every case shipped before explicit reasoning controls existed (161fee6).
LEGACY_FILES = ("chat.jsonl", "responses.jsonl", "compatibility.jsonl")
LEGACY_TEMPLATES = 316
LEGACY_PAYLOADS = 993
LEGACY_DIGEST = "033b49e7597611ae36abbc7b3ad9fcade665bc83bab7c3b2ff1fb62e865b039d"


def _legacy_request(case, endpoint, recipe, history, options):
    """Verbatim request construction from 161fee6, before reasoning controls."""
    content = recipe.get("content")
    if recipe.get("kind") == "user" and content is not None:
        history.append({"role": "user", "content": content})
    options.update(copy.deepcopy(recipe.get("request", {})))
    key = "messages" if case.protocol == "chat" else "input"
    payload = {key: copy.deepcopy(history), **copy.deepcopy(options)}
    payload.update(model=endpoint.model, stream=case.stream)
    if case.protocol == "chat":
        payload.update(
            max_tokens=case.max_output_tokens,
            thinking={"type": "enabled" if case.mode == "thinking" else "disabled"},
        )
        payload.pop("max_completion_tokens", None)
        payload.pop("max_output_tokens", None)
        if case.mode == "thinking":
            payload["reasoning_effort"] = "high"
        else:
            payload.pop("reasoning_effort", None)
    else:
        payload.update(
            max_output_tokens=case.max_output_tokens,
            reasoning={"effort": "high" if case.mode == "thinking" else "none"},
            store=False,
        )
        payload.pop("max_tokens", None)
        payload.pop("max_completion_tokens", None)
    return payload


def _legacy_templates():
    ids = []
    for name in LEGACY_FILES:
        for line in (ROOT / "cases" / name).read_text().splitlines():
            if line.strip():
                ids.append(json.loads(line)["id"])
    descriptors = json.loads((ROOT / "cases/depth-descriptors.json").read_text())
    ids += [d["id"] for d in descriptors["cases"]]
    return load_cases(["chat", "responses"], list(dict.fromkeys(ids)))


def _variants(template):
    for mode in template.modes:
        for stream in template.streams:
            yield Case(
                id=f"{template.id}.{template.protocol}.{mode}.{stream}",
                protocol=template.protocol,
                template_id=template.id,
                mode=mode,
                stream=stream,
                rule_ids=template.rule_ids,
                steps=template.steps,
                required=template.required,
                max_requests=template.max_requests,
                max_output_tokens=template.max_output_tokens[mode],
                oracle=template.oracle,
            )


def _wire(payload):
    return httpx.Request("POST", "http://fixture.test/v1", json=payload).content


def test_existing_case_payloads_are_byte_for_byte_unchanged():
    templates = _legacy_templates()
    digest = hashlib.sha256()
    count = 0
    for template in templates:
        for case in _variants(template):
            current_state, legacy_state = ([], {}), ([], {})
            for index, step in enumerate(case.steps):
                body = _wire(_request(case, ENDPOINT, step, *current_state))
                assert body == _wire(
                    _legacy_request(case, ENDPOINT, step, *legacy_state)
                ), (case.id, index)
                digest.update(
                    case.id.encode()
                    + b"\0"
                    + str(index).encode()
                    + b"\0"
                    + body
                    + b"\0"
                )
                count += 1
    assert (len(templates), count) == (LEGACY_TEMPLATES, LEGACY_PAYLOADS)
    # Pinned from the unmodified runner at 161fee6 over the same enumeration.
    assert digest.hexdigest() == LEGACY_DIGEST


def test_existing_cases_never_use_explicit_controls_or_sibling_execution():
    for template in _legacy_templates():
        assert template.oracle.get("kind") != "sibling_requests"
        assert all("reasoning_controls" not in step for step in template.steps)


def case(protocol, mode, controls=None, steps=None):
    step = {"kind": "user", "content": "Reply with only the word amber."}
    if controls is not None:
        step["reasoning_controls"] = controls
    return Case(
        id=f"X01.{protocol}.{mode}.nonstream",
        protocol=protocol,
        template_id="X01",
        mode=mode,
        stream=False,
        rule_ids=["fixture"],
        steps=steps or [step],
        required=True,
        max_requests=len(steps or [step]),
        max_output_tokens=256,
        oracle={"kind": "structure"},
    )


@pytest.mark.parametrize("mode", ["thinking", "non_thinking"])
@pytest.mark.parametrize(
    "controls",
    [
        {},
        {"reasoning_effort": "minimal"},
        {"reasoning_effort": "medium"},
        {"reasoning_effort": "xhigh"},
        {"reasoning_effort": "ultra"},
        {"reasoning_effort": "turbo"},
        {"reasoning_effort": "none"},
        {"reasoning_effort": 37},
        {"reasoning_effort": "37"},
        {"reasoning_effort": 0.5},
        {"thinking": None},
        {"thinking": {"type": "disabled"}, "reasoning_effort": "high"},
        {"thinking": {"type": "enabled"}, "reasoning_effort": "none"},
    ],
)
def test_chat_controls_are_sent_exactly_and_absent_fields_are_omitted(mode, controls):
    c = case("chat", mode, controls)
    payload = _request(c, ENDPOINT, c.steps[0], [], {})
    sent = {k: payload[k] for k in ("thinking", "reasoning_effort") if k in payload}
    assert sent == controls
    assert type(payload.get("reasoning_effort")) is type(
        controls.get("reasoning_effort")
    )
    assert payload["max_tokens"] == 256 and payload["model"] == "fixture-model"
    assert "reasoning" not in payload


@pytest.mark.parametrize("mode", ["thinking", "non_thinking"])
@pytest.mark.parametrize(
    "controls",
    [
        {},
        {"reasoning": None},
        {"reasoning": {}},
        {"reasoning": {"effort": "minimal"}},
        {"reasoning": {"effort": "xhigh"}},
        {"reasoning": {"effort": 37}},
        {"reasoning": {"effort": "HIGH"}},
    ],
)
def test_responses_controls_are_sent_exactly_and_absent_fields_are_omitted(
    mode, controls
):
    c = case("responses", mode, controls)
    payload = _request(c, ENDPOINT, c.steps[0], [], {})
    assert {k: payload[k] for k in ("reasoning",) if k in payload} == controls
    assert payload["store"] is False and payload["max_output_tokens"] == 256
    assert "thinking" not in payload and "reasoning_effort" not in payload


@pytest.mark.parametrize("protocol", ["chat", "responses"])
def test_controls_apply_to_their_own_step_only(protocol):
    steps = [
        {
            "kind": "user",
            "content": "first",
            "reasoning_controls": {"reasoning_effort": "minimal"}
            if protocol == "chat"
            else {"reasoning": {"effort": "minimal"}},
        },
        {"kind": "user", "content": "second"},
    ]
    c = case(protocol, "thinking", steps=steps)
    history, options = [], {}
    _request(c, ENDPOINT, steps[0], history, options)
    second = _request(c, ENDPOINT, steps[1], history, options)
    legacy = _legacy_request(c, ENDPOINT, steps[1], [history[0]], {})
    assert _wire(second) == _wire(legacy)


@pytest.mark.parametrize(
    "protocol,controls",
    [
        ("chat", {"reasoning": {"effort": "low"}}),
        ("chat", {"max_tokens": 4}),
        ("responses", {"reasoning_effort": "low"}),
        ("responses", {"thinking": {"type": "enabled"}}),
        ("chat", ["reasoning_effort", "low"]),
        ("chat", "low"),
    ],
)
def test_controls_outside_the_protocol_reasoning_fields_are_rejected(
    protocol, controls
):
    with pytest.raises(ValidationError, match="reasoning_controls"):
        case(protocol, "thinking", controls)


@pytest.mark.parametrize(
    "protocol,request_options",
    [
        ("chat", {"reasoning_effort": "low"}),
        ("chat", {"thinking": {"type": "enabled"}}),
        ("responses", {"reasoning": {"effort": "low"}}),
    ],
)
def test_controlled_fields_cannot_also_appear_in_request_options(
    protocol, request_options
):
    step = {
        "kind": "user",
        "content": "x",
        "request": request_options,
        "reasoning_controls": {},
    }
    with pytest.raises(ValidationError, match="reasoning_controls"):
        CaseTemplate(
            id="X02",
            protocol=protocol,
            modes=["thinking"],
            streams=[False],
            rule_ids=["fixture"],
            steps=[step],
            required=True,
            max_requests=1,
            max_output_tokens={"thinking": 256},
            oracle={"kind": "structure"},
        )
