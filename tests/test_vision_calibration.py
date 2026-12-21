"""The calibrated vision profile promotes exactly what the recorded calibration passed."""

import asyncio
import importlib.util
import json
from pathlib import Path

import httpx
import pytest
from test_vision_profile import PROTOCOLS, V1, VISION_IDS, provider

from deepseek_provider_verifier import cli
from deepseek_provider_verifier.assertions import rule_applies
from deepseek_provider_verifier.catalog import content_hash, load_cases
from deepseek_provider_verifier.cli import _load_configuration, _manifest
from deepseek_provider_verifier.config import load_profile
from deepseek_provider_verifier.planner import build_manifest

ROOT = Path(__file__).resolve().parents[1]
RECORD_PATH = ROOT / "docs/calibration/official-vision-2026-12-21.json"
RECORD = json.loads(RECORD_PATH.read_text())
CONFIG = ROOT / "configs/vision.example.toml"
# Token counts and the assistant-image status do not depend on sampling, so
# one capture calibrates them; the answer cases needed every repetition to agree.
DETERMINISTIC = {"V06", "V07", "V08"}
ANSWERS = sorted(set(VISION_IDS) - DETERMINISTIC)


def measurement_profile():
    """v1 with the vision preset narrowed to the answer cases, as repeated."""
    v1 = load_profile(V1)
    preset = v1.presets["vision"].model_copy(
        update={
            "case_ids": ANSWERS,
            "max_requests_per_protocol": 2600,
            "max_requests_per_endpoint": 5200,
            "max_total_requests": 5200,
            "max_retries": 1,
            "concurrency": 4,
        }
    )
    return v1.model_copy(update={"presets": {"vision": preset}})


def test_calibrated_profile_scope_matches_the_record():
    config, profile = _load_configuration(CONFIG, None)
    m = _manifest(config, profile)
    assert profile.id == RECORD["profile"] == "deepseek-vision-2026-12-21-v2"
    assert content_hash(profile.model_dump(mode="json")) == RECORD["profile_hash"]
    assert m.dataset_hash == RECORD["dataset_hash"]
    capture = RECORD["sources"]["vision-2026-12-21"]
    repeat = RECORD["sources"]["vision-2026-12-21-repeat"]
    # Both live runs used the unchanged diagnostic v1 rules and cases.
    assert capture["profile_hash"] == content_hash(
        load_profile(V1).model_dump(mode="json")
    )
    assert capture["dataset_hash"] == m.dataset_hash
    measured = measurement_profile()
    repeated = config.model_copy(
        update={
            "run": config.run.model_copy(
                update={
                    "profile": measured.id,
                    "repetitions": 100,
                    "retries": 1,
                    "concurrency": 4,
                    "max_attempts_per_endpoint": 5200,
                }
            )
        }
    )
    assert repeat["profile_hash"] == content_hash(measured.model_dump(mode="json"))
    assert repeat["dataset_hash"] == (
        build_manifest(repeated, measured, load_cases(PROTOCOLS, ANSWERS)).dataset_hash
    )
    trials = {(t["endpoint"], t["case_id"]): t for t in RECORD["trials"]}
    assert set(trials) == {(e, c.id) for e in m.endpoints for c in m.cases}
    assert sum(len(t["request_hashes"]) for t in trials.values()) == 48
    assert RECORD["offline_replay"]["mocked_requests"] == 48
    assert RECORD["offline_replay"]["live_calls"] == 0
    assert all(t["exact_requests_matched"] for t in trials.values())
    assert all(t["assertion_counts"].get("FAIL", 0) == 0 for t in trials.values())
    variants = RECORD["repeat_session"]["variants"]
    assert {v.split(".")[0] for v in variants} == set(ANSWERS)
    assert {v["trials"] for v in variants.values()} == {100}
    v1 = {r.id: r for r in load_profile(V1).rules}
    gates = {}
    for r in profile.rules:
        if ".vision." not in r.id:
            assert r == v1[r.id]
            continue
        (case_id,) = r.conditions["case_ids"]
        scope = sorted(
            c.id for c in m.cases if r.id in c.rule_ids and rule_applies(r, c)
        )
        if case_id not in DETERMINISTIC:
            assert all(variants[v]["agreed"] == 100 for v in scope)
        gates[r.id] = scope
        assert r.gating and r.maturity == "calibrated"
        assert r.conditions["calibrated_variants"] == scope
        assert r.conditions["models"] == ["deepseek-flash"]
        assert r.conditions["model_releases"] == ["DeepSeek-V4.1-Flash-1214"]
        assert r.conditions["calibration_evidence"] == str(
            RECORD_PATH.relative_to(ROOT)
        )
        assert all(trials["flash", v]["status"] == "PASS" for v in scope)
    assert len(gates) == 18 and gates == RECORD["rule_case_coverage"]
    assert RECORD["acceptance_replay"]["flash"]["verdict"] == "PASS"


def test_record_is_content_free():
    text = RECORD_PATH.read_text()
    assert "Reply with only" not in text and "reasoning_content" not in text
    assert "body_base64" not in text and "DEEPSEEK_API_KEY" not in text
    assert "data:image" not in text and '"observed"' not in text


def _script():
    spec = importlib.util.spec_from_file_location(
        "replay_vision_calibration", ROOT / "scripts/replay_vision_calibration.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _capture(tmp_path, monkeypatch, config_text, out, handler, *extra):
    config = tmp_path / f"{out}.toml"
    config.write_text(config_text)
    monkeypatch.setattr(
        cli,
        "endpoint_client",
        lambda timeout: httpx.AsyncClient(transport=httpx.MockTransport(handler)),
    )
    monkeypatch.setenv("DEEPSEEK_API_KEY", "synthetic-offline-value")
    args = ["run", "--config", str(config), "--out", str(tmp_path / out)]
    code = cli.main([*args, "--endpoint", "flash", *extra])
    monkeypatch.delenv("DEEPSEEK_API_KEY")
    return code, tmp_path / out


@pytest.fixture
def capture(tmp_path, monkeypatch):
    """A synthetic stand-in for the live run: v1 against a provider with the
    documented behaviour, written by `dpv run` through a mock transport."""
    text = CONFIG.read_text().replace(
        "deepseek-vision-2026-12-21-v2", "deepseek-vision-2026-12-21-v1"
    )
    code, out = _capture(tmp_path, monkeypatch, text, "capture", provider())
    assert code == 2
    return out


def test_replay_scores_a_capture_exactly_under_the_calibrated_profile(
    capture, tmp_path, capsys
):
    script = _script()
    out = tmp_path / "replay"
    *_, result, _, mocked = asyncio.run(script.replay(capture, None, out))
    # The synthetic provider answers every case as documented.
    assert mocked == 48 and result.counts == {"PASS": 34}
    capsys.readouterr()
    assess = ["assess", str(out), "--out", str(tmp_path / "acceptance")]
    code = cli.main([*assess, "--policy", "strict-contract-v1"])
    assert json.loads(capsys.readouterr().out)["acceptance"] == "PASS"
    assert code == 0


def test_replay_rejects_changed_requests_and_evidence(capture, monkeypatch):
    script = _script()
    original = script.effort.load_cases

    def changed(protocols, ids):
        return [
            t
            if t.id != "V04"
            else t.model_copy(
                update={
                    "steps": [
                        s
                        | {
                            "content": [
                                p | {"text": p["text"] + " "} if "text" in p else p
                                for p in s["content"]
                            ]
                        }
                        for s in t.steps
                    ]
                }
            )
            for t in original(protocols, ids)
        ]

    monkeypatch.setattr(script.effort, "load_cases", changed)
    with pytest.raises(ValueError, match="exact-request replay"):
        asyncio.run(script.replay(capture))
    monkeypatch.setattr(script.effort, "load_cases", original)
    journal = capture / "attempts.jsonl"
    journal.write_text(journal.read_text().replace('"blue"', '"teal"', 1))
    with pytest.raises(ValueError):
        asyncio.run(script.replay(capture))


def test_repeatability_counts_each_variant(tmp_path, monkeypatch):
    profile = tmp_path / "measurement.json"
    profile.write_text(measurement_profile().model_dump_json())
    text = (
        CONFIG.read_text()
        .replace("deepseek-vision-2026-12-21-v2", "deepseek-vision-2026-12-21-v1")
        .replace("repetitions = 1", "repetitions = 2")
        .replace("max_attempts_per_endpoint = 48", "max_attempts_per_endpoint = 52")
    )
    # A red/blue channel swap changes the V01, V03 and V04 answers only.
    code, out = _capture(
        tmp_path,
        monkeypatch,
        text,
        "repeat",
        provider("channels_swapped"),
        "--profile",
        str(profile),
    )
    assert code == 2
    source, section = _script().repeatability(out)
    assert source["profile_hash"] == content_hash(
        measurement_profile().model_dump(mode="json")
    )
    rows = section["variants"]
    assert len(rows) == 24 and section["inference_requests"] == 52
    for variant, row in rows.items():
        swapped = variant.split(".")[0] in ("V01", "V03", "V04")
        assert row["trials"] == 2 and row["other"] == 0
        assert (row["agreed"], row["disagreed"]) == ((0, 2) if swapped else (2, 0))
    assert {p for v in rows for p in PROTOCOLS if f".{p}." in v} == set(PROTOCOLS)
