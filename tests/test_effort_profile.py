"""The opt-in effort profile encodes the 2026-12-15 documentation and stays out of core."""

import json
import re
from collections import Counter
from pathlib import Path

import httpx
import pytest
from test_runner import run
from test_sibling_requests import body
from test_size_cases import wire

from deepseek_provider_verifier.catalog import load_cases
from deepseek_provider_verifier.cli import (
    _load_configuration,
    _manifest,
    _select_endpoints,
    main,
)
from deepseek_provider_verifier.planner import build_manifest
from deepseek_provider_verifier.runner import _request

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "configs/effort.example.toml"
PROFILE_ID = "deepseek-effort-2026-12-15-v1"
EFFORT_IDS = [f"A{i:02d}" for i in range(1, 11)] + [
    "B01",
    "B02",
    "B03",
    "B04",
    "B05",
    "T01",
    "T02",
]
DIAGNOSTIC_ONLY = {"A06", "A08", "A09", "A10"}
CHAT_ONLY = {"B01", "B02", "B03", "B04"}
RESPONSES_ONLY = {"B05"}


def templates():
    return {
        (t.protocol, t.id): t for t in load_cases(["chat", "responses"], EFFORT_IDS)
    }


def test_plan_reports_ceilings_and_passes_strict_preflight(capsys, monkeypatch):
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    assert (
        main(["plan", "--config", str(CONFIG), "--policy", "strict-contract-v1"]) == 0
    )
    plan = json.loads(capsys.readouterr().out)
    m = plan["manifest"]
    assert (len(m["cases"]), m["request_ceiling"], m["output_token_ceiling"]) == (
        38,
        138,
        59904,
    )
    assert plan["missing_prerequisites"] == ["DEEPSEEK_API_KEY"]
    assert plan["acceptance"]["facet_counts"] == {"required": 160}
    assert m["budgets"]["concurrency"] == 1 and m["budgets"]["retries"] == 0
    assert m["gates"] == ["chat_output_present", "responses_output_present"]
    assert {c["template_id"] for c in m["cases"]} == {"C01", *EFFORT_IDS}
    assert all(not c["stream"] for c in m["cases"] if c["template_id"] != "C01")


def test_effort_cases_stay_outside_every_other_shipped_selection():
    for path in (ROOT / "profiles").glob("*.json"):
        profile = json.loads(path.read_text())
        for preset in profile["presets"].values():
            selected = {
                *preset.get("case_ids", []),
                *preset.get("attached_assertion_case_ids", []),
            }
            if profile["id"] == PROFILE_ID:
                assert selected == {"C01", *EFFORT_IDS}
            else:
                assert not selected & set(EFFORT_IDS), path.name
    # Unselected catalogs never load them either.
    assert not {t.id for t in load_cases()} & set(EFFORT_IDS)


def test_new_rules_are_diagnostic_and_classified_for_calibration():
    _, profile = _load_configuration(CONFIG, None)
    full = json.loads(
        (ROOT / "profiles/deepseek-official-full-2026-09-22-v1.json").read_text()
    )
    controls = {
        r["id"]: r
        for r in full["rules"]
        if r["id"] in ("chat.output.present", "responses.output.present")
    }
    candidates = set()
    for r in profile.rules:
        if r.id in controls:
            # The functional control keeps its recorded two-model calibration.
            assert r.model_dump(mode="json") | {"retrieved_at": None} == controls[
                r.id
            ] | {"retrieved_at": None}
            assert r.gating and r.maturity == "calibrated"
            continue
        assert ".effort." in r.id and not r.gating and r.maturity == "diagnostic"
        assert r.retrieved_at.date().isoformat() == "2026-12-15"
        assert r.assertion_id == "case_oracle"
        (case_id,) = r.conditions["case_ids"]
        assert r.id == f"{r.protocol}.effort.{case_id.lower()}"
        if r.conditions["gate_candidate"]:
            candidates.add((r.protocol, case_id))
        if case_id.startswith("T"):
            assert r.evidence_status == "project-policy"
        else:
            assert r.evidence_status == "documented"
            assert r.source_url.path in (
                "/api/create-chat-completion/",
                "/api/create-response/",
            )
    expected = {
        (p, i)
        for p in ("chat", "responses")
        for i in EFFORT_IDS
        if i not in DIAGNOSTIC_ONLY
        and not (p == "responses" and i in CHAT_ONLY)
        and not (p == "chat" and i in RESPONSES_ONLY)
    }
    assert candidates == expected


def test_undocumented_values_are_explicit_calibration_placeholders():
    for (protocol, case_id), t in templates().items():
        if t.oracle.get("applicable") is False:
            assert (case_id in CHAT_ONLY and protocol == "responses") or (
                case_id in RESPONSES_ONLY and protocol == "chat"
            )
            continue
        siblings = t.oracle["siblings"]
        placeholders = [
            s
            for s in siblings
            if s["status"] is None or s.get("reasoning", False) is None
        ]
        if case_id in DIAGNOSTIC_ONLY:
            assert placeholders and all(s["pending"] for s in placeholders)
        else:
            assert not placeholders and all("pending" not in s for s in siblings)
            assert all(
                c["relation"] is not None for c in t.oracle.get("comparisons", [])
            )


def _sent(case, index):
    from deepseek_provider_verifier.records import Case, Endpoint

    variant = Case(
        id=f"{case.id}.{case.protocol}.{case.modes[0]}.nonstream",
        protocol=case.protocol,
        template_id=case.id,
        mode=case.modes[0],
        stream=False,
        rule_ids=case.rule_ids,
        steps=case.steps,
        required=True,
        max_requests=case.max_requests,
        max_output_tokens=case.max_output_tokens[case.modes[0]],
        oracle=case.oracle,
    )
    endpoint = Endpoint(
        name="x",
        base_url="https://api.deepseek.com",
        model="deepseek-flash",
        model_release="unknown",
        auth_none=True,
    )
    return _request(variant, endpoint, case.steps[index], [], {})


def test_documented_names_are_sent_verbatim_and_expected_to_be_accepted():
    """No case expects minimal/medium/xhigh/none to be rejected (2026-12-15 docs)."""
    documented = {"none", "low", "high", "max", "minimal", "medium", "xhigh"}
    seen = Counter()
    for (protocol, case_id), t in templates().items():
        if t.oracle.get("applicable") is False:
            continue
        for index, spec in enumerate(t.oracle["siblings"]):
            payload = _sent(t, index)
            value = (
                payload.get("reasoning_effort")
                if protocol == "chat"
                else (payload.get("reasoning") or {}).get("effort")
            )
            if value in documented:
                seen[value] += 1
                assert spec["status"] == 200, (protocol, case_id, spec["label"])
            elif value is not None:
                assert spec["status"] in (400, None), (protocol, case_id)
    assert set(seen) == documented


@pytest.mark.parametrize(
    "protocol,case_id,index,fields",
    [
        ("chat", "A03", 1, {"reasoning_effort": "minimal"}),
        ("chat", "A08", 0, {"reasoning_effort": 37}),
        ("chat", "A09", 0, {"reasoning_effort": "37"}),
        ("chat", "A10", 0, {"reasoning_effort": 0.5}),
        ("chat", "B01", 0, {}),
        (
            "chat",
            "B02",
            0,
            {"thinking": {"type": "disabled"}, "reasoning_effort": "high"},
        ),
        ("chat", "T01", 1, {"thinking": {"type": "disabled"}}),
        ("responses", "A05", 1, {"reasoning": {"effort": "xhigh"}}),
        ("responses", "B05", 0, {}),
        ("responses", "T02", 1, {"reasoning": {"effort": "none"}}),
    ],
)
def test_cases_send_exactly_the_stated_mode_fields(protocol, case_id, index, fields):
    payload = _sent(templates()[protocol, case_id], index)
    names = ("thinking", "reasoning_effort") if protocol == "chat" else ("reasoning",)
    assert {k: payload[k] for k in names if k in payload} == fields


@pytest.mark.parametrize("case_id,marker", [("T01", "<｜User｜>"), ("T02", "</think>")])
def test_marker_and_plain_requests_differ_only_in_same_length_lines(case_id, marker):
    for protocol in ("chat", "responses"):
        plain, marked = (s["content"] for s in templates()[protocol, case_id].steps)
        assert len(plain) == len(marked) and len(marker) == len("function")
        assert marked.count(marker) == 4 and plain.count("function") == 4
        assert marked.replace(marker, "function") == plain
        assert f"\n{marker}\n" in marked


# A synthetic provider that implements the documented rules, plus seeded faults.
DOCUMENTED = {
    "none": "none",
    "low": "low",
    "high": "high",
    "max": "max",
    "minimal": "low",
    "medium": "high",
    "xhigh": "high",
}
FAULTS = {
    "minimal_to_high": {"minimal": "high"},
    "medium_to_low": {"medium": "low"},
    "xhigh_to_max": {"xhigh": "max"},
}
# Synthetic, distinct effort-block sizes; the provider adds one in thinking mode.
LEVEL_TOKENS = {"low": 50, "high": 75, "max": 100}
MARKERS = ("<｜User｜>", "</think>")


def _text_tokens(content, literal):
    count = content.count("\n")
    for line in content.split("\n"):
        if not literal and line in MARKERS:
            count += 1
        else:
            count += len(re.findall(r"[A-Za-z]+|[^\sA-Za-z]+", line))
    return count


def provider(fault=None):
    mapping = DOCUMENTED | FAULTS.get(fault, {})
    if fault == "none_rejected":
        mapping.pop("none")
    if fault == "minimal_rejected":
        mapping.pop("minimal")

    def handler(request):
        payload = json.loads(request.content)
        chat = request.url.path.endswith("/chat/completions")
        protocol = "chat" if chat else "responses"
        if chat:
            thinking = payload.get("thinking")
            effort = payload.get("reasoning_effort")
            content = payload["messages"][-1]["content"]
        else:
            thinking = None
            reasoning = payload.get("reasoning")
            effort = reasoning.get("effort") if isinstance(reasoning, dict) else None
            content = payload["input"][-1]["content"]
        level = None
        if effort is not None:
            if isinstance(effort, str) and effort in mapping:
                level = mapping[effort]
            elif fault == "unknown_accepted":
                level = "high"
            else:
                return httpx.Response(400, json=body(protocol, "rejected"))
        if isinstance(thinking, dict) and fault != "type_ignored":
            on = thinking.get("type") == "enabled"
        elif level is None:
            on = fault != "default_off"
        else:
            on = level != "none"
        if on and level in (None, "none"):
            level = "high"
        tokens = _text_tokens(content, fault != "control_tokens")
        tokens += LEVEL_TOKENS[level] if on else 0
        value = body(protocol, "thinking" if on else "non_thinking", tokens)
        return wire(protocol, value, payload["stream"])

    return handler


def effort_manifest(promote):
    config, profile = _load_configuration(CONFIG, None)
    config = _select_endpoints(config, ["flash"])
    if promote:
        # Simulates a future calibration; the shipped rules stay diagnostic.
        profile = profile.model_copy(
            update={
                "rules": [
                    r.model_copy(update={"maturity": "calibrated", "gating": True})
                    if r.conditions.get("gate_candidate")
                    else r
                    for r in profile.rules
                ]
            }
        )
        preset = profile.presets["effort"]
        return build_manifest(
            config, profile, load_cases(config.run.protocols, preset.case_ids)
        )
    return _manifest(config, profile)


def statuses(result):
    by_status = {}
    for r in result.case_results:
        template, protocol = r.case_id.split(".")[:2]
        by_status.setdefault(r.status, set()).add((protocol, template))
    return by_status


def test_documented_behaviour_passes_every_gate_candidate_once_calibrated():
    requests = []
    handler = provider()

    def recorded(request):
        requests.append(request)
        return handler(request)

    m = effort_manifest(promote=True)
    result = run(m, recorded)
    found = statuses(result)
    assert result.counts == {"PASS": 25, "INCONCLUSIVE": 8, "SKIP": 5}
    assert found["INCONCLUSIVE"] == {
        (p, i) for p in ("chat", "responses") for i in DIAGNOSTIC_ONLY
    }
    assert found["SKIP"] == {("responses", i) for i in CHAT_ONLY} | {("chat", "B05")}
    # Skipped cases send nothing: 4 C01, 33 Chat and 27 Responses sibling
    # requests stay below the planned one-endpoint ceiling of 69.
    assert len(requests) == result.budget_usage["flash"] == 64
    assert m.request_ceiling == 69
    assert result.exit_code == 2  # Required diagnostics remain unmeasured gates.


def test_shipped_profile_measures_without_gating():
    result = run(effort_manifest(promote=False), provider())
    assert result.counts == {"PASS": 4, "INCONCLUSIVE": 29, "SKIP": 5}
    assert {
        r.case_id.split(".")[0] for r in result.case_results if r.status == "PASS"
    } == {"C01"}
    effort = [r for r in result.case_results if not r.case_id.startswith("C01")]
    assert not any(a.status == "FAIL" for r in effort for a in r.assertions)
    assert not any(a.gating for r in effort for a in r.assertions)
    assert result.exit_code == 2


@pytest.mark.parametrize(
    "fault,chat,responses",
    [
        ("minimal_to_high", {"A03", "B04"}, {"A03"}),
        ("minimal_rejected", {"A03", "B04"}, {"A03"}),
        ("medium_to_low", {"A04"}, {"A04"}),
        ("xhigh_to_max", {"A05"}, {"A05"}),
        ("unknown_accepted", {"A07"}, {"A07"}),
        ("default_off", {"B01"}, {"B05"}),
        ("type_ignored", {"A01", "B02", "B03"}, set()),
        ("none_rejected", {"A01", "B03"}, {"C01", "A01", "T01", "T02"}),
        ("control_tokens", {"T01", "T02"}, {"T01", "T02"}),
    ],
)
def test_each_documented_deviation_fails_its_cases(fault, chat, responses):
    result = run(effort_manifest(promote=True), provider(fault))
    failed = statuses(result).get("FAIL", set())
    assert failed == {("chat", i) for i in chat} | {("responses", i) for i in responses}
    # Undocumented values never fail: they only record observations.
    assert not failed & {(p, i) for p in ("chat", "responses") for i in DIAGNOSTIC_ONLY}
