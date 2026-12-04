# Clips Kitty Windows stage-timing diagnosis

This diagnosis uses the four retained Phase G Compare executions. The app baseline for that pilot was `2a8f1ebc9e090d32b7279c7f3b3e9ec0456f9b62`. Clips Kitty ran at `8a2e6114c3fc1d0f8b7285596db1bba8c6d1a672` with the local Qwen 2.5 0.5B llama.cpp bridge, Whisper tiny on CPU, a three-clip maximum and a 600-second processing deadline. Source hashes and private filenames are in the local Phase G records. G2 was the same registered media with SHA-256 `bfa2346c484175d5d721129af1ff14e6df296b5c8c3eb9c612bc39b05c25ce17`.

## Timeline

Elapsed times below are approximate seconds from the internal Clips Kitty job start unless a column states otherwise. Conversion and ASR times are file-write offsets for the converted MP4 and persisted transcript. They bound when those outputs existed and include preceding work. The engine log establishes stage order and its last reported stage. The provider rows use timed slot start/release records for completed requests.

| Source | Conversion | Transcription and candidate analysis | Completed model requests | Last observed stage | App duration |
| --- | --- | --- | --- | --- | ---: |
| G1, 906 s AV1 50 fps | Intel QSV transcode active at deadline. Partial MP4 failed FFprobe with missing index. | No transcript or analysis recorded. | 0 | Source conversion | 629.92 s |
| G2, 493 s VP9 29.97 fps | H.264 output by ~112 s. | Transcript by ~192 s, 153 segments. Two chunks, one unparseable and one reporting a candidate. | 8 requests, 362.56 s of completed slot work. First launch ~192 s from engine start. | Reaction scoring reported for 23 candidates | 613.03 s |
| G3, 547 s VP9 25 fps | H.264 output by ~107 s. | Transcript by ~172 s, 167 segments. Three chunks, two reporting candidates and one unparseable. | 9 requests, 410.06 s of completed slot work. First launch ~173 s from engine start. Two provider tasks reported truncated context. | Reaction scoring reported for 27 candidates | 612.50 s |
| G4, 585 s AV1 50 fps | H.264 output by ~583 s. | ASR started. No completed transcript or analysis recorded. | 0 | Transcription after conversion | 613.59 s |

All four remained active in the engine at the app deadline and returned `ENGINE_TIMEOUT`. No run reached a logged render or export stage. The app elapsed duration includes adapter startup, request handling and the timeout/cleanup path. The retained files do not give separate wall times for every candidate analysis substep, per-candidate reaction progress, or actual export performance. The engine's interrupted status in the private SQLite snapshot can lag the app's final state.

All four executions passed their start preflight. The lowest sampled available physical memory during the respective running windows was approximately 381 MiB, 75 MiB, 63 MiB and 236 MiB for G1–G4. These samples are evidence of pressure. The observed exits were deadline errors. Each execution's process log records cleanup of the owned headless service, bridge and local provider with zero active processes. G1's interrupted FFmpeg child was also confirmed absent after cancellation. The managed app shut down at the end of the pilot.

## Finding and proposed scope

The two AV1 50 fps jobs expended almost the entire engine budget in source conversion. The two VP9 jobs completed conversion and ASR, then used roughly 60–68% of the overall engine budget in completed provider requests before reaching reaction scoring. The fusion code logs just before it begins per-candidate decode and detector work. The last progress line identifies this stage and gives no elapsed time for each candidate.

The qualified bridge launches llama.cpp at a 4,096-token context while the engine's local config advertises 8,192 and sets a 300-second transcript chunk size. The original run logs include skipped JSON chunks on G2 and G3 and two explicit provider truncations on G3. That mismatch merits a bounded G2 profile experiment that measures actual context and inference time, candidate processing and exported media under the existing deadline. Shorter chunks can increase the number of calls. The evidence supports measuring a total analysis budget and retaining validation before choosing a production change. Diagnose AV1 normalization separately because those runs used no model calls.

The retained stage and provider evidence is sufficient to isolate the major bottleneck groups on the four inputs. No additional identical run or runtime change was made. Phase G still requires successful same-source outputs from both engines and owner editorial review. [Phase G findings](PHASE_G_USAGE_VALIDATION_FINDINGS.md)
