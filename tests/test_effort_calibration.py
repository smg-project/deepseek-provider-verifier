"""The calibrated effort profile promotes exactly what the recorded replay passed."""

import asyncio
import importlib.util
import json
from pathlib import Path

import httpx
import pytest
from test_effort_profile import PRO_ONLY, V1, provider

from deepseek_provider_verifier import cli
from deepseek_provider_verifier.assertions import rule_applies
from deepseek_provider_verifier.catalog import content_hash
from deepseek_provider_verifier.cli import _load_configuration, _manifest
from deepseek_provider_verifier.config import load_profile

ROOT = Path(__file__).resolve().parents[1]
RECORD = json.loads(
    (ROOT / "docs/calibration/official-effort-2026-12-15.json").read_text()
)
CONFIG = ROOT / "configs/effort.example.toml"


def test_calibrated_profile_scope_matches_the_recorded_replay():
    config, profile = _load_configuration(CONFIG, None)
    m = _manifest(config, profile)
    assert profile.id == RECORD["profile"] == "deepseek-effort-2026-12-15-v2"
    assert content_hash(profile.model_dump(mode="json")) == RECORD["profile_hash"]
    assert m.dataset_hash == RECORD["dataset_hash"]
    # The capture used the unchanged diagnostic v1 profile.
    (source,) = RECORD["sources"].values()
    assert (
        content_hash(load_profile(V1).model_dump(mode="json"))
        == (source["profile_hash"])
    )
    trials = {(t["endpoint"], t["case_id"]): t for t in RECORD["trials"]}
    assert set(trials) == {(e, c.id) for e in m.endpoints for c in m.cases}
    assert sum(len(t["request_hashes"]) for t in trials.values()) == 128
    assert RECORD["offline_replay"]["mocked_requests"] == 128
    assert RECORD["offline_replay"]["live_calls"] == 0
    assert all(t["exact_requests_matched"] for t in trials.values())
    assert all(t["assertion_counts"].get("FAIL", 0) == 0 for t in trials.values())
    gates = {
        r.id: r
        for r in profile.rules
        if r.gating
        and r.conditions.get("calibration_evidence", "").endswith(
            "official-effort-2026-12-15.json"
        )
    }
    assert set(gates) == set(RECORD["rule_case_coverage"])
    models = {e.name: e.model for e in m.endpoints.values()}
    for rule_id, variants in RECORD["rule_case_coverage"].items():
        r = gates[rule_id]
        assert r.conditions["calibrated_variants"] == variants
        assert r.conditions["models"] == RECORD["rule_models"][rule_id]
        assert variants == sorted(
            c.id for c in m.cases if rule_id in c.rule_ids and rule_applies(r, c)
        )
        pro_only = r.conditions["case_ids"][0] in PRO_ONLY
        assert r.conditions["models"] == (
            ["deepseek-v4-pro"] if pro_only else ["deepseek-flash", "deepseek-v4-pro"]
        )
        for variant in variants:
            for endpoint, model in models.items():
                status = trials[endpoint, variant]["status"]
                # Promoted only where it passed; flash ties stay open.
                assert status == (
                    "PASS" if model in r.conditions["models"] else "INCONCLUSIVE"
                )
    for r in profile.rules:
        if r.id not in gates and ".effort." in r.id:
            case = next(c for c in m.cases if r.id in c.rule_ids)
            assert case.oracle.get("applicable") is False
            assert not r.gating and r.maturity == "diagnostic"
    v1 = {r.id: r for r in load_profile(V1).rules}
    for name in ("chat.output.present", "responses.output.present"):
        assert next(r for r in profile.rules if r.id == name) == v1[name]
    acceptance = RECORD["acceptance_replay"]
    assert acceptance["pro"]["verdict"] == "PASS"
    assert acceptance["flash"]["verdict"] == "INCONCLUSIVE"
    assert {
        t.split(":")[1].split(".")[0]
        for t in acceptance["flash"]["inconclusive_trials"]
    } == PRO_ONLY


def test_record_is_content_free():
    text = (ROOT / "docs/calibration/official-effort-2026-12-15.json").read_text()
    assert "Reply with only" not in text and "reasoning_content" not in text
    assert "body_base64" not in text and "DEEPSEEK_API_KEY" not in text


def _script():
    spec = importlib.util.spec_from_file_location(
        "replay_effort_calibration", ROOT / "scripts/replay_effort_calibration.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def capture(tmp_path, monkeypatch):
    """A synthetic stand-in for the live run: v1 against a provider with the
    observed official behaviour, written by `dpv run` through a mock transport."""
    config = tmp_path / "effort-v1.toml"
    config.write_text(
        CONFIG.read_text().replace(
            "deepseek-effort-2026-12-15-v2", "deepseek-effort-2026-12-15-v1"
        )
    )
    handler = provider()
    monkeypatch.setattr(
        cli,
        "endpoint_client",
        lambda timeout: httpx.AsyncClient(transport=httpx.MockTransport(handler)),
    )
    monkeypatch.setenv("DEEPSEEK_API_KEY", "synthetic-offline-value")
    out = tmp_path / "capture"
    args = ["run", "--config", str(config), "--out", str(out)]
    assert cli.main([*args, "--endpoint", "flash", "--endpoint", "pro"]) == 2
    monkeypatch.delenv("DEEPSEEK_API_KEY")
    return out


def test_replay_scores_a_capture_exactly_under_the_calibrated_profile(
    capture, tmp_path, capsys
):
    script = _script()
    *_, result, _, mocked = asyncio.run(script.replay(capture))
    assert mocked == 128
    # The synthetic provider separates levels on both endpoints, but flash
    # mapping rules are not calibrated: they stay INCONCLUSIVE, never PASS.
    assert result.counts == {"PASS": 55, "INCONCLUSIVE": 11, "SKIP": 10}
    out = tmp_path / "replay-pro"
    *_, pro, _, mocked = asyncio.run(script.replay(capture, ["pro"], out))
    assert mocked == 64 and pro.counts == {"PASS": 33, "SKIP": 5}
    capsys.readouterr()
    assess = ["assess", str(out), "--out", str(tmp_path / "acceptance")]
    assert cli.main([*assess, "--policy", "strict-contract-v1"]) == 0
    assert json.loads(capsys.readouterr().out)["acceptance"] == "PASS"


def test_replay_rejects_changed_requests_and_evidence(capture, monkeypatch):
    script = _script()
    original = script.load_cases

    def changed(protocols, ids):
        templates = original(protocols, ids)
        return [
            t.model_copy(
                update={
                    "steps": [
                        s | {"content": s["content"] + " "} if t.id == "T01" else s
                        for s in t.steps
                    ]
                }
            )
            for t in templates
        ]

    monkeypatch.setattr(script, "load_cases", changed)
    with pytest.raises(ValueError, match="exact-request replay"):
        asyncio.run(script.replay(capture))
    monkeypatch.setattr(script, "load_cases", original)
    journal = capture / "attempts.jsonl"
    journal.write_text(journal.read_text().replace('"amber"', '"umber"', 1))
    with pytest.raises(ValueError):
        asyncio.run(script.replay(capture))
