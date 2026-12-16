# DeepSeek reasoning effort and thinking switches: bounded capture

- Retrieved at: `2026-12-15T19:15:04Z` (11:15 PST)
- Excerpt hash input: exact UTF-8 quote bytes, without a trailing newline. Each
  quote was matched against a local text extraction of the page; whitespace that
  the extraction inserted before punctuation around inline code was removed.
- The full third-party pages are intentionally excluded from the repository.

## Chat Completions reference

- Official URL: <https://api-docs.deepseek.com/api/create-chat-completion/>
- Captured HTML SHA-256: `a40f8c9701a56eb6d35a0ed22fdf38b63b695db8afc139bfb337dc8a414ea2a1`
- Selection context: request body, `thinking` (object, nullable) and
  `reasoning_effort` (string; possible values `none`, `low`, `high`, `max`).

Excerpt SHA-256 `260f03f3f94f9befce68e919b018c12ddc8a07ace93aab89f5dc8b77796a964a`:

> When thinking is omitted or null, the mode follows reasoning_effort; if reasoning_effort is also omitted, thinking is enabled. When this object is provided, type is required and takes precedence over reasoning_effort for selecting the mode.

Excerpt SHA-256 `a6ce55105c08ba00bb12c3e7e6e8ceb0c7f1496e9bf767b5b63d89e2e1559da1`:

> none disables thinking mode; low / high / max enable thinking mode. The default effort is high. For compatibility with existing software, minimal is accepted and mapped to low, and medium / xhigh are accepted and mapped to high.

## Responses reference

- Official URL: <https://api-docs.deepseek.com/api/create-response/>
- Captured HTML SHA-256: `364d945ec47f08b86f216eedf9627cb7c3393d71591dfeabbf55f122b75d8fd0`
- Selection context: request body, `reasoning` (object, nullable) and
  `reasoning.effort` (string; possible values `none`, `low`, `high`, `max`).

Excerpt SHA-256 `d846f32f4aec2ec5a9949499f797691c6018da4a66505fe8e0ab1a91fd518186`:

> none disables thinking mode; low / high / max enable thinking mode. If not set, the model's default thinking behavior is used (enabled by default). For compatibility with existing software, minimal is accepted and mapped to low, and medium / xhigh are accepted and mapped to high.

## Model listing

`GET https://api.deepseek.com/models` at `2026-12-15T19:13:39Z` (response body
SHA-256 `aa21491a7ec7b7a3276451dcd581b15404bb00370999ed5f2805c67b3912a9a1`, not
committed) listed:

| id | name | `effort.supported_levels` | `effort.default_level` |
| --- | --- | --- | --- |
| `deepseek-flash` | DeepSeek-V4.1-Flash (badge `1214`) | `low`, `high`, `max` | `high` |
| `deepseek-v4-pro` | DeepSeek-V4-Pro | `low`, `high`, `max` | `high` |

This capture establishes reviewable documentation provenance only. It is not
live endpoint evidence and does not calibrate any rule.
