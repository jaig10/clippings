# OpenShorts Windows detail-stage diagnostic

## Finding

The pinned small CPU model returned `window_001, 0–25 s` before source-time processing. Those numbers exactly match the literal JSON example in the prompt. The selected scoring window runs from `5.33` to `96.98 s`. The model's proposed start is outside that window, so the existing validator correctly rejected the response.

The failure occurs at the detail model boundary. The backend extracts JSON from the provider response and validates it with Pydantic before `windows_cli_model.select` reads the window ID and timestamps. Clamping, word snapping, rendering and adapter ingestion occur later. The repeated example values implicate the prompt, and a second trial shows that removing the example alone is insufficient.

## Replay

The replay used the saved G2 local ASR checkpoint from the Phase G single-engine retry, the original source duration of 492.54 s, and the same pinned OpenShorts port (`3200a8690526e22640950bb9ad450ee8e1263762`). The Windows model profile used the same llama.cpp executable and Qwen 2.5 0.5B model, a 4,096-token context, three CPU threads, temperature 0.1 and seed 42. The existing application and engine checkouts served as the read-only baseline. The replay recorded the reconstructed prompts and decoded responses locally before the source-span check. The original Phase G run did not retain full request and response bodies.

The existing window builder produced seven source-absolute windows. Three scoring calls matched the original G2 retry's token counts for each call. Both detail requests used those same seven windows and the production response schema, model settings and existing strict validator.

| Detail request | Decoded response | Validation | Prompt / completion tokens |
| --- | --- | --- | ---: |
| Existing prompt | `window_001`, `0.0–25.0 s` | Invalid source span | 2,166 / 42 |
| Prompt without the literal timed example | Empty `shorts` list | Exactly one clip required | 2,134 / 7 |

Both detail requests finished normally within their read deadline. The private loopback provider was stopped after replay. This exercised the model and validator boundaries without running ASR again or exporting video.

## Narrow next step

Test a Windows-only detail contract that requires one identifier from an enumerated list of valid transcript-derived spans. The engine can resolve that identifier to source-absolute seconds and enforce the same window and duration checks. Keep titles and hooks as model-authored metadata, and fail closed if the model cannot return a valid identifier. Qualify the change on the saved G2 input through the full native runner, including rendering, media validation and cleanup. Preserve the accepted source pin and patch until the replacement revision and evidence are independently reviewed.

The Phase G editorial comparison remains open. This diagnostic establishes why G2 failed before rendering but provides no playback evidence. [Phase G findings](PHASE_G_USAGE_VALIDATION_FINDINGS.md)
