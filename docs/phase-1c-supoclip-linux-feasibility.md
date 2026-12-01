# Phase 1C — SupoClip Linux feasibility

SupoClip completed one CPU-only local-MP4 job on Linux. The API returned an 18.333-second vertical clip, and full video and audio decode succeeded both in CI and on the Windows workstation. This closes the technical smoke-test gap across the three candidates. **Independent review outcome: ACCEPTED** at exact commit `38ac26454ce691b365bd24eb84fa65b111dc4c35` with the limitations documented below. The LLD and application implementation remain on hold pending explicit authorization.

## Environment and reproduction

- Upstream SupoClip revision `0cdaab9ef5d8df87ee865685e20aa44fbf9fdf53`. The harness checked out and verified that exact revision. The engine source was unmodified. [Pinned upstream tree](https://github.com/FujiwaraChoki/supoclip/tree/0cdaab9ef5d8df87ee865685e20aa44fbf9fdf53)
- GitHub-hosted Ubuntu 24.04 x86-64, two logical CPUs reported by the runner, 15,982 MiB RAM reported by `free`, Docker Engine 28.0.4. The test used the upstream backend and ARQ worker with PostgreSQL 15, Redis 7, and local media storage. The harness accessed the API over loopback. Redis and the model provider were reached over the Compose network. The run required dependency and model downloads.
- Local Whisper `tiny` performed transcription. Ollama served `qwen2.5:3b` with a 4,096-token context and one parallel slot. The Ollama image digest and model ID are in the evidence. Application limits were one concurrent video job, one render, one clip, and two FFmpeg encode threads. The CPU-only flag was enabled. Speaker framing, FX, and edge listening were disabled.
- The input was the 84.833-second shared MP4 at `inputs/sample-bridge.mp4` in the Phase 1B archive. The harness checked SHA-256 `8c646876fa8660ab4e059bf49fccf8980bef9b99128ed3e7ebf785cc15ed6c0d` before upload. It seeded a synthetic user, used the backend's signed local route with a per-run key, and submitted one task with the uploaded media. [Common input archive](../evidence/phase-1b-review-evidence.zip)

Run the following on a disposable Linux runner with Docker Compose, Bash, Python 3, Git, curl, unzip, and network access. `RUNNER_TEMP` is set by GitHub Actions. The pinned workflow supplies a 28-minute job budget and archives evidence even on failure. The SupoClip source, Ollama image and model are identified in the evidence. The workflow resolves images and model downloads by tag, so it does not guarantee byte-identical output on replay.

```bash
git clone https://github.com/jaig10/clippings.git
cd clippings
git checkout --detach 7dc2baa65ce41d41b7b8558672def41e647036a4
export RUNNER_TEMP="$(mktemp -d)"
bash tools/phase1c/run.sh
```

[Workflow and settings](https://github.com/jaig10/clippings/blob/7dc2baa65ce41d41b7b8558672def41e647036a4/.github/workflows/phase1c-supoclip.yml) · [Harness and Compose override](https://github.com/jaig10/clippings/tree/7dc2baa65ce41d41b7b8558672def41e647036a4/tools/phase1c) · [Successful Actions run](https://github.com/jaig10/clippings/actions/runs/46713059274)

## Results and evidence

| Check | Observed |
| --- | --- |
| Dependency build and startup | 141 s |
| Backend start to task submission | 15.1 s, measured separately from job processing |
| Processing | 295.9 s from submission through retrieval of the clip, using the harness timer |
| PostgreSQL, Redis, ARQ worker | All three backend health endpoints reported connected |
| FFprobe 7.1.5 | 18.333333 s, 2,945,696 bytes, H.264 1080 × 1920 at 9:16, AAC audio |
| Full FFmpeg decode | Exit 0 on Linux. A separate Windows rerun also exited 0 and matched the clip hash |
| Normal cleanup | `docker compose down -v --remove-orphans` exited 0 after 4 s. No containers with the Compose project label remained |

Export SHA-256 `60a7257c33a9f6bfa940353ff2da0361f785b176d3ae02b58de706494ae4f119`. The archive contains the clip, the probe and decode results, the task poll timeline, health responses, the measured durations, resource snapshots, and cleanup evidence. [Review evidence](../evidence/phase-1c-review-evidence.zip)

| Service | Peak observed CPU | Peak observed memory (MiB) |
| --- | ---: | ---: |
| SupoClip worker | 346.03% | 1,142.78 |
| SupoClip backend | 5.96% | 416.70 |
| PostgreSQL | 0.68% | 49.73 |
| Redis | 3.91% | 4.81 |
| Ollama | 201.86% | 2,416.64 |

The resource values are independent maxima reported by Docker across idle, processing, and final snapshots. Docker CPU percentages can exceed 100%. These are sampled observations and do not establish required resources or continuous peaks. LLM token counts and per-stage ASR, scoring, and rendering timings were not measured by this harness.

In the archived worker `compose.log` (`trace_id` `task-4e2214fe-115f-4235-9425-d5f775253e44`), initial transcript analysis completed with `qwen2.5:3b` (`AI analysis found 4 segments`, `AI analysis complete: 2 segments found`), whereas the subsequent clip edge-review refinement hit its 60-second time budget twice (`AI analysis exceeded the 60s time budget`; `Clip edge review failed (RuntimeError); keeping the resolved edges`; `Edge review: 0 of 2 clips moved`). The job continued and produced the exported clip via its fallback behavior; preserve this AI edge-review timeout as a documented limitation.

The first CI attempt stopped at media validation because host `ffprobe` was missing. The next attempt moved validation toward a host package install and was superseded by the final run. The passing harness uses the FFmpeg and FFprobe binaries already installed in the backend image. [First run](https://github.com/jaig10/clippings/actions/runs/46712110984) · [Superseded run](https://github.com/jaig10/clippings/actions/runs/46712340840)

## Recommendation and limits

Keep SupoClip as an optional Linux-backed candidate. For a Windows-native baseline, use the Clips Kitty and OpenShorts configurations that produced valid clips on the workstation. SupoClip can run off-machine on Linux, so WSL2 is unnecessary on the Windows host for that arrangement. SupoClip native Windows execution, cancellation, multi-job operation, cold-start variance, and repeat performance remain untested. This single local-ASR sample validates media processing and export. It provides no controlled editorial-quality ranking or matched-transcript performance comparison.

The pinned source declares a Noncommercial Source License v1.1. It permits qualifying personal creator use with conditions around channels or campaigns and self-hosted instances. Confirm the applicable terms for company, team, or client use before selection or deployment. [Pinned license](https://github.com/FujiwaraChoki/supoclip/blob/0cdaab9ef5d8df87ee865685e20aa44fbf9fdf53/LICENSE)
