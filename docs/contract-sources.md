# Contract sources and calibrated scope

The `deepseek-api-2026-09-21` profile records proposed assertions from the official
DeepSeek API documentation. It remains entirely diagnostic and non-gating. The
pages were retrieved on 2026-09-22 UTC (2026-09-21 America/Los_Angeles), with
SHA-256 provenance in each applicable rule and the [source capture index in the
sanitized calibration record](calibration/official-flash-2026-09-21.json).
Captured documentation is a research input; it is not live provider evidence.

| Source | Official URL | Scope |
| --- | --- | --- |
| Chat Completions reference | <https://api-docs.deepseek.com/api/create-chat-completion/> | Chat request, response, streaming, usage, and tool-choice fields |
| Responses reference | <https://api-docs.deepseek.com/api/create-response/> | Responses request, response items, and typed streaming events |
| Responses guide | <https://api-docs.deepseek.com/guides/responses_api/> | Stateless operation, ignored options, and tool-call behavior |
| Thinking mode guide | <https://api-docs.deepseek.com/guides/thinking_mode/> | Reasoning mode and conversation replay requirements |
| Tool calls guide | <https://api-docs.deepseek.com/guides/tool_calls/> | Function tool request and response structure |

The bounded [Chat reference capture](sources/deepseek-chat-2026-09-21.md) retains
the source URL, retrieval time, full-page hash, selected excerpt, and excerpt hash
without committing the third-party page. Full third-party captures and raw live
journals remain local. Original fixture policies are separately labeled
`project-policy`; official source claims remain `documented` even when their
specific observed variants become calibrated.

## Official Flash smoke calibration, revision 1

`deepseek-flash-smoke-2026-09-21-v1` promotes 19 rules only for the exact 24 smoke
variants recorded in its `conditions.calibrated_variants`, and only when the
endpoint's `contract_model` (or served model if unset) is `deepseek-flash`.
Unmatched variants and models downgrade to diagnostic, preserving measurements
and keeping required trials INCONCLUSIVE even if another generic gate matches.
Only a trailing repetition suffix `.r<integer>` is removed when matching variants.
A present scope must be a nonempty list of unique nonempty strings. Profiles
without this optional scope retain their existing semantics.

The official run used reviewed runner
`bc3a9cce705aa53161bfbf1037be397b5d05a7e0` between **2026-09-21 20:09:48 and
20:10:17 America/Los_Angeles**. Its 30 requests all returned HTTP 200; all 197
measured assertions across 24 trials passed. Those original results remain
INCONCLUSIVE under their original diagnostic profile; promotion does not rewrite
history. The sanitized record includes the exact rule-to-variant mapping,
settings, available response model/time metadata, source hashes, original
manifest/profile/dataset hashes and six original artifact hashes. The original
credential scan was clean, including decoded persisted bodies.

The new profile's assertions are bounded by the observed workload:

- Chat usage placement was observed with `stream_options.include_usage` **omitted**.
  Explicit `true`/`false` branches and C24 remain uncalibrated.
- Responses stateless calibration supports the tested full-history tool replay
  with `store=false`. It does not demonstrate that `store` or
  `previous_response_id` are unsupported; those probes remain diagnostic.
- No reasoning-effort-strength behavioral claim was calibrated.
- Only C01/C03/C05/C07/C11/C13/C14 smoke variants were requested, with
  C02/C17/C20 attached assertions. The complete C01–C24 matrix, V4 Pro, and
  candidate/direct-engine/SMG deployments were not exercised.

The immutable model checkpoint remains `unknown`. API observations support this
captured alias and scope without authenticating weights or enabling
quality-equivalence gates. Candidate alias mappings are operator declarations,
not proof of model identity. Final installed-CLI live confirmation is separate from this original calibration.
The [dated CLI addendum](calibration/official-flash-cli-confirmation-2026-09-21.json)
records `8b12f73` at 22:35:53–22:35:59 PDT on September 21: four HTTP 200
responses, four PASS trials, 23 passing assertions, exit 0 and verified integrity.
This makes 34 session requests without changing the original calibration.

Final review tightened Chat streaming envelope/identity and initial assistant-role
checks, and applied the existing Responses envelope requirement to its terminal
snapshot. The captured Chat response schema documents required chunk ID, object,
created timestamp and model; IDs and timestamps stay constant. Continuation role
may be omitted or null (as in the documented final chunk). Additive fields are
retained. These scorer changes postdate both live revisions and are verified only
offline, including exact-request replay of both original captures. Neither live
run is a current-version quality baseline.


## Official two-model catalog calibration, September 22

`deepseek-official-full-2026-09-22-v1` adds a separate profile for
`deepseek-flash` and `deepseek-v4-pro`. It promotes 41 rules within enumerated
variants of the shipped C01–C24 matrix. The earlier diagnostic and Flash smoke
profiles and their source evidence remain unchanged. Model aliases remain
mutable and releases unknown; these observations do not authenticate weights.

The official run used merged revision `a97566f0aac6baec3c83e3187dd4c5b98e1b4e0c`
on September 22, approximately 10:01–10:19 America/Los_Angeles, with the user's
explicit authorization to run outside the usual window for that task. It sent
696 inference requests (365 Flash, 331 Pro): 582 HTTP 200, 105 HTTP 400, and nine
HTTP 422, with no transport or server errors. Three separate metadata requests
listed models and created/deleted only the tiny test fixture file. Original
live outcomes have not been rescored in place or presented as all passing.

Five corrections follow those observations:

- Responses C06 now sends typed properties with single-value enums. Both
  models accepted this exact schema in the follow-up capture.
- Chat C24 expects nonstream `stream_options` to be rejected with 4xx.
- Responses C08/C09 expect forced tool-choice rejection only in thinking mode;
  non-thinking cases still require valid calls. This is an observed project-policy
  expectation, not a new claim that the Responses documentation mandates it.
- C15 records reasoning-omission acceptance or rejection as diagnostic. Successful
  setup and an actual omission remain prerequisites. It cannot become PASS merely
  because a caller supplies a calibrated rule.
- C04/C23 explicitly request the lowercase color word without punctuation,
  matching their existing exact-answer oracle.

Offline verification used 198 saved responses, with every generated request
matched exactly to its original JSON payload, including multi-turn history.
C04 on both protocols, Responses C06, and Responses C23 use the corrected
`conversations` captures; other variants use `catalog` captures. The resulting
172 trials contain 154 PASS, 14 INCONCLUSIVE and four SKIP, with 786 passing and
20 inconclusive assertions, zero failed assertions and no execution errors.
This verification made **zero live requests**. Original source artifact hashes,
per-trial request/evidence hashes, and exact rule coverage are in the
[content-free calibration record](calibration/official-both-models-2026-09-22.json).

The profile intentionally keeps C10, C15, and Responses C24 diagnostic. Required
diagnostics preserve full-suite exit 2; no inference-quality gate is enabled.
Chat C06/C23 remain explicitly inapplicable. Additional probes exposed ambiguous
JSON formatting, three output-budget exhaustions, four user-field validation
differences, two remaining Pro instruction-following mismatches, and no reliable
image understanding. Clarified follow-ups resolved the ambiguous formatting and
tool-prohibition prompts; they do not erase the original observations. These
supplementary probes are outside this profile's calibrated scope.

An evidence holder can reproduce the correction without credentials or network:

```sh
uv run python scripts/replay_official_calibration.py \
  --evidence-root runs/official-full-20260922
```

The script validates the original journals and committed artifact hashes, uses
only an HTTPX mock transport, rejects any request/result mismatch, and checks
that source files are unchanged afterward. Script success means the stored
calibration was reproduced; its reported verifier exit code remains 2. Raw
captures stay private and are not included in the repository or release.

## Reasoning effort, thinking switches and literal special-token text, December 15

`deepseek-effort-2026-12-15-v1` is an opt-in profile for the effort names, the
Chat thinking switch and literal special-token spellings. It is outside the
bounded core. It was run against the official API, and
`deepseek-effort-2026-12-15-v2` promotes what that capture established (see the
calibration below). Its sources are the Chat Completions and Responses references and
the model listing, retrieved on **2026-12-15 at 11:15 PST**; the
[bounded capture](sources/deepseek-effort-2026-12-15.md) records page hashes and
hashed excerpts. In summary:

- Chat `reasoning_effort` and Responses `reasoning.effort` take `none`, `low`,
  `high` or `max`. `none` disables thinking; the other three enable it.
  `minimal` is accepted and mapped to `low`; `medium` and `xhigh` are accepted
  and mapped to `high`. The Chat default effort is `high`.
- Chat `thinking`: when omitted or null, the mode follows `reasoning_effort`; if
  that is also omitted, thinking is enabled. When given, `thinking.type`
  (`enabled` or `disabled`) takes precedence over `reasoning_effort` for the mode.
- Responses: if `reasoning.effort` is not set, thinking is enabled by default.
- `GET /models` lists `deepseek-flash` (DeepSeek-V4.1-Flash, badge `1214`) and
  `deepseek-v4-pro` (DeepSeek-V4-Pro), both with supported levels `low`, `high`,
  `max` and default level `high`.

In v1, the profile that was run, **every new rule is diagnostic and
non-gating**, because no capture existed yet. Each v1 rule records
`conditions.gate_candidate`: `true` where the expected outcome is documented
(or, for T01/T02, project policy), `false` where the official answer was not
documented. Those cases held `null` placeholders that the calibration filled
(`effort-v2` templates). C01 is included unchanged as the functional control that
`dpv verify` requires; its two rules keep their September 22 calibration for both
models in both profiles.

| ID | Sibling requests, in order | Assertions (current catalog) | v1 candidate | v2 gate |
| --- | --- | --- | --- | --- |
| A01 | Chat: effort `none`; `thinking.type` disabled. Responses: effort `none` | 200, no reasoning; Chat prompt tokens equal | yes | both models |
| A02 | `low`, `high`, `max` | 200 and reasoning for each | yes | both models |
| A03 | `low`, `minimal`, `high` | 200 and reasoning; `minimal` counts like `low`, decisive only if `high` differs | yes | pro |
| A04 | `high`, `medium`, `low` | as A03: `medium` counts like `high`, `low` differs | yes | pro |
| A05 | `high`, `xhigh`, `max` | as A03: `xhigh` counts like `high`, `max` differs | yes | pro |
| A06 | `ultra`, `max` | 200 and reasoning; `ultra` counts like `max` (observed) | no | pro |
| A07 | `turbo`, `HIGH` | HTTP 422 for each (observed; v1 expected 400) | yes | both models |
| A08 | integer `37` | HTTP 400 (observed) | no | both models |
| A09 | string `"37"` | HTTP 422 (observed) | no | both models |
| A10 | number `0.5` | HTTP 400 (observed) | no | both models |
| B01 | Chat: both mode fields omitted; `high`; `low` | reasoning; omitted counts like `high`, `low` differs | yes (Responses SKIP) | pro |
| B02 | Chat: `thinking.type` disabled with `high` | 200, no reasoning | yes (Responses SKIP) | both models |
| B03 | Chat: `thinking.type` enabled with `none` | 200, reasoning | yes (Responses SKIP) | both models |
| B04 | Chat: enabled with `low`; `minimal`; `high` | reasoning; enabled+`minimal` counts like enabled+`low`, enabled+`high` differs | yes (Responses SKIP) | pro |
| B05 | Responses: `reasoning` omitted; `high`; `low` | reasoning; omitted counts like `high`, `low` differs | yes (Chat SKIP) | pro |
| T01 | Four lines `function`; four lines `<｜User｜>` | marker request counts more than one prompt token above the plain one | yes | both models |
| T02 | Four lines `function`; four lines `</think>` | as T01 | yes | both models |

Unless a row names one protocol, the case runs on both: Chat sends
`reasoning_effort` with `thinking` omitted, and Responses sends
`reasoning.effort`. A01 on Responses has no thinking-object sibling. T01/T02
state no controls, so they use the case mode's ordinary non-thinking fields.

Each step states its mode fields in `reasoning_controls`, which the runner sends
exactly, omitting unstated ones; values are not validated, so undocumented values
can be probed. A `sibling_requests` case sends each step as an independent
one-message request and continues after a 4xx. Comparisons use the reported
`usage.prompt_tokens` (Chat) or `usage.input_tokens` (Responses), so no tokenizer
is needed. An equality is decisive only when the named discriminating sibling
counts differently; if, for example, `low` and `high` render to the same count on
a model, A03 cannot tell `minimal`→`low` from `minimal`→`high` and stays
INCONCLUSIVE. A `null` status, reasoning or relation is a calibration placeholder
with a `pending` note: the observation is recorded as INCONCLUSIVE and never
fails.

T01/T02 compare the marker with a same-length plain word instead of removing it.
Removing a marker also changes how the neighbouring newlines merge, so one control
token can still raise the count by two. Here only four lines differ, and each
sits between newlines. DeepSeek's byte-level BPE pre-tokenizer splits letter
runs from punctuation runs, so literal `<｜User｜>` is at least three pieces
(`<｜`, `User`, `｜>`) and literal `</think>` at least three (`</`, `think`, `>`),
each line including its newline in the last piece. A plain line is `function`
and a newline, two tokens if `function` is one token as expected for a
code-trained vocabulary. A control-token reading costs the same two tokens per
line, a difference of zero; a literal reading costs at least one more per line,
at least four over four lines. Requiring a difference greater than one keeps a
margin on both sides, and the comparison stays decisive as long as `function` is
at most two tokens.

Calibration is a separate, dated step: run the diagnostic profile against both
models, then publish a new profile that promotes only what passed, with `models`,
`calibrated_variants` and `calibration_evidence`. Each `null` placeholder is
replaced with the observed status or relation in a new case dataset version. The
diagnostic profile and its results stay unchanged.

## Official effort calibration, December 15

The user cleared one live run of `deepseek-effort-2026-12-15-v1` outside the
usual 20:00–22:00 America/Los_Angeles window. It was planned at **13:20:28 PST
on 2026-12-15**, and its artifacts were last written at 13:21:59 PST. It ran
revision `561b61d` against `https://api.deepseek.com/` for `deepseek-flash`
(declared `DeepSeek-V4.1-Flash-1214`) and `deepseek-v4-pro` (declared
`DeepSeek-V4-Pro`). It sent 128 inference requests, 64 per model: 108 HTTP 200,
8 HTTP 400 and 12 HTTP 422, with no transport or server errors. Evidence
integrity was verified. The original result was 8 PASS, 58 INCONCLUSIVE and
10 SKIP, with exit 2 and acceptance INCONCLUSIVE. Raw captures stay private; the
[content-free record](calibration/official-effort-2026-12-15.json) holds the
original manifest, profile and dataset hashes and the artifact hashes. It also
holds per-trial request and evidence hashes, the reported prompt-token counts,
and the replay results.

Observed prompt tokens (identical on both protocols):

| Requests | `deepseek-flash` | `deepseek-v4-pro` |
| --- | --- | --- |
| effort `none`; `thinking.type` disabled | 11; 11 | 11; 11 |
| `low`, `minimal`, `enabled`+`low`, `enabled`+`minimal` | 37 | 11 |
| `high`, `medium`, `xhigh`, omitted fields, `enabled`+`high` | 37 | 90 |
| `max`, `ultra` | 37 | 103 |
| T01 plain; `<｜User｜>` lines | 37; 49 | 37; 49 |
| T02 plain; `</think>` lines | 37; 41 | 37; 41 |

Every documented expectation held on both models, with one exception: unknown
names were rejected with HTTP 422, an unknown-variant deserialization error that
lists `ultra` among the accepted values, not 400. `ultra` was accepted and
counted like `max`. The integer `37` and the number `0.5` were rejected with HTTP
400, a JSON-body parse error; the string `"37"` was rejected with HTTP 422. Both
special-token spellings counted as text: +12 and +4 tokens over four lines.

`deepseek-flash` counted 37 prompt tokens for every thinking level. On flash, the
prompt-token comparisons of A03–A05, B01, B04 and B05 are therefore
INCONCLUSIVE: the discriminating level ties. A06's equality is not decisive
there either. Other effects of the level remain possible but are not measured.

`deepseek-effort-2026-12-15-v2` keeps the v1 workload and request payloads. The
catalog changes only the expectations of A06–A10 (dataset `effort-v2`). The
profile promotes every applicable effort rule within its recorded variant,
scoped by `models`, `model_releases` and `calibrated_variants`:

- both models: A01, A02, A07–A10, B02, B03, T01 and T02;
- `deepseek-v4-pro` only: A03–A06, B01, B04 and B05.

A06–A10 are `observed`, not `documented`: these statuses are official behaviour
that another provider could reasonably differ on. They are promoted because the
profile targets parity with the official API and the capture covers both models
and protocols. A06 compares `ultra` with `max` only. That `max` differs from
`high` comes from A02 and A05 of the same capture (90 versus 103 on pro), which
is why A06 is pro-only. Adding a `high` sibling would change A06's requests and
needs a new capture.

The calibration was reproduced by exact-request replay. Every planned request
equalled the captured request for its endpoint, case and step, and the captured
responses were served back with zero live calls:

```sh
uv run python scripts/replay_effort_calibration.py --evidence runs/effort-2026-12-15
uv run python scripts/replay_effort_calibration.py --evidence runs/effort-2026-12-15 \
  --endpoint pro --out runs/effort-2026-12-15-replay-v2-pro
uv run dpv assess runs/effort-2026-12-15-replay-v2-pro \
  --out runs/effort-2026-12-15-assess-v2-pro --policy strict-contract-v1
```

The first command must reproduce the record. Under v2 the two-model replay gives
55 PASS, 11 INCONCLUSIVE (the flash mapping trials) and 10 SKIP, with zero failed
assertions and exit 2. Under `strict-contract-v1`, acceptance is PASS (exit 0)
for `deepseek-v4-pro` alone, and INCONCLUSIVE for `deepseek-flash` and for the
two-model run. A replay directory is new scoring of old exchanges, not a live run.

## Image input, December 21

`deepseek-vision-2026-12-21-v1` is an opt-in profile for image input on both
protocols, outside the bounded core. Its sources are the Vision guide, the Chat
Completions and Responses references and the models and pricing page, retrieved
on **2026-12-21 at 00:05 PST**; the
[bounded capture](sources/deepseek-vision-2026-12-21.md) records page hashes and
hashed excerpts. In summary:

- `deepseek-flash` (DeepSeek-V4.1-Flash-1214) accepts images; `deepseek-v4-pro`
  does not. Formats are JPEG, PNG, GIF and WebP.
- Chat user and tool message content is a string or an array of content parts.
  An image part is `{"type": "image_url", "image_url": {"url": ...}}` on Chat
  and `{"type": "input_image", "image_url": ...}` on Responses; the URL may be a
  base64 data URL.
  Images are allowed in user, system and tool messages; Responses allows them in
  message items and in `function_call_output` and `custom_tool_call_output`.
  An image in an assistant message returns 400.
- Image tokens are billed with text tokens. Images below roughly 544×544 are
  scaled up to about that size, and images above roughly 1300×1300 are scaled
  down to about that size, so one image costs at most 1024 tokens; each image in
  a request is counted on its own. The guide does not say what happens between
  those sizes: V08's comparisons for its 1024-pixel image assume that image keeps
  its size, since the scale-down targets a pixel count it is already below.

The test images are generated by DPV (`vision_fixtures.py`): solid primaries,
black-on-white codes drawn from DPV's own 5×7 glyphs, and solid grays of a given
size. No third-party image, font or dataset is involved, and the expected
answers are DPV's choice of question about its own drawing, hence
`project-policy` evidence for the answer cases. The primaries make a red/blue
channel swap visible; the codes make pixel corruption, transposition and
truncation visible.

| ID | Request | Expected | Evidence |
| --- | --- | --- | --- |
| V01 | one blue image: "which color?" (both modes, both stream settings) | `blue` | project-policy |
| V02 | one image of `7KX4`: "which four characters?" (both modes, both stream settings) | `7KX4` | project-policy |
| V03 | red then green image: "color of each image, in order?" | `red-green` | project-policy |
| V04 | text, red image, text | `red` | project-policy |
| V05 | image of `X47K` in turn 1 ("remember it"), "which four characters?" in turn 2 | `X47K` | project-policy |
| V06 | siblings: text only, one image, two images | each image adds more than 16 prompt tokens | documented |
| V07 | an assistant message holding only an image | 4xx | documented |
| V08 | siblings: one gray image of 64, 256, 1024, 1400 and 2000 px square | 64 = 256 and 1400 = 2000 prompt tokens; 1024 exceeds 256, and 1400 exceeds 1024, by more than 16 | documented |
| V09 | the `7KX4` image returned by a tool (Chat tool message; Responses `function_call_output`), `tool_choice` `none` | `7KX4` | project-policy |

In v1, as run, every V rule is **diagnostic and non-gating**, with
`conditions.gate_candidate` `true`, because no capture against the official API
existed yet. The sibling margins are lower bounds from the documented resizing,
not exact counts: the guide's token calculator is an estimate and defers to the
usage the API reports. The
[official calibration](#official-vision-calibration-december-21) below promotes
them in v2.

Not covered: more than two images in a request, a system message image, the
1024-token cap per image, the `detail` levels, http(s) URLs and `file_id`, JPEG, GIF and WebP, the request
size limit, and how well the model reads real images. The last belongs to
benchmarks such as OCRBench and MMMU, which use third-party datasets and paid
model output, and is outside this profile.

## Official vision calibration, December 21

The user cleared live runs of `deepseek-vision-2026-12-21-v1` outside the usual
20:00–22:00 America/Los_Angeles window, against `https://api.deepseek.com/` for
`deepseek-flash` (declared `DeepSeek-V4.1-Flash-1214`; `GET /models` listed
`deepseek-flash` and `deepseek-v4-pro` before each run). Raw captures stay
private; the [content-free record](calibration/official-vision-2026-12-21.json)
holds the hashes, per-trial request and evidence hashes, the reported
prompt-token counts, the repetition counts and the replay results.

**Capture.** Revision `210c477` ran the preset once, planned at **09:14:53 PST
on 2026-12-21** (artifacts last written at 09:15:29 PST): 48 inference requests,
46 HTTP 200 and 2 HTTP 400 (V07 on both protocols), no transport or server
errors, verified integrity. The result was 4 PASS and 30 INCONCLUSIVE with no
failed assertion, exit 2. A run three minutes earlier, with V03 still asking for
the two colors joined by a comma, is not a source: one Responses answer put a
space after the comma, so V03 now asks for a hyphen.

Observed prompt tokens, identical on both protocols:

| Requests | Prompt tokens |
| --- | --- |
| V06 text only; one image; two images | 11; 196; 381 |
| V08 gray image of 64, 256, 1024, 1400 and 2000 px square | 196; 196; 664; 1006; 1006 |

Each 32×32 image added 185 tokens, and the 1024-pixel image lies between the
scaled-up and scaled-down sizes, so V08's assumption that it keeps its size held.

**Repetitions.** The answer cases compare the reply with exact text, so one
capture cannot show that the official API answers them reliably: sampling varies
even at a fixed temperature, and DPV sends none, so the API's default applies.
The same revision therefore ran V01–V05 and V09 100 times each on both
protocols, planned at **11:54:41 PST on 2026-12-21** (artifacts last written at
12:42:53 PST). The measurement profile was v1's rules and cases, with the vision
preset narrowed to these six cases and its budgets raised. It sent 2,600
inference requests, all HTTP 200, none retried, with verified integrity. Every
one of the 24 variants gave the expected answer in all 100 repetitions, so each
variant's agreement rate is at least about 96.3% (Wilson 95%), not proven to be
100%.

`deepseek-vision-2026-12-21-v2` keeps the v1 workload and request payloads and
promotes rules within the recorded variant, scoped by `models`,
`model_releases` and `calibrated_variants`:

- V06–V08 (token counts and the assistant-image status) on the capture alone,
  since they do not depend on sampling;
- V01–V05 and V09 (the answers) because every variant also agreed in all 100
  repetitions.

All 18 V rules now gate for `deepseek-flash` declared as
`DeepSeek-V4.1-Flash-1214`. Promoting answer rules on repeated agreement is new
here: earlier calibrations used one capture per variant, and repeated trials
appeared only in the reliability suites, which do not gate. A disagreement on a
candidate is a FAIL; before calling it a defect, rerun that variant with
`repetitions` and compare it with a fresh reference using `dpv compare`.

The calibration is reproduced by exact-request replay of the capture, with zero
live calls; the repetition run is checked by its artifact hashes and counted
again:

```sh
uv run python scripts/replay_vision_calibration.py \
  --evidence runs/vision-2026-12-21-live2 \
  --repeat-evidence runs/vision-2026-12-21-rep100
uv run python scripts/replay_vision_calibration.py --evidence runs/vision-2026-12-21-live2 \
  --out runs/vision-2026-12-21-replay-v2
uv run dpv assess runs/vision-2026-12-21-replay-v2 \
  --out runs/vision-2026-12-21-assess-v2 --policy strict-contract-v1
```

The first command must reproduce the record. Under v2 the replay gives 34 PASS
with all 172 assertions passing and exit 0, and acceptance under
`strict-contract-v1` is PASS (exit 0). A replay directory is new scoring of old
exchanges, not a live run.
