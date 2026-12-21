# DeepSeek Provider Verifier

For the recommended self-hosted acceptance workflow, use `dpv verify` with
`configs/self-hosted-core.example.toml` and policy `strict-contract-v1`.
Run `dpv plan --config configs/self-hosted-core.example.toml --policy strict-contract-v1`
first to inspect the bounded core workload. [Acceptance and strict reports](docs/self-hosted-compatibility.md#recommended-acceptance-workflow)
explain what must pass, which findings remain diagnostic, and how to assess
stored captures without network traffic.

DeepSeek Provider Verifier (`dpv`) is a community-owned, MIT-licensed project for collecting reproducible evidence from DeepSeek-compatible HTTP providers. It is independent of DeepSeek and provider vendors. A passing result establishes only the behavior observed for the declared endpoint, model label, profile, dataset, and capture date. It does not authenticate model weights, prove quantization, certify a vendor, or predict production-load performance.

## Quickstart

Install with Python 3.11 or newer and plan the self-hosted compatibility suite
without credentials or network traffic:

```sh
uv sync
uv run dpv plan --config configs/self-hosted-core.example.toml --policy strict-contract-v1
```

Copy the config and set your endpoint URL, served model label, release, and
authentication. Then select the candidate explicitly and use a new output directory:

```sh
cp configs/self-hosted-core.example.toml providers.toml
uv run dpv plan --config providers.toml --policy strict-contract-v1
uv run dpv verify --config providers.toml --endpoint candidate --policy strict-contract-v1 --out runs/candidate
```

Read `runs/candidate/acceptance.md` for the policy verdict, required checks,
and diagnostic findings. JSON and JUnit acceptance reports accompany it; the
canonical strict reports and captures remain separate. The core workload selects 16 fixture templates (84 trials) and has a 142-request
ceiling per endpoint with both protocols. Every selected facet is mandatory under
the strict policy, including the original raw assertions. The core covers API
responses, streaming, thinking controls, tools, history, a four-round tool chain,
and shallow structured output.

For failure triage, read the assertion summary in `runs/candidate/summary.md` before the per-case details. It groups failed, errored, and inconclusive assertions by endpoint, assertion ID, status, and original gating flag, with affected-case counts and example evidence links. A case can appear in more than one group; grouping does not infer a root cause or change strict or acceptance verdicts. Regenerate it offline with `uv run dpv report runs/candidate --format markdown`.

Large input/output probes, deep schemas, exact-word quality prompts, larger
parallel tool workflows and extra reasoning measurements are opt-in. They are
excluded from the core result and are not certified by a core PASS. Use
`configs/self-hosted-verify.example.toml` for the earlier expanded `verification`
or `full-stress` presets with `official-compatible-v1`; original cases and reports
remain available. The manual GitHub workflow also defaults to the bounded core.

The [core selection record](docs/calibration/core-selection-2026-09-23.md)
documents the unchanged controls and the prior observations used to select them.
This is an observed stable baseline, not a guarantee of future reliability.

The [fresh official core confirmation](docs/calibration/official-core-2026-09-23.md)
passed all 168 trials and all 496 mandatory facets across Flash and Pro through
the installed wheel, with 276 requests and zero retries. It is one new round
after freezing the selection.

The [official acceptance report](docs/calibration/official-acceptance-2026-09-23.md)
records the three frozen default rounds, stress results, retained timeout, and
separately reported confirmations. It does not claim every raw strict check passed.

## Boundary compatibility and official parity

The earlier `configs/self-hosted.example.toml` recipe uses
`deepseek-self-hosted-2026-09-22-v1` with the legacy `dpv run` command. Accepted requests must
produce valid fixture results. Working extensions and stricter boundary
validation appear as compatibility differences. Choose
`deepseek-official-parity-2026-09-22-v1` to additionally require the dated official
HTTP behavior. Both cover the four observed discrepancy families: reasoning
history, identifier validation, thinking-mode forced tools, and strict schemas.
See [probe coverage, scoring, and reference limits](docs/self-hosted-compatibility.md).

The full compatibility preset plans 99 trials and at most 123 requests for one
endpoint with both protocols. Set `suite = "probes"` for the focused 37-trial,
43-request matrix. Skips and early failures reduce actual traffic. `plan` prints
request and output-token ceilings, concurrency, deadlines, and missing credential
environment-variable names. It never creates an HTTP client or estimates cost.

The local example explicitly disables authentication. For an authenticated
endpoint, replace `auth_none = true` with `api_key_env = "CANDIDATE_API_KEY"` and
set that variable outside the config. Credentials are never command-line values,
manifest fields, or report contents. Existing evidence directories require
explicit `--resume` and a matching manifest.

The historical `configs/providers.example.toml` diagnostic smoke example remains
available with its original 34-request ceiling per endpoint.

## Repeatability and deeper coverage

Opt-in depth suites add repeated varied prompts, long/branching tool workflows,
a schema matrix, and bounded large inputs/outputs for self-hosted endpoints:

```sh
uv run dpv plan --config configs/depth-repeatability.example.toml
uv run dpv plan --config configs/depth-workflows.example.toml
uv run dpv plan --config configs/depth-schemas.example.toml
uv run dpv plan --config configs/depth-sizes.example.toml
```

Each run includes per-prompt failure rates and uncertainty in a derived
`reliability.json` report. Larger matrices are separate presets. The
[2026-09-22 official live report](docs/calibration/official-depth-2026-09-22.md)
records both-model results, verifier fixes, and remaining failures. See the
[coverage, exact budgets, interpretation, and endpoint setup](docs/reliability-depth.md).

## Reasoning effort and special-token text

The opt-in `deepseek-effort-2026-12-15-v2` profile checks how a provider handles
effort names, the thinking switches, and literal special-token spellings. It
follows the DeepSeek API documentation retrieved on 2026-12-15 and was calibrated
against the official API the same day. Chat `reasoning_effort` and Responses
`reasoning.effort` accept `none`, `low`, `high` and `max`. `none` disables
thinking; `minimal` maps to `low`, and `medium` and `xhigh` map to `high`. With
the mode fields omitted, thinking is enabled at `high`. Chat `thinking.type`
takes precedence over `reasoning_effort` for the mode. The official API also
accepted the undocumented `ultra` as `max`. It rejected unknown names with 422
and non-string efforts with 400. The profile is not part of the bounded core.

Cases A01–A10, B01–B05 and T01–T02 send small independent sibling requests and
compare their status, reasoning presence, and the reported prompt-token counts.
For example, `minimal` must count like `low`, and four lines of `<｜User｜>` or
`</think>` must count as text. No tokenizer is needed. Plan it offline, then
run both official models in one evidence directory, with the key only in
`DEEPSEEK_API_KEY`:

```sh
uv run dpv plan --config configs/effort.example.toml --policy strict-contract-v1
uv run dpv verify --config configs/effort.example.toml \
  --endpoint flash --endpoint pro --policy strict-contract-v1 --out runs/effort
```

Each endpoint has 38 trials (with C01 as the functional control) and at most 69
requests. Five inapplicable trials send none, so 64 are sent. The run has a
138-request ceiling and 59,904 output tokens. Gates apply only within the
[recorded calibration](docs/calibration/official-effort-2026-12-15.json):
declared model, release string and variant must match. `deepseek-flash` counts
the same prompt tokens for every thinking level, so the mapping checks A03–A06,
B01, B04 and B05 are calibrated for `deepseek-v4-pro` only. The exact-request
replay of the official capture is acceptance PASS for `deepseek-v4-pro`. For
`deepseek-flash` it is INCONCLUSIVE on those 11 trials, and so is the two-model
run. To check a candidate against the same scope, set its `contract_model` and
`model_release` to the official alias and release it claims to match. The
diagnostic profile that was run, `deepseek-effort-2026-12-15-v1`, is unchanged.
See the
[cases, sources, comparison design and calibration](docs/contract-sources.md#reasoning-effort-thinking-switches-and-literal-special-token-text-december-15).

## Image input

The opt-in `deepseek-vision-2026-12-21-v2` profile checks that a provider passes
images through to the model on both protocols. It follows the DeepSeek API
documentation retrieved on 2026-12-21 and was calibrated against the official
API the same day: `deepseek-flash` accepts images in user, system and tool
messages (Responses: message items and function-call outputs), and an image in
an assistant message returns 400. DPV draws its test images in
code (`src/deepseek_provider_verifier/vision_fixtures.py`), so the repository
carries no third-party image.

Cases V01–V05 and V09 ask questions that the image alone answers: a color, a
four-character code, the colors of two images in order, an image between two
texts, a code from an image in an earlier turn, and an image that a tool returned. V06 and
V08 compare the reported prompt tokens of sibling requests that differ only in
their images: an image must add tokens, and the documented resizing must show
(images below about 544×544 count alike, as do images above about 1300×1300).
V07 sends an image in an assistant message and expects a 4xx. These checks catch
a gateway or server that rejects, drops, reorders or corrupts images, swaps
color channels or leaves image tokens uncounted. They do not measure how well
the model understands images; benchmarks such as OCRBench and MMMU do that.

Gates apply only within the
[recorded calibration](docs/calibration/official-vision-2026-12-21.json):
declared model, release string and variant must match. V06–V08 were calibrated
from one official capture. The answer checks V01–V05 and V09 were promoted only
after every variant gave the expected answer in 100 of 100 repeated official
requests. To check a candidate against the same scope, set its `contract_model`
and `model_release` to `deepseek-flash` and `DeepSeek-V4.1-Flash-1214`. The
diagnostic profile that was run, `deepseek-vision-2026-12-21-v1`, is unchanged.
Plan it offline:

```sh
uv run dpv plan --config configs/vision.example.toml --policy strict-contract-v1
```

The preset has 34 trials (with C01 as the functional control), a 48-request
ceiling and 53,248 output tokens. See the
[cases, sources and scope](docs/contract-sources.md#image-input-december-21).

## Four-request offline fixture example

The installed distribution includes `configs/offline-fixture.example.toml`, `profiles/offline-confirmation.example.json`, and a small standard-library fixture provider. The profile selects C01 for Chat and Responses in streaming and non-streaming modes: exactly four requests to one endpoint. C02, C17, and C20 attach assertions to those requests without increasing the budget.

From a source checkout, start the explicitly synthetic provider in the background, run the example, and wait for it to stop automatically after its fourth request:

```sh
python -m deepseek_provider_verifier.synthetic_fixture --max-requests 4 &
FIXTURE_PID=$!
trap 'kill "$FIXTURE_PID" 2>/dev/null || true' EXIT
dpv plan \
  --config configs/offline-fixture.example.toml \
  --profile profiles/offline-confirmation.example.json
dpv run \
  --config configs/offline-fixture.example.toml \
  --profile profiles/offline-confirmation.example.json \
  --endpoint fixture \
  --out runs/offline-confirmation
wait "$FIXTURE_PID"
trap - EXIT
```

When only the wheel is installed, extract the packaged example configuration and omit `--profile`; `dpv` resolves `offline-confirmation.example` from the installed package:

```sh
python -c 'from importlib.resources import files; print(files("deepseek_provider_verifier").joinpath("configs", "offline-fixture.example.toml").read_text(), end="")' > offline-fixture.toml
python -m deepseek_provider_verifier.synthetic_fixture --max-requests 4 &
FIXTURE_PID=$!
trap 'kill "$FIXTURE_PID" 2>/dev/null || true' EXIT
dpv plan --config offline-fixture.toml
dpv run --config offline-fixture.toml --endpoint fixture --out offline-run
wait "$FIXTURE_PID"
trap - EXIT
```

Stop an unfinished fixture with `kill "$FIXTURE_PID"`. The fixture accepts only the two documented API paths and the model label `synthetic-fixture-model`; it is not a general proxy or mock service.

This example verifies only the explicitly labeled synthetic fixture contract. Its PASS is not official calibration and says nothing about a DeepSeek service or model identity. To repeat cases or expand the matrix, copy the custom profile, raise its per-protocol, per-endpoint, and total ceilings deliberately, set `run.repetitions`, and review the plan before running. The planner rejects configurations whose repeats exceed the declared profile budget.

## Compare and render stored evidence

Run multiple endpoints together by repeating `--endpoint`; `execution_order = "paired"` interleaves the selected endpoints case by case:

```sh
dpv run --config providers.toml \
  --endpoint reference --endpoint candidate \
  --out runs/paired
dpv compare runs/paired runs/paired \
  --reference-endpoint reference \
  --candidate-endpoint candidate \
  --model-map deepseek-flash=internal-flash-alias \
  --out runs/comparison
dpv report runs/comparison --format markdown
```

Different served model labels require an explicit `--model-map REFERENCE=CANDIDATE` or matching `contract_model` declarations. This mapping expresses operator intent; it does not authenticate weights. Add `--quality-policy policy.json` to enable quality gates. Without a policy, quality metrics remain descriptive and are labeled `INCONCLUSIVE (report only)`. Insufficient repeated prompt evidence or an unknown model release also prevents a quality PASS.

Each run stores `manifest.json`, hash-chained `attempts.jsonl` and `results.jsonl`, `evidence-index.json`, authoritative `summary.json`, derived `summary.md`, and `junit.xml`. Comparison loading validates the manifest, every available journal and checkpoint, aggregate counts, completion state, budget usage, and evidence references. Legacy records without an explicit HTTP completion marker remain unavailable; an HTTP status alone is never treated as proof that an exchange completed.

## Evidence and reference policy

Rules record their source URL, section, retrieval date, and optional source hash. Project-policy fixtures are labeled separately from documented provider behavior. Raw prompts, responses, and reasoning traces stay in local per-attempt evidence and are linked rather than copied into default summaries. Nothing is uploaded automatically.

Capture a fresh reference with the same profile, dataset, scorer revision, budgets, and date window as the candidate. Treat mutable model aliases as time-dependent labels: timestamp them, record the declared release, and remeasure them with the candidate. Never silently reuse an older alias baseline as current evidence.

Exit status `0` means all selected required gates completed and passed. Status `1` means completed evidence contains a required failure. Status `2` takes precedence for invalid setup, interruption, incomplete work, required execution errors, or an inconclusive required gate.

## Measured results

The September 22 follow-up tested official `deepseek-flash` and
`deepseek-v4-pro`: **696 inference requests** across both protocols, plus three
metadata/file-lifecycle requests. The frozen live run used merged revision
`a97566f`; the request and expectation corrections below were verified offline.

Select `deepseek-official-full-2026-09-22-v1` with the supplied two-model config:

```sh
uv run dpv plan --config configs/official-full.example.toml
```

The `full` preset means all shipped C01–C24 variants: 86 trials per model and a
212-request total ceiling. Exact-request replay of **198 saved responses** with
the corrected fixtures yields **154 PASS, 14 INCONCLUSIVE, 4 SKIP**, with 786
passing assertions and zero failed assertions. This fix made no additional live
calls. Both models have the same result: 77 PASS, 7 INCONCLUSIVE, 2 SKIP.

The profile enables 41 rules only within their recorded model/variant scopes.
Ambiguous tool choice (C10), reasoning omission (C15), and Responses option
effects (C24) stay diagnostic; Chat C06/C23 are inapplicable. A full run therefore
returns **exit 2**, even when all calibrated assertions pass. This is not a claim
of complete API conformance. Supplementary instruction-following mismatches,
validation differences, budget exhaustion, and lack of demonstrated vision
remain recorded limitations; acceptance alone never establishes capability.
See the [two-model calibration record](docs/calibration/official-both-models-2026-09-22.json)
and [scope and replay instructions](docs/contract-sources.md#official-two-model-catalog-calibration-september-22).
Candidate deployments remain untested.

### Historical Flash smoke calibration

Version 0.1.0 is a release candidate with scoped official calibration. Select
`profile = "deepseek-flash-smoke-2026-09-21-v1"` to use the calibrated Flash smoke
rules. The example's `deepseek-api-2026-09-21` base profile remains diagnostic.

| Endpoint/model | Protocol and observed settings | Evidence and limits |
| --- | --- | --- |
| Official `deepseek-flash` | Chat: 12 smoke trials, 15 requests; selected thinking/non-thinking and stream/non-stream variants | Measured assertions passed; exact per-rule scope recorded |
| Official `deepseek-flash` | Responses: 12 smoke trials, 15 requests; same selected smoke matrix | Measured assertions passed; exact per-rule scope recorded |
| Official V4 Pro / other models | Not covered by this September 21 smoke run | V4 Pro follow-up is recorded separately above |
| Candidate / direct engine / SMG | No live coverage | Deferred by operator choice |
| Installed CLI at `8b12f73` | Official Flash C01, both protocols and stream settings, four requests | Separate live confirmation: 4 HTTP 200, 4 PASS, 23 passing assertions |
| Current scorer after final review fixes | Both protocols; synthetic fixtures and exact-request replay of the 34 captured responses | Offline verification only; no additional live calls |

The official observations comprise **30 HTTP 200 responses and 197 passing
measured assertions across 24 trials**, collected on September 21, 2026 at
20:09–20:10 America/Los_Angeles using runner `bc3a9cc`. Their original diagnostic
results remain INCONCLUSIVE. The new profile promotes only the 19 observed rules
within their enumerated variants; it does not imply full protocol conformance.
Usage option branches, reasoning-effort strength, unknown checkpoint identity,
and quality equivalence remain outside the claim. See [calibration provenance
and exact limitations](docs/contract-sources.md).

A [separate CLI confirmation](docs/calibration/official-flash-cli-confirmation-2026-09-21.json)
ran at **22:35:53–22:35:59 PDT on September 21** using immutable `8b12f73`,
with exit 0 and verified evidence integrity. Total September 21 session traffic was **34
requests**. This predates the final streaming-envelope fixes; those changes
were checked offline against synthetic corruption tests and both captured runs.
The original calibration record and hashes remain unchanged.

Offline CI tests Python 3.11 and 3.14, checks schemas against runtime records,
exercises valid and seeded-fault fixtures, and checks wheel/sdist contents plus
a fresh installed CLI outside the checkout. The [manual live workflow](.github/workflows/live.yml)
is separate, unscheduled, and requires operator-managed environment protection
and credentials. It uploads only an allowlisted content-free summary. See
[reproducibility and CI setup](docs/reproducibility.md).
