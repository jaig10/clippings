# Phase G findings — Windows football-highlights pilot

## Scope and setup

On December 4, 2026, the owner supplied four YouTube links. All four were extended football highlights, 8:13 to 15:06 in duration. This covers the sports use case. The planned interview and educational source types would require a separate sample.

The app checkout was `2a8f1ebc9e090d32b7279c7f3b3e9ec0456f9b62`. The application code matched the accepted runtime baseline `e59f27c7f0d5ac339c82ee277554bd2e426fd24e`. The runner used the real Clips Kitty engine at `8a2e6114c3fc1d0f8b7285596db1bba8c6d1a672` and OpenShorts Windows port `3200a8690526e22640950bb9ad450ee8e1263762` from upstream `28be61e92f478393bf387108ba88b9c491bb66f2`. OpenShorts patch SHA-256 was `c2ad8bea34ac2458baf7b0c0be94de310d5ccd185e3ff549438f52c0e749eed6`.

The native Windows host had an Intel i5-10210U and 8 GB installed RAM. The trial used the previously reported workstation floors of 1 GiB free on the system drive, 10 GiB free on the data drive and 512 MiB available RAM. The initial store startup hit a concurrent SQLite WAL initialization lock. One managed restart reached schema 5, and the app handled all four source downloads with yt-dlp `2026.11.23`.

Each source was registered once. Each Compare job received one stored source with the same SHA-256 for its two executions. Clips Kitty used local Whisper tiny and the local Qwen 2.5 0.5B llama.cpp bridge, at most three clips, captions disabled and a 600-second engine deadline. The upstream video encoder selected Intel QSV for observed conversion passes. OpenShorts used local faster-whisper tiny and the same local model family in its CPU-only 420-second profile. The runner processed engines serially with the fixture disabled. Caption cues used for source references were separate from the ASR inputs.

| Alias | Duration | Original video | Investigator references |
| --- | ---: | --- | --- |
| G1 | 15:06.48 | 1080p AV1, 50 fps | 04:21 penalty and 07:55 goal call, from automatic captions |
| G2 | 08:12.54 | 1080p VP9, 29.97 fps | 00:00–00:30 opener and 06:50–07:10 equalizer, from source frames and publisher description |
| G3 | 09:06.97 | 1080p VP9, 25 fps | 05:26 attacking sequence and 06:36 finishing sequence, from publisher chapters |
| G4 | 09:45.38 | 1080p AV1, 50 fps | 07:33 and 09:00 goal calls, from automatic captions |

The owner supplied the source selection. The investigator marked the reference moments before any result for the corresponding source and recorded them locally. G2 was marked after G1 began. Cues from captions and chapter boundaries provide approximate source times. The local evidence retains source hashes, references, selected settings, job and clip metadata, raw process logs and resource samples. Source URLs, media, transcripts and private notes were kept local.

## Compare outcomes

The four original Compare jobs registered zero clips across both engines. The listed stage is the last substantiated stage in the corresponding engine log. Elapsed time is the app execution estimate and includes overhead beyond each engine's configured deadline.

| Alias | Clips Kitty | OpenShorts | Playable clips |
| --- | --- | --- | ---: |
| G1 | Timed out, 629.92 s. AV1-to-H.264 conversion was incomplete. | Failed, 302.62 s. Local ASR, scoring and detail returned. Span validation rejected 0–25 s. | 0 |
| G2 | Timed out, 613.03 s. Reached reaction scoring after one candidate and an unparseable chunk. | Unavailable. Preflight measured 120 MiB available RAM against the 512 MiB floor. No OpenShorts process launched for this Compare job. | 0 |
| G3 | Timed out, 612.50 s. Reached reaction scoring after two candidates and an unparseable chunk. The provider also logged a truncated response. | Failed, 173.73 s. Local ASR, scoring and detail returned. Span validation rejected 0–25 s. | 0 |
| G4 | Timed out, 613.59 s. AV1 conversion completed and transcription had started. | Failed, 177.34 s. Local ASR, scoring and detail returned. Span validation rejected 0–25 s. | 0 |

The three original OpenShorts launches passed resource preflight and completed local ASR. None reached rendering. The app surfaced the invalid results as `ENGINE_CRASH` with a generic no-candidate message. Clips Kitty surfaced `ENGINE_TIMEOUT` for all four attempts. The incomplete G1 conversion file failed FFprobe with a missing MP4 index. It remained an intermediate file and never appeared as a clip.

## Model and resource observations

The OpenShorts Windows profile caps each scoring call at 192 output tokens with a 75-second read timeout, and detail at 448 output tokens with a 120-second read timeout. The measured model times below sum completed calls per stage.

| Alias and attempt | ASR | Scoring calls / time / prompt → completion tokens | Detail calls / time / prompt → completion tokens | CPU time / peak job commit |
| --- | ---: | --- | --- | --- |
| G1 Compare | 92.30 s | 5 / 97.97 s / 4,351 → 218 | 1 / 60.95 s / 2,968 → 42 | 613.25 CPU s / 2,314.8 MiB |
| G3 Compare | 48.84 s | 3 / 45.89 s / 2,352 → 190 | 1 / 48.09 s / 2,250 → 66 | 367.03 CPU s / 1,893.7 MiB |
| G4 Compare | 54.98 s | 3 / 42.17 s / 2,232 → 158 | 1 / 49.34 s / 2,129 → 42 | 370.49 CPU s / 1,965.2 MiB |

Clips Kitty G1 and G4 timed out before a model completion was recorded. In the completed llama.cpp timing entries for G2, the provider recorded 6,295 prompt-evaluation and 3,450 generation timing counts, taking 121.6 s and 240.9 s respectively. G3 recorded 7,513 and 3,389 counts, taking 142.4 s and 267.5 s. These timing counts exclude work interrupted at the deadline and may reflect prompt caching.

The original Compare-run samples reached 14 MiB available physical memory. This establishes substantial resource pressure and explains the G2 preflight rejection. The OpenShorts detail validation failures and Clips Kitty timeouts have separate direct log evidence. No out-of-memory error was recorded in those executions.

## Single-engine recovery check

After available memory recovered, a single OpenShorts job used the same G2 source ID and unchanged profile. Preflight measured approximately 633 MiB available RAM and passed. The execution failed after 192.45 s when detail again returned the invalid 0–25 s span. Local ASR took 74.50 s. Three completed scoring calls took 46.26 s and used 2,269 prompt and 127 completion tokens. One detail call took 41.00 s and used 2,166 prompt and 42 completion tokens. The launcher recorded 397.90 CPU seconds and 1,885.7 MiB peak job commit. The original G2 Compare result remains recorded as unavailable.

## Playback, reference coverage and cleanup

The app registered zero clips in all five jobs. Playback, caption accuracy, framing, editorial dispositions and reference-moment coverage are unavailable. There were zero sources with playable clips from both engines, against a minimum of three for an editorial comparison. The pilot therefore establishes failure modes on these Windows sports inputs. The first production-facing UX issues are the fresh-store startup race and the generic error labels that obscure the failed stage.

The managed shutdown completed. The API and runner logged their shutdowns, all paired process logs recorded cleanup and the instance ports had no listeners. A run-scoped process check found no remaining media or engine processes.

## Reproduction

Set `CLIPPINGS_CONFIG` to a dedicated Windows settings file with the profiles and thresholds above. From the app checkout, start the managed instance with `.venv\Scripts\python.exe -m app.operations start`. Use `POST /api/v1/sources/youtube` and poll `GET /api/v1/source-ingestions/{id}` until the source is ready. Submit one job per source through `POST /api/v1/jobs` with mode `compare` and engines `["clips_kitty","openshorts"]`. Capture `GET /api/v1/jobs/{id}` and `GET /api/v1/jobs/{id}/clips` at completion. The one recovery used mode `single` with `["openshorts"]` on the original G2 source. Stop the dedicated instance with `.venv\Scripts\python.exe -m app.operations stop`.

## Recommendation for independent review

Accept these runs as Windows reliability evidence. The next engineering priority should be one reproducible native-Windows baseline that exports playable clips from these same sources. Start by investigating why the bounded OpenShorts detail request repeats the same rejected source span and separately measure Clips Kitty's conversion, ASR, analysis and rendering against its deadline. Keep source-span checks in place and use the saved logs to target fixes. Re-run the same inputs after separate authorization. Defer editorial ranking and any engine expansion until at least three same-source runs produce playable clips from both engines.
