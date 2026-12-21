"""The opt-in vision profile: generated images, as run (diagnostic) and once calibrated."""

import base64
import json
import math
import re
import struct
from pathlib import Path

import httpx
import pytest
from test_effort_profile import statuses
from test_runner import run
from test_sibling_requests import body
from test_size_cases import wire

from deepseek_provider_verifier.catalog import load_cases
from deepseek_provider_verifier.cli import _load_configuration, _select_endpoints, main
from deepseek_provider_verifier.config import load_profile
from deepseek_provider_verifier.planner import build_manifest
from deepseek_provider_verifier.vision_fixtures import FIXTURE_PREFIX, data_url

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "configs/vision.example.toml"
V1 = ROOT / "profiles/deepseek-vision-2026-12-21-v1.json"
VISION_IDS = [f"V{i:02d}" for i in range(1, 10)]
PROTOCOLS = ("chat", "responses")
IMAGE_PART = {"chat": "image_url", "responses": "input_image"}
TEXT_PART = {"chat": "text", "responses": "input_text"}


def templates():
    return {(t.protocol, t.id): t for t in load_cases(list(PROTOCOLS), VISION_IDS)}


def image_urls(content):
    if not isinstance(content, list):
        return []
    return [
        p["image_url"]["url"] if p["type"] == "image_url" else p["image_url"]
        for p in content
        if p.get("type") in ("image_url", "input_image")
    ]


def test_plan_reports_ceilings_and_passes_strict_preflight(capsys, monkeypatch):
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    assert (
        main(["plan", "--config", str(CONFIG), "--policy", "strict-contract-v1"]) == 0
    )
    plan = json.loads(capsys.readouterr().out)
    m = plan["manifest"]
    assert (len(m["cases"]), m["request_ceiling"]) == (34, 48)
    assert plan["missing_prerequisites"] == ["DEEPSEEK_API_KEY"]
    assert m["budgets"]["concurrency"] == 1 and m["budgets"]["retries"] == 0
    assert m["profile_snapshot"]["id"] == "deepseek-vision-2026-12-21-v1"
    assert {c["template_id"] for c in m["cases"]} == {"C01", *VISION_IDS}
    # Each case states its own output limit; only V01 and V02 also run thinking.
    thinking = {c["template_id"] for c in m["cases"] if c["mode"] == "thinking"}
    assert thinking == {"V01", "V02"}


def test_vision_cases_stay_outside_every_other_shipped_selection():
    for path in (ROOT / "profiles").glob("*.json"):
        profile = json.loads(path.read_text())
        for preset in profile["presets"].values():
            selected = {
                *preset.get("case_ids", []),
                *preset.get("attached_assertion_case_ids", []),
            }
            if profile["id"].startswith("deepseek-vision-"):
                assert selected == {"C01", *VISION_IDS}
            else:
                assert not selected & set(VISION_IDS), path.name
    assert not {t.id for t in load_cases()} & set(VISION_IDS)


def test_parts_follow_each_protocols_documented_shape():
    found = templates()
    assert set(found) == {(p, i) for p in PROTOCOLS for i in VISION_IDS}
    for (protocol, case_id), template in found.items():
        steps = json.dumps([s for s in template.steps])
        assert FIXTURE_PREFIX not in steps
        for step in template.steps:
            messages = step.get("request", {}).get(
                "messages" if protocol == "chat" else "input",
                [{"role": "user", "content": step.get("content")}],
            )
            for message in messages:
                content = message.get("content", message.get("output"))
                if not isinstance(content, list):
                    continue
                kinds = {p["type"] for p in content}
                assert kinds <= {IMAGE_PART[protocol], TEXT_PART[protocol]}, case_id


def test_token_siblings_differ_only_in_images():
    for protocol in PROTOCOLS:
        steps = templates()[protocol, "V06"].steps
        contents = [s["content"] for s in steps]
        assert all(isinstance(c, list) for c in contents)
        assert [len(image_urls(c)) for c in contents] == [0, 1, 2]
        texts = [[p for p in c if p["type"] == TEXT_PART[protocol]] for c in contents]
        assert texts[0] == texts[1] == texts[2]


def test_size_siblings_differ_only_in_image_size():
    for protocol in PROTOCOLS:
        contents = [s["content"] for s in templates()[protocol, "V08"].steps]
        texts = [[p for p in c if p["type"] == TEXT_PART[protocol]] for c in contents]
        assert all(t == texts[0] for t in texts)
        sizes = [_size(image_urls(c)[0]) for c in contents]
        assert sizes == [(n, n) for n in (64, 256, 1024, 1400, 2000)]


def test_tool_result_case_returns_the_image_from_the_tool():
    chat, responses = (templates()[p, "V09"].steps[0]["request"] for p in PROTOCOLS)
    assert [m["role"] for m in chat["messages"]] == ["user", "assistant", "tool"]
    assert image_urls(chat["messages"][2]["content"])
    assert [i.get("type", "message") for i in responses["input"]] == [
        "message",
        "function_call",
        "function_call_output",
    ]
    assert image_urls(responses["input"][2]["output"])
    assert chat["tool_choice"] == responses["tool_choice"] == "none"


def test_rejection_case_puts_only_an_image_in_the_assistant_message():
    for protocol, key in (("chat", "messages"), ("responses", "input")):
        (step,) = templates()[protocol, "V07"].steps
        roles = [m["role"] for m in step["request"][key]]
        assert roles == ["user", "assistant", "user"]
        (part,) = step["request"][key][1]["content"]
        assert part["type"] == IMAGE_PART[protocol]


def test_v1_as_run_is_diagnostic_and_labeled():
    profile = load_profile(V1)
    assert profile.models == ["deepseek-flash"]
    effort = json.loads(
        (ROOT / "profiles/deepseek-effort-2026-12-15-v1.json").read_text()
    )
    controls = {
        r["id"]: r
        for r in effort["rules"]
        if r["id"] in ("chat.output.present", "responses.output.present")
    }
    seen = set()
    for r in profile.rules:
        if r.id in controls:
            assert r.model_dump(mode="json") == controls[r.id]
            continue
        (case_id,) = r.conditions["case_ids"]
        assert r.id == f"{r.protocol}.vision.{case_id.lower()}"
        assert r.assertion_id == "case_oracle" and r.conditions["gate_candidate"]
        assert not r.gating and r.maturity == "diagnostic"
        # Token growth and assistant-image rejection are documented; the exact
        # answers are expectations about fixtures this project drew.
        documented = case_id in ("V06", "V07", "V08")
        assert r.evidence_status == ("documented" if documented else "project-policy")
        assert (r.source_url.path == "/guides/vision/") == documented
        seen.add((r.protocol, case_id))
    assert seen == {(p, i) for p in PROTOCOLS for i in VISION_IDS}


# A synthetic provider that reads the generated images, plus seeded faults.
FIXTURES = {
    data_url(f): f
    for f in ("solid:red", "solid:green", "solid:blue", "text:7KX4", "text:X47K")
}
SWAPPED = {"solid:red": "solid:blue", "solid:blue": "solid:red"}


def _size(url):
    png = base64.b64decode(url.split(",", 1)[1])
    return struct.unpack(">II", png[16:24])


def _image_tokens(url, resize=True):
    # Synthetic rule shaped like the documented one: small images are scaled up
    # to about 544x544, large ones down to about 1300x1300.
    width, height = _size(url)
    pixels = width * height
    if resize:
        pixels = min(max(pixels, 544 * 544), 1300 * 1300)
    return min(1024, math.ceil(pixels / 1650))


def _text(content):
    if isinstance(content, str):
        return content
    return " ".join(p.get("text", "") for p in content if "text" in p)


def _seen(item):
    """Content the model may see: user messages and tool results."""
    if item.get("role") in ("user", "tool"):
        return item["content"]
    if item.get("type") == "function_call_output":
        return item["output"]
    return None


def provider(fault=None):
    def handler(request):
        payload = json.loads(request.content)
        chat = request.url.path.endswith("/chat/completions")
        protocol = "chat" if chat else "responses"
        items = payload["messages" if chat else "input"]
        rejected = httpx.Response(400, json=body(protocol, "rejected"))
        for item in items:
            urls = image_urls(_seen(item) or item.get("content"))
            if urls and fault == "images_rejected":
                return rejected
            if (
                urls
                and item.get("role") == "assistant"
                and fault != "assistant_image_accepted"
            ):
                return rejected
        users = [n for n, item in enumerate(items) if item.get("role") == "user"]
        kept = slice(-1, None) if fault == "last_image_only" else slice(None)
        urls = [
            u
            for n, item in enumerate(items)
            if fault != "tool_images_dropped" or item.get("role") == "user"
            if fault != "history_images_dropped" or n >= users[-1]
            for u in image_urls(_seen(item))[kept]
        ]
        if fault == "image_dropped":
            urls = []
        question = _text(items[users[-1]]["content"])
        last_user = image_urls(items[users[-1]]["content"])[kept]
        if fault == "image_dropped":
            last_user = []
        if fault == "order_reversed":
            last_user = list(reversed(last_user))
        names = [FIXTURES.get(u, "gray") for u in urls]
        if fault == "channels_swapped":
            names = [SWAPPED.get(n, n) for n in names]
        if "Remember" in question:
            answer = "noted"
        elif "four characters" in question:
            code = names[-1].removeprefix("text:") if names else "unknown"
            answer = "7KX1" if fault == "pixels_corrupted" else code
        elif "each image, in order" in question:
            seen = [FIXTURES[u] for u in last_user]
            if fault == "channels_swapped":
                seen = [SWAPPED.get(n, n) for n in seen]
            answer = "-".join(n.removeprefix("solid:") for n in seen)
        elif "color" in question:
            answer = names[-1].removeprefix("solid:") if names else "unknown"
        else:
            answer = "amber"
        words = sum(len(re.findall(r"\S+", _text(_seen(i) or ""))) for i in items)
        tokens = words
        if fault != "tokens_uncounted":
            tokens += sum(_image_tokens(u, fault != "resize_skipped") for u in urls)
        if chat:
            on = payload["thinking"]["type"] == "enabled"
        else:
            on = payload["reasoning"]["effort"] != "none"
        value = body(protocol, "thinking" if on else "non_thinking", tokens)
        if chat:
            value["choices"][0]["message"]["content"] = answer
        else:
            value["output"][-1]["content"][0]["text"] = answer
        return wire(protocol, value, payload["stream"])

    return handler


def vision_manifest(promote):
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
    preset = profile.presets["vision"]
    return build_manifest(
        config, profile, load_cases(config.run.protocols, preset.case_ids)
    )


def test_documented_behavior_passes_every_case_once_calibrated():
    requests = []
    handler = provider()

    def recorded(request):
        requests.append(request)
        return handler(request)

    m = vision_manifest(promote=True)
    result = run(m, recorded)
    assert result.counts == {"PASS": 34}
    assert len(requests) == result.budget_usage["flash"] == m.request_ceiling == 48
    assert result.exit_code == 0


def test_shipped_profile_measures_without_gating():
    result = run(vision_manifest(promote=False), provider())
    assert result.counts == {"PASS": 4, "INCONCLUSIVE": 30}
    vision = [r for r in result.case_results if not r.case_id.startswith("C01")]
    assert not any(a.status == "FAIL" for r in vision for a in r.assertions)
    assert not any(a.gating for r in vision for a in r.assertions)


@pytest.mark.parametrize(
    "fault,failed",
    [
        ("images_rejected", {"V01", "V02", "V03", "V04", "V05", "V06", "V08", "V09"}),
        ("image_dropped", {"V01", "V02", "V03", "V04", "V05", "V06", "V08", "V09"}),
        ("pixels_corrupted", {"V02", "V05", "V09"}),
        ("channels_swapped", {"V01", "V03", "V04"}),
        ("order_reversed", {"V03"}),
        ("last_image_only", {"V03", "V06"}),
        ("history_images_dropped", {"V05"}),
        ("tokens_uncounted", {"V06", "V08"}),
        ("resize_skipped", {"V06", "V08"}),
        ("tool_images_dropped", {"V09"}),
        ("assistant_image_accepted", {"V07"}),
    ],
)
def test_each_deviation_fails_its_cases(fault, failed):
    result = run(vision_manifest(promote=True), provider(fault))
    assert statuses(result).get("FAIL", set()) == {
        (p, i) for p in PROTOCOLS for i in failed
    }


def test_rejected_images_fail_the_shipped_profile_too():
    # The defect this profile was written for: every image request rejected.
    result = run(vision_manifest(promote=False), provider("images_rejected"))
    assert statuses(result)["FAIL"] == {
        (p, i) for p in PROTOCOLS for i in ("V01", "V02", "V03", "V04", "V05", "V09")
    }
    # V06 to V08 stay INCONCLUSIVE, and any INCONCLUSIVE required case makes
    # the run insufficient (exit 2) rather than failed (exit 1).
    assert result.exit_code == 2
