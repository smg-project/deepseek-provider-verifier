"""Reproduce the December 15 effort calibration offline from private local evidence.

No credentials or network transport are created. Every planned request must
equal the captured request for the same endpoint, case and step, and the
captured response bytes are served back. Raw captures are never copied into
the record. By default the replay must reproduce the committed, content-free
calibration record exactly. ``--out`` also writes the replay as a new evidence
directory, which ``dpv assess`` can score under the calibrated profile.
"""

import argparse
import asyncio
import base64
import hashlib
import json
import tempfile
from collections import Counter
from pathlib import Path

import httpx

from deepseek_provider_verifier.acceptance import assess_run, load_policy
from deepseek_provider_verifier.acceptance_evidence import load_observations
from deepseek_provider_verifier.acceptance_facets import derive_facets
from deepseek_provider_verifier.catalog import content_hash, load_cases
from deepseek_provider_verifier.cli import _run_context
from deepseek_provider_verifier.config import load_config, load_profile
from deepseek_provider_verifier.evidence import load_resume_state
from deepseek_provider_verifier.planner import build_manifest
from deepseek_provider_verifier.reports import load_run_evidence, write_report_bundle
from deepseek_provider_verifier.runner import execute_manifest

ROOT = Path(__file__).resolve().parents[1]
RECORD = ROOT / "docs/calibration/official-effort-2026-12-15.json"
PROFILE = ROOT / "profiles/deepseek-effort-2026-12-15-v2.json"
CONFIG = ROOT / "configs/effort.example.toml"
SOURCE = "effort-2026-12-15"
ARTIFACTS = (
    "manifest.json",
    "attempts.jsonl",
    "results.jsonl",
    "evidence-index.json",
    "summary.json",
    "summary.md",
    "junit.xml",
    "acceptance.json",
    "acceptance.md",
    "acceptance.junit.xml",
)
POLICY = "strict-contract-v1"


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


async def replay(
    evidence: Path,
    endpoints=None,
    out: Path | None = None,
    *,
    profile=PROFILE,
    config=CONFIG,
):
    """Score the captured exchanges under ``profile`` without network access."""
    original, stored = load_run_evidence(evidence)
    if stored.report is None or stored.report.integrity != "verified":
        raise ValueError("Source evidence integrity is not verified")
    if not stored.complete:
        raise ValueError("Source evidence is incomplete")
    captured = {}
    for attempt in load_resume_state(evidence, original.manifest_hash).prior_attempts:
        captured.setdefault((attempt.endpoint, attempt.case_id), []).append(attempt)
    settings = load_config(config)
    selected = endpoints or list(settings.endpoints)
    settings = settings.model_copy(
        update={
            "endpoints": {
                name: settings.endpoints[name].model_copy(
                    update={"api_key_env": None, "auth_none": True}
                )
                for name in selected
            }
        }
    )
    calibrated = load_profile(profile)
    preset = calibrated.presets[settings.run.suite]
    manifest = build_manifest(
        settings,
        calibrated,
        load_cases(
            settings.run.protocols,
            [*preset.case_ids, *preset.attached_assertion_case_ids],
        ),
    )
    if [c.id for c in manifest.cases] != [c.id for c in original.cases]:
        raise ValueError("Calibrated trial inventory differs from the capture")
    expected = []
    for name, endpoint in manifest.endpoints.items():
        source = original.endpoints[name]
        if (endpoint.model, endpoint.model_release) != (
            source.model,
            source.model_release,
        ):
            raise ValueError(f"Endpoint declaration differs from the capture: {name}")
        for case in manifest.cases:
            attempts = captured.get((name, case.id), [])
            if case.oracle.get("applicable") is False:
                if attempts:
                    raise ValueError(f"Inapplicable trial was sent: {name}/{case.id}")
                continue
            if [a.step for a in attempts] != list(range(len(attempts))) or any(
                a.retry for a in attempts
            ):
                raise ValueError(f"Unexpected capture shape: {name}/{case.id}")
            expected.extend(attempts)
    index = 0
    mismatches = []

    def handler(request):
        nonlocal index
        if index >= len(expected):
            mismatches.append("Unexpected extra request")
            raise ValueError(mismatches[-1])
        attempt = expected[index]
        if json.loads(request.content) != attempt.request:
            mismatches.append(
                f"Request mismatch: {attempt.endpoint}/{attempt.case_id}/{attempt.step}"
            )
            raise ValueError(mismatches[-1])
        index += 1
        return httpx.Response(
            attempt.status_code,
            content=base64.b64decode(attempt.capture["body_base64"]),
            headers={
                "content-type": "text/event-stream"
                if attempt.request["stream"] and attempt.status_code < 400
                else "application/json"
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        result = await execute_manifest(
            manifest,
            {name: client for name in manifest.endpoints},
            {},
            output_dir=out,
        )
    if mismatches or index != len(expected) or not result.complete:
        raise ValueError(f"Incomplete exact-request replay: {mismatches}")
    result = result.model_copy(
        update={"report": _run_context(manifest, result, "verified")}
    )
    if out is not None:
        write_report_bundle(out, result, allow_existing=True, manifest=manifest)
    return original, stored, manifest, result, captured, index


def _acceptance(evidence: Path, endpoints) -> dict:
    with tempfile.TemporaryDirectory(prefix="dpv-effort-replay-") as directory:
        out = Path(directory) / "replay"
        asyncio.run(replay(evidence, endpoints, out))
        manifest, run, observations = load_observations(out)
        result = assess_run(
            manifest,
            run,
            derive_facets(manifest, run, observations),
            load_policy(POLICY),
            "replay",
        )
    return {
        "verdict": result.verdict,
        "exit_code": result.exit_code,
        "integrity": result.integrity,
        "required": dict(Counter(f.status for f in result.required_facets)),
        "inconclusive_trials": sorted(
            {
                f"{f.endpoint}:{f.case_id}"
                for f in result.required_facets
                if f.status == "INCONCLUSIVE"
            }
        ),
    }


def build_record(evidence: Path) -> dict:
    original, stored, manifest, result, captured, mocked = asyncio.run(replay(evidence))
    rules = {r.id: r for r in manifest.profile_snapshot.rules}
    coverage = {
        r.id: r.conditions["calibrated_variants"]
        for r in manifest.profile_snapshot.rules
        if r.gating
        and r.conditions.get("calibration_evidence") == str(RECORD.relative_to(ROOT))
    }
    trials = []
    tokens = {}
    statuses = {}
    for item in result.case_results:
        model = manifest.endpoints[item.endpoint].model
        attempts = captured.get((item.endpoint, item.case_id), [])
        trials.append(
            {
                "endpoint": item.endpoint,
                "case_id": item.case_id,
                "status": item.status,
                "assertion_counts": dict(Counter(a.status for a in item.assertions)),
                "source": SOURCE,
                "exact_requests_matched": True,
                "request_hashes": [a.request_hash for a in attempts],
                "evidence_hashes": [a.evidence_hash for a in attempts],
            }
        )
        for a in attempts:
            by_model = statuses.setdefault(model, Counter())
            by_model[str(a.status_code)] += 1
        counts = {
            a.observed["label"]: a.observed["prompt_tokens"]
            for a in item.assertions
            if a.id == "SIBLING_USAGE"
        }
        if counts:
            template, protocol = item.case_id.split(".")[:2]
            tokens.setdefault(model, {}).setdefault(protocol, {})[template] = counts
    return {
        "schema_version": 1,
        "purpose": "Scoped official calibration of the effort profile by exact-request offline replay of one live capture; no new live calls, no quality or model identity certification",
        "profile": manifest.profile_snapshot.id,
        "profile_hash": content_hash(manifest.profile_snapshot.model_dump(mode="json")),
        "dataset_hash": manifest.dataset_hash,
        "endpoints": {
            name: {"model": e.model, "model_release": e.model_release}
            for name, e in manifest.endpoints.items()
        },
        "live_session": {
            "runner_revision": "561b61d756c865b984c36be6c75f74f7e3047253",
            "scorer_revision": json.loads((evidence / "acceptance.json").read_text())[
                "scorer_revision"
            ],
            "planned_at": original.created_at.isoformat().replace("+00:00", "Z"),
            "window": "2026-12-15 13:20:28-13:21:59 PST (plan to last artifact)",
            "authorization": "Outside the AGENTS.md 20:00-22:00 America/Los_Angeles window, explicitly cleared by the user for this run",
            "base_url": "https://api.deepseek.com/",
            "inference_requests": mocked,
            "http_statuses_by_model": {
                model: dict(sorted(counter.items()))
                for model, counter in sorted(statuses.items())
            },
            "metadata_requests": 0,
        },
        "sources": {
            SOURCE: {
                "run_id": original.run_id,
                "manifest_hash": original.manifest_hash,
                "profile": original.profile_snapshot.id,
                "profile_hash": original.profile_hash,
                "dataset_hash": original.dataset_hash,
                "original_counts": {
                    k: v for k, v in sorted(stored.counts.items()) if v
                },
                "original_exit_code": stored.exit_code,
                "original_acceptance": json.loads(
                    (evidence / "acceptance.json").read_text()
                )["verdict"],
            }
        },
        "artifact_sha256": {name: _sha256(evidence / name) for name in ARTIFACTS},
        "observed_prompt_tokens": tokens,
        "offline_replay": {
            "live_calls": 0,
            "exact_requests_matched": True,
            "mocked_requests": mocked,
            "counts": {k: v for k, v in sorted(result.counts.items()) if v},
            "exit_code": result.exit_code,
            "observed_assertion_counts": dict(
                sorted(
                    Counter(
                        a.status for t in result.case_results for a in t.assertions
                    ).items()
                )
            ),
        },
        "acceptance_replay": {
            "policy": POLICY,
            "flash+pro": _acceptance(evidence, None),
            "pro": _acceptance(evidence, ["pro"]),
            "flash": _acceptance(evidence, ["flash"]),
        },
        "rule_case_coverage": coverage,
        "rule_models": {rule: rules[rule].conditions["models"] for rule in coverage},
        "trials": trials,
        "limitations": [
            "One capture per variant; aliases are mutable and releases are operator declarations from GET /models on 2026-12-15.",
            "deepseek-flash counted the same prompt tokens for every thinking level (37 for the short prompt), so prompt-token mapping checks A03-A06, B01, B04 and B05 are calibrated for deepseek-v4-pro only and stay INCONCLUSIVE on deepseek-flash.",
            "A06 compares ultra with max inside the case; that max differs from high comes from A02 and A05 of the same capture (deepseek-v4-pro 90 vs 103), not from an A06 sibling.",
            "A06-A10 statuses and the A07 status are observed official behavior, not documented values.",
            "The live run preceded this scoring; all original outcomes and evidence are preserved and this is a new scoring and fixture version.",
        ],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", required=True, type=Path)
    parser.add_argument(
        "--endpoint", action="append", help="replay only these endpoints"
    )
    parser.add_argument("--out", type=Path, help="new replay evidence directory")
    parser.add_argument(
        "--write-record", action="store_true", help="regenerate the record"
    )
    args = parser.parse_args()
    if args.out:
        if args.out.exists() and any(args.out.iterdir()):
            raise SystemExit("--out must be a new or empty directory")
        _, _, _, result, _, mocked = asyncio.run(
            replay(args.evidence, args.endpoint, args.out)
        )
        print(
            json.dumps(
                {
                    "live_calls": 0,
                    "mocked_requests": mocked,
                    "counts": result.counts,
                    "exit_code": result.exit_code,
                    "out": str(args.out),
                },
                indent=2,
            )
        )
    else:
        record = build_record(args.evidence)
        if args.write_record:
            RECORD.write_text(json.dumps(record, indent=2) + "\n")
        elif record != json.loads(RECORD.read_text()):
            raise SystemExit("Replay differs from the committed calibration record")
        print(json.dumps(record["offline_replay"], indent=2))
