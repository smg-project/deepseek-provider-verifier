# DeepSeek image input: bounded capture

- Retrieved at: `2026-12-21T08:05:03Z` (00:05 PST)
- Excerpt hash input: exact UTF-8 quote bytes, without a trailing newline. Each
  quote was matched against a local text extraction of the page.
- The full third-party pages are intentionally excluded from the repository.

## Vision guide

- Official URL: <https://api-docs.deepseek.com/guides/vision/>
- Captured HTML SHA-256: `e427c89690f9a4eed7202b6721fd57137ca79e0687eac4b77ecab409a117e8cc`
- Selection context: the model that accepts images (`deepseek-flash`, served by
  DeepSeek-V4.1-Flash-1214), image formats, "Token Usage" and "Restrictions".

Excerpt SHA-256 `2a1ad78aea7a75133036c695474ce08908819e774bbcd20c48ed360e91a648bb`:

> Supported image formats: JPEG, PNG, GIF, and WebP.

Excerpt SHA-256 `f50857584c9414eadb4580a850119bec04fc3bddde8db3a5e9e3c5bd7a283a57`:

> Images are converted into tokens based on their dimensions, and these tokens are billed together with your text tokens.

Excerpt SHA-256 `c1f7814634d68dd3aa6a2435d3a77eef9d605b8008ae1572f0f74c9211d80881`:

> Images with a total pixel count below roughly 544×544 are scaled up while preserving their aspect ratio.

Excerpt SHA-256 `d6bc211dd25d48936798d9eb929f8e049141fc3d621887ce164cb7f2fcf01556`:

> Larger images are scaled down while preserving their aspect ratio, so that the total pixel count after resizing is roughly that of a 1300×1300 image.

Excerpt SHA-256 `3d6a8dc981d69d7dcf092915890879530df6270debad29e17862988119ed48e2`:

> As a result, there is an upper bound of 1024 tokens per image: for example, a 2000×2000 image and a 5000×5000 image consume the same number of tokens after resizing. When a request contains multiple images, each image is counted independently under the same rule — there is no separate calculation for multi-image requests.

Excerpt SHA-256 `b2db84749ceaf6957ed0df1ffd764cc46ac17a3f1519f099fe809edb3ad41b7e`:

> Images are supported in user, system and tool messages. Images in assistant messages return a 400 error.

The page's token calculator is client-side and labeled an estimate; the guide
defers exact counts to the usage the API returns. Exact image token counts are
therefore calibration evidence, not documentation.

## Chat Completions reference

- Official URL: <https://api-docs.deepseek.com/api/create-chat-completion/>
- Captured HTML SHA-256: `95a350259f6e6375c63d2214304f2ebe0643abefc4ef9ee4c8a2575bc14b7070`
- Selection context: request body, `messages[].content` of the user and tool
  messages, and the image content part: its `type` and the `url` field of its
  `image_url` object.

Excerpt SHA-256 `23c0dd0ef1ad957e2bb9ec06026d969b568ddb978ea30380776a0a63a67d72ea`:

> The contents of the user message. Either a string, or an array of content parts (for image input).

Excerpt SHA-256 `eca08fbdcb7d13b8780dfb35bdfc48b5f3c38f892fc47aeb2910c18d1150cb27`:

> The contents of the tool message. Either a string, or an array of content parts (for image input).

Excerpt SHA-256 `0456c12fe1f0fff3cd91fd686c4e539c9d6da4c607117f9f35e8904c3d7b98d4`:

> The type of the content part, in this case image_url.

Excerpt SHA-256 `a7dbd4b3135d22f388b72d7212163dada8f50cf04ee3d2b1f7dc77c58f87a6b3`:

> Either an http(s) URL of the image (max 8192 characters) or a base64-encoded data URL (data:image/jpeg;base64,...).

## Responses reference

- Official URL: <https://api-docs.deepseek.com/api/create-response/>
- Captured HTML SHA-256: `0c1d9673607a0a2ff3aad779ab893641f0248671af02b230822169f9522490f7`
- Selection context: request body, `input[]` content parts of type
  `input_image`, and the part's `image_url` field.

Excerpt SHA-256 `60875d965311d01bb0069920dc1f6fd9043e1e8455acf4cf5c18c7de82e3e69f`:

> An image content part. Processed as a real image. Allowed in user / system / developer message items and in the output of function_call_output / custom_tool_call_output items; images in assistant messages return a 400 error.

Excerpt SHA-256 `959dc0abc5c1940412b361f815514533a3128dd67efab3180ad6cb6805192172`:

> The type of the content part, in this case input_image.

Excerpt SHA-256 `bbf0387126d8d79ecc98061f8f316abdc71d8cc918866c3578fb3c25e2181610`:

> The image source, either an http(s) URL of the image (max 8192 characters) or a base64-encoded data URL (data:image/jpeg;base64,...).

## Models and pricing

- Official URL: <https://api-docs.deepseek.com/quick_start/pricing/>
- Captured HTML SHA-256: `6e125bc1b2492bb43c6b0457339500964e2023c845b162962ebf1f3cd6b201f3`
- Selection context: the model details table, whose Vision row marks
  `deepseek-flash` as supported and `deepseek-v4-pro` as not supported.

This capture establishes reviewable documentation provenance only. It is not
live endpoint evidence and does not calibrate any rule.
