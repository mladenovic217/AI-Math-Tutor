# API reference

The backend runs on http://127.0.0.1:8000. Interactive documentation: http://127.0.0.1:8000/docs.
The API is meant for the local frontend: it has no login and no rate limiting.

## `GET /health`

```json
{ "status": "ok", "ai_configured": true }
```

## `POST /api/chat`

```json
{
  "mode": "direct",
  "ui_language": "en",
  "messages": [{ "role": "user", "content": "Solve 2x + 3 = 7" }]
}
```

- `mode`: `direct` or `socratic`
- `ui_language`: `en` or `sl` (fallback language for the reply)
- `messages`: the whole conversation so far, oldest first, at most 50; the last one must be
  from the user. Student messages may have up to 4,000 characters and tutor messages up to
  32,000. The frontend shortens longer conversations before sending.

Success:

```json
{"reply": "...", "incomplete": false, "verification": {"status": "verified", "reason": null}}
```

`incomplete` is `true` when the AI stopped before the end of its answer (e.g. it reached its
maximum length); the text is still returned.

`verification` is the SymPy check of the final answer (`**Final answer:**` /
`**Končni odgovor:**` line). `status` is `verified`, `mismatch` or `unsupported`; `reason` is a
short code (`null` when verified):

| `reason` | Meaning |
|---|---|
| `answer_differs` | (mismatch) The final answer is not the correct result |
| `inconsistent_answer` | (mismatch) The final answer states different values, e.g. $x = 3 = 4$ |
| `not_direct_mode` | Socratic replies are not verified (they do not give the answer) |
| `incomplete_reply` | The reply was cut off |
| `follow_up_message` | Only the student's first message is verified (a later one is often a step, not a new problem) |
| `problem_not_recognized` | The message is not a supported problem (e.g. a word problem or a system) |
| `problem_not_supported` | Recognized, but not supported yet (e.g. a cubic equation) |
| `no_final_answer` | The reply has no final-answer line |
| `answer_not_recognized` | The final answer could not be read safely (e.g. several unnamed values, or extra math such as a check on the final-answer line) |
| `comparison_undecided` | SymPy could not prove the answer equal or different |
| `internal_error` | Unexpected error (logged); the reply itself is still returned |

The expected answer is never sent to the browser.

## `POST /api/transcribe`

Reads the math problem in a photo. Nothing is stored.

```json
{ "image_base64": "/9j/4AAQ...", "mime_type": "image/jpeg" }
```

- `image_base64`: the image file in standard base64, without a `data:` prefix; at most 4 MB
  after decoding. The frontend sends a resized JPEG, usually well under 1 MB.
- `mime_type`: `image/jpeg`, `image/png` or `image/webp`. The file content must match it.

Success:

```json
{"text": "Solve x^2 - 7x + 12 = 0", "incomplete": false}
```

`text` is plain text (keyboard notation such as `x^2`, `3/4`, `sqrt(2)`, at most 4,000
characters) for the student to check before sending it to `/api/chat`; `[?]` marks a part
that could not be read (a text of only `[?]` marks is reported as `no_math_found`). `incomplete` is `true` when the text may be cut off. Errors specific
to this endpoint (all 422): `invalid_image` (not valid base64, or the content is not the
declared type), `image_too_large` and `no_math_found` (the photo shows no readable math
problem). AI errors are the same as for `/api/chat`, plus 503 `image_not_supported` if the
configured provider cannot read images.

## Errors

Errors always return `{"code": "...", "detail": "..."}`:

| Status | `code` | Meaning |
|---|---|---|
| 422 | `conversation_too_long` | More than 50 messages |
| 422 | `message_too_long` | A message is longer than its limit |
| 422 | `invalid_request` | Any other invalid request (validation error) |
| 400 | `invalid_request` | The last message is not from the user |
| 503 | `ai_not_configured` | No API key, or the model is not available for the key |
| 503 | `ai_auth_failed` | The API key was rejected |
| 429 | `rate_limited` | Too many requests or quota used up |
| 504 | `ai_timeout` | The AI did not answer in time |
| 503 | `ai_unavailable` | The AI service is down or unreachable |
| 502 | `invalid_ai_response` | The AI answer was empty or blocked |
| 502 | `ai_error` | Any other AI error |

Details of errors are written to the backend log only, never to the browser, and never include the API key.
