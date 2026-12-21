"""Reproduce the December 21 vision calibration offline from private local evidence.

The exact-request replay is the one in ``replay_effort_calibration.py``, run
under the vision profile and config: no credentials or network transport are
created, every planned request must equal the captured one, and the captured
response bytes are served back. The repeated answer-case run is not replayed;
its verified evidence is counted per variant. Raw captures and model answers
are never copied into the record. By default the script must reproduce the
committed, content-free record exactly. ``--out`` also writes the replay as a
new evidence directory, which ``dpv assess`` can score under the v2 profile.
"""

import argparse
import asyncio
import importlib.util
import json
import re
import tempfile
from collections import Counter
from pathlib import Path

from deepseek_provider_verifier.acceptance import assess_run, load_policy
from deepseek_provider_verifier.acceptance_evidence import load_observations
from deepseek_provider_verifier.acceptance_facets import derive_facets
from deepseek_provider_verifier.catalog import content_hash
from deepseek_provider_verifier.config import load_config
from deepseek_provider_verifier.evidence import load_resume_state
from deepseek_provider_verifier.reliability import wilson_interval
from deepseek_provider_verifier.reports import load_run_evidence

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location(
    "replay_effort_calibration", ROOT / "scripts/replay_effort_calibration.py"
)
effort = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(effort)

RECORD = ROOT / "docs/calibration/official-vision-2026-12-21.json"
PROFILE = ROOT / "profiles/deepseek-vision-2026-12-21-v2.json"
CONFIG = ROOT / "configs/vision.example.toml"
SOURCE = "vision-2026-12-21"
REPEAT_SOURCE = "vision-2026-12-21-repeat"
ARTIFACTS = (
    "manifest.json",
    "attempts.jsonl",
    "results.jsonl",
    "evidence-index.json",
    "summary.json",
    "summary.md",
    "junit.xml",
)
POLICY = "strict-contract-v1"
REPETITIONS = 100


async def replay(evidence: Path, endpoints=None, out: Path | None = None):
    """Score the captured exchanges under the v2 profile without network access."""
    return await effort.replay(evidence, endpoints, out, profile=PROFILE, config=CONFIG)


def _acceptance(evidence: Path) -> dict:
    with tempfile.TemporaryDirectory(prefix="dpv-vision-replay-") as directory:
        out = Path(directory) / "replay"
        asyncio.run(replay(evidence, None, out))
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
    }


def _source(original, stored) -> dict:
    return {
        "run_id": original.run_id,
        "manifest_hash": original.manifest_hash,
        "profile": original.profile_snapshot.id,
        "profile_hash": original.profile_hash,
        "dataset_hash": original.dataset_hash,
        "original_counts": {k: v for k, v in sorted(stored.counts.items()) if v},
        "original_exit_code": stored.exit_code,
    }


def repeatability(evidence: Path) -> tuple[dict, dict]:
    """Count, per variant, the repetitions whose every assertion passed."""
    original, stored = load_run_evidence(evidence)
    if stored.report is None or stored.report.integrity != "verified":
        raise ValueError("Repeat evidence integrity is not verified")
    if not stored.complete:
        raise ValueError("Repeat evidence is incomplete")
    for name, endpoint in load_config(CONFIG).endpoints.items():
        source = original.endpoints[name]
        if (endpoint.model, endpoint.model_release) != (
            source.model,
            source.model_release,
        ):
            raise ValueError(
                f"Endpoint declaration differs from the repeat run: {name}"
            )
    attempts = load_resume_state(evidence, original.manifest_hash).prior_attempts
    variants = {}
    for item in stored.case_results:
        variant = re.sub(r"\.r[0-9]+$", "", item.case_id)
        row = variants.setdefault(
            variant, {"trials": 0, "agreed": 0, "disagreed": 0, "other": 0}
        )
        row["trials"] += 1
        statuses = {a.status for a in item.assertions}
        if item.completed and statuses == {"PASS"}:
            row["agreed"] += 1
        elif "FAIL" in statuses:
            row["disagreed"] += 1
        else:
            row["other"] += 1
    for row in variants.values():
        low, high = wilson_interval(row["agreed"], row["trials"])
        row["wilson_95"] = [round(low, 4), round(high, 4)]
    section = {
        "planned_at": original.created_at.isoformat().replace("+00:00", "Z"),
        "repetitions": original.budgets.repetitions,
        "case_ids": original.budgets.case_ids,
        "measurement_profile": "deepseek-vision-2026-12-21-v1 with the vision preset narrowed to these cases and its request, retry and concurrency budgets raised; rules and cases unchanged",
        "actual_concurrency": stored.actual_concurrency,
        "retry_budget": original.budgets.retries,
        "retried_requests": sum(1 for a in attempts if a.retry),
        "inference_requests": len(attempts),
        "http_statuses": dict(
            sorted(Counter(str(a.status_code) for a in attempts).items())
        ),
        "agreement": "a repetition agrees when it completed and every assertion passed",
        "variants": dict(sorted(variants.items())),
    }
    return _source(original, stored), section


def build_record(evidence: Path, repeat_evidence: Path) -> dict:
    original, stored, manifest, result, captured, mocked = asyncio.run(replay(evidence))
    repeat_source, repeat = repeatability(repeat_evidence)
    rules = {r.id: r for r in manifest.profile_snapshot.rules}
    coverage = {
        r.id: r.conditions["calibrated_variants"]
        for r in manifest.profile_snapshot.rules
        if r.gating
        and r.conditions.get("calibration_evidence") == str(RECORD.relative_to(ROOT))
    }
    trials = []
    tokens = {}
    statuses = Counter()
    for item in result.case_results:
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
        statuses.update(str(a.status_code) for a in attempts)
        counts = {
            a.observed["label"]: a.observed["prompt_tokens"]
            for a in item.assertions
            if a.id == "SIBLING_USAGE"
        }
        if counts:
            template, protocol = item.case_id.split(".")[:2]
            tokens.setdefault(protocol, {})[template] = counts
    return {
        "schema_version": 1,
        "purpose": "Scoped official calibration of the vision profile: exact-request offline replay of one live capture, plus 100 repetitions of the answer cases on the official API; no quality or model identity certification",
        "profile": manifest.profile_snapshot.id,
        "profile_hash": content_hash(manifest.profile_snapshot.model_dump(mode="json")),
        "dataset_hash": manifest.dataset_hash,
        "endpoints": {
            name: {"model": e.model, "model_release": e.model_release}
            for name, e in manifest.endpoints.items()
        },
        "live_session": {
            "runner_revision": "210c477c28e48e3dad8ec79ca7080d933529afce",
            "scorer_revision": original.scorer_revision,
            "planned_at": original.created_at.isoformat().replace("+00:00", "Z"),
            "window": "2026-12-21 09:14:53-09:15:29 PST (plan to last artifact)",
            "authorization": "Outside the AGENTS.md 20:00-22:00 America/Los_Angeles window, explicitly cleared by the user for this run",
            "base_url": "https://api.deepseek.com/",
            "inference_requests": mocked,
            "http_statuses": dict(sorted(statuses.items())),
            "metadata_requests": 1,
        },
        "repeat_session": {
            "runner_revision": "210c477c28e48e3dad8ec79ca7080d933529afce",
            "window": "2026-12-21 11:54:41-12:42:53 PST (plan to last artifact)",
            "authorization": "Outside the AGENTS.md 20:00-22:00 America/Los_Angeles window, explicitly cleared by the user for this run",
            "base_url": "https://api.deepseek.com/",
            "metadata_requests": 1,
            **repeat,
        },
        "sources": {
            SOURCE: _source(original, stored),
            REPEAT_SOURCE: repeat_source,
        },
        "artifact_sha256": {
            SOURCE: {name: effort._sha256(evidence / name) for name in ARTIFACTS},
            REPEAT_SOURCE: {
                name: effort._sha256(repeat_evidence / name) for name in ARTIFACTS
            },
        },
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
        "acceptance_replay": {"policy": POLICY, "flash": _acceptance(evidence)},
        "rule_case_coverage": coverage,
        "rule_models": {rule: rules[rule].conditions["models"] for rule in coverage},
        "trials": trials,
        "limitations": [
            "One capture calibrates V06-V08: reported prompt tokens and the assistant-image status do not depend on sampling. The alias is mutable and the release is an operator declaration; GET /models listed deepseek-flash and deepseek-v4-pro before each run.",
            "The answer rules of V01-V05 and V09 were promoted because every variant agreed in 100 of 100 repetitions at the API's default sampling (DPV sends no temperature). That bounds each variant's agreement rate below by about 96.3% (Wilson 95%); it does not show the rate is 100%.",
            "The repeat run used a measurement profile: v1's rules and cases, with the vision preset narrowed to the answer cases and its request, retry and concurrency budgets raised. No request was retried, and DPV ran the trials one at a time.",
            "A run three minutes before the capture, when V03 still asked for the two colors joined by a comma, is not a source: one Responses answer put a space after the comma. V03 now asks for a hyphen.",
            "The live runs preceded this scoring; all original outcomes and evidence are preserved and this is a new scoring and profile version.",
        ],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", required=True, type=Path)
    parser.add_argument("--repeat-evidence", type=Path)
    parser.add_argument("--out", type=Path, help="new replay evidence directory")
    parser.add_argument(
        "--write-record", action="store_true", help="regenerate the record"
    )
    args = parser.parse_args()
    if args.out:
        if args.out.exists() and any(args.out.iterdir()):
            raise SystemExit("--out must be a new or empty directory")
        _, _, _, result, _, mocked = asyncio.run(replay(args.evidence, None, args.out))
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
        if args.repeat_evidence is None:
            raise SystemExit("--repeat-evidence is required to build the record")
        record = build_record(args.evidence, args.repeat_evidence)
        if args.write_record:
            RECORD.write_text(json.dumps(record, indent=2) + "\n")
        elif record != json.loads(RECORD.read_text()):
            raise SystemExit("Replay differs from the committed calibration record")
        print(json.dumps(record["offline_replay"], indent=2))
