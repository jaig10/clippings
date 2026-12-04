# Clips Kitty G2 production-path qualification

**Result** · Cancelled by the approved available-memory floor during source conversion. The actual structured selection path, ASR and export were not reached. No retry or configuration adjustment was made.

## Identity and setup

The single attempt ran on December 4, 2026 at 19:36:46 IST. The app was `1e99d587bf62e18f44859a3d4985914386c043d6`; the derived engine was `90de0b3bfa015c9009f6243595854e705b9316d9`, tree `cc4e060c958c0a90c5f9dc5f1d1090e9d20abc1b`. The engine used its tracked G2 settings, the managed local llama.cpp CPU provider and the existing Qwen 2.5 0.5B GGUF. Tiny Whisper on CPU was configured. The prior profile's automatic Intel QSV media conversion was preserved. [Implementation evidence](CLIPS_KITTY_CANDIDATE_ID_IMPLEMENTATION.md) · [Approval](https://chatgpt.com/g/g-p-6a297519a878819192612590b9dcd619-youtube/c/6b12b885-14a4-83ee-9739-55771f6c6338)

| Runtime input | SHA-256 |
| --- | --- |
| Registered G2 local MP4, 492.54 s, VP9/AAC | `bfa2346c484175d5d721129af1ff14e6df296b5c8c3eb9c612bc39b05c25ce17` |
| llama.cpp server | `feea01ec6157fd042eef899ff2ae789fb1a1a0f9dab225145cddabf1b2e7ebba` |
| Qwen GGUF | `74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db` |
| Local guarded launcher | `b38c8948be95085c8f3d42ac0e8da1b85c39f1c5de4879df1b75d1e782d3afde` |

The launcher ran from `D:/ai/ckg2` with D: Python runtimes, workspaces, temporary paths, logs and outputs. It started the actual HTTP API, registered the same source bytes, queued a single Clips Kitty job, then started the actual Runner. Windows and the existing page file remained on C:.

## Timing and resource observations

| Resource | Required floor | At preflight | Minimum of 29 run samples |
| --- | ---: | ---: | ---: |
| C: free | 1 GiB | 1.320 GiB | 1.320 GiB |
| D: free | 10 GiB | 193.570 GiB | 193.222 GiB |
| Available physical memory | 512 MiB | 946.38 MiB | **508.41 MiB** |
| Windows commit headroom | 2 GiB | 3.280 GiB | 2.090 GiB |

- The app launched the managed provider, bridge and Clips Kitty service. The engine accepted the local MP4 and began VP9-to-H.264 conversion.
- At 26.297 s from launcher start, about 20.1 s into the claimed execution, the monitor observed 508.41 MiB available memory and requested cancellation. The API persisted both job and execution as `CANCELLED`. The runner-owned process tree accumulated 15.92 CPU seconds and peaked at 982.00 MiB of job commit through the abort sample.
- There was no transcript, structured request, model completion or published clip. The bridge log contained model-list requests only. FFprobe and full decode for exports were inapplicable. Conversion output, if retained inside the raw job directory, is intermediate evidence.
- Within 29.484 s of launcher start, receipts showed zero active processes for Clips Kitty, the bridge, the model server, the Runner and the API. All four scoped loopback listeners were closed.

The attempt established that the real app can launch the reviewed profile and cancel it cleanly during source preparation. The structured path and end-to-end export remain unqualified on G2. The current run provides only an early memory observation. It does not establish how much memory a complete run needs. The existing OpenShorts G2 external-transcript result remains the only accepted output path for this source, so this run does not add a same-source comparison.

Local evidence under `D:/ai/ckg2` includes the launcher, preflight, source and job records, monitor samples, shutdown summary, runner/engine logs and process receipts.
