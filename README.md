# YouTube Shorts Clipping & Evaluation Platform

Local-first Python/FastAPI modular monolith for processing long-form videos across multiple replaceable AI clipping engines, normalizing and validating generated clips, and comparing outputs through human evaluation.

## Current Status

- **Phase 0 (Foundation):** `ACCEPTED` — [AGENTS.md](AGENTS.md) and [docs/HLD.md](docs/HLD.md) (v1.0.0)
- **Phase 1 (Engine Feasibility & Compatibility):** `ACCEPTED`
  - **Clips Kitty:** `FEASIBLE_WITH_LIMITATIONS` on native Windows (headless API + local model) — [Phase 1 report](docs/phase-1-engine-feasibility.md)
  - **OpenShorts:** `FEASIBLE_WITH_LIMITATIONS` on native Windows via bounded CPU CLI patch — [Windows investigation](docs/windows-compatibility-investigation.md), [Phase 1B report](docs/phase-1b-openshorts-windows-port.md), [patch](patches/openshorts-windows-cli.patch)
  - **SupoClip:** `FEASIBLE_WITH_LIMITATIONS` as an optional Linux-backed engine — [Phase 1C report](docs/phase-1c-supoclip-linux-feasibility.md)
- **Phase A:** Accepted at `45f42cb`. [Verification evidence](docs/PHASE_A_EVIDENCE.md)
- **Phase B:** Durable fixture jobs, Runner, and common clip validation ready for independent review. [Verification evidence](docs/PHASE_B_EVIDENCE.md)

## Native runtime portability

The shared runtime accepts native Python, FFmpeg and FFprobe on Windows, macOS and Linux. On macOS and Linux, install FFmpeg and FFprobe on PATH, then run `python -m pip install '.[test]'` and `python -m app` from an isolated Python environment. Use `python -m app.runner` in a second terminal for configured jobs. Explicit storage and executable paths can be set in the example configuration. Engine availability depends on the separately qualified host profile. See the [portability plan](docs/PORTABILITY_PLAN.md).

## Run Phase A on Windows

Use Python 3.11 or later and an installed FFprobe. In PowerShell from the checkout:

```powershell
python -m venv .venv
& ./.venv/Scripts/python.exe -m pip install -e '.[test]'
$env:CLIPPINGS_FFPROBE_PATH = 'D:/tools/ffmpeg/bin/ffprobe.exe'
& ./.venv/Scripts/python.exe -m app
```

Set `CLIPPINGS_FFPROBE_PATH` to the absolute path of the actual executable. Startup runs a bounded `ffprobe -version` check and fails if the configured tool is missing or unusable. Open `http://127.0.0.1:8080/`. The health endpoint is `/api/v1/health`. Press Ctrl+C in the launch terminal to shut down.

Application data defaults to `D:/youtube-clippings/data`. To configure local import, copy [the example YAML](config/settings.example.yaml) to `config/settings.local.yaml`, set `storage.allowed_import_roots` to existing local directories, and set `CLIPPINGS_CONFIG` to that YAML path before launching. With an empty allowlist, uploads work and local-path registration is closed. `CLIPPINGS_DATA_DIR` and `CLIPPINGS_PORT` allow an isolated test data root and port. The data root must be an absolute local path.

The source API accepts a raw video body at `POST /api/v1/sources/upload?filename=video.mp4` with content type `application/octet-stream`. Local registration accepts JSON `{"path":"D:/Videos/video.mp4"}` at `POST /api/v1/sources/register`. A new source returns HTTP 201. A byte-identical duplicate returns HTTP 200 with the original source record.

For the full test suite, set `CLIPPINGS_TEST_FFMPEG` and `CLIPPINGS_TEST_FFPROBE` to real executable paths and run `& ./.venv/Scripts/python.exe -m pytest -q`. Tests that require real media skip when the tools are unavailable.

## Run the Phase B fixture on Windows

Use the same Python environment, set both media tool paths, and opt in to the controlled fixture. Real engines remain unavailable in this phase.

```powershell
$env:CLIPPINGS_FFPROBE_PATH = 'D:/tools/ffmpeg/bin/ffprobe.exe'
$env:CLIPPINGS_FFMPEG_PATH = 'D:/tools/ffmpeg/bin/ffmpeg.exe'
$env:CLIPPINGS_FIXTURE_ENABLED = '1'
./scripts/start.ps1
```

Run `./scripts/stop.ps1` from another terminal with the same data configuration. The start script supervises separate API and Runner processes and shows the managed log folder. The stop script requests orderly shutdown and verifies that the launch marker is cleared. If a launcher was interrupted and shutdown remains unconfirmed, inspect `data/operations/` and confirm both of that launch's processes have exited before setting aside the stale `current` marker. Retain its logs and never stop an unrelated process.

Register a short local MP4 in the Sources UI, then submit a fixture job using its source ID:

```powershell
$request = @{ source_id = '<registered source ID>'; mode = 'single'; engines = @('fixture') } | ConvertTo-Json
$job = Invoke-RestMethod 'http://127.0.0.1:8080/api/v1/jobs' -Method Post -ContentType 'application/json' -Body $request
Invoke-RestMethod "http://127.0.0.1:8080/api/v1/jobs/$($job.id)"
Invoke-RestMethod "http://127.0.0.1:8080/api/v1/jobs/$($job.id)/clips"
```

The fixture copies at most 12 seconds of supported source streams using FFmpeg. The separate Runner validates and publishes the result under `data/clips/`, and preserves raw output, diagnostics and provenance under `data/jobs/`. Use `POST /api/v1/jobs/{id}/cancel` to request cancellation or `POST /api/v1/jobs/{id}/retry` to create a child job from a failed attempt. Pass `{"all":true}` on retry to rerun a completed attempt.

## Key Documents

| Document | Purpose |
| --- | --- |
| [AGENTS.md](AGENTS.md) | Development principles, invariants, and phase delivery protocol |
| [docs/HLD.md](docs/HLD.md) | Accepted High-Level Design (v1.0.0) and LLD scope |
| [docs/phase-1-engine-feasibility.md](docs/phase-1-engine-feasibility.md) | Initial audit and Clips Kitty baseline smoke test |
| [docs/windows-compatibility-investigation.md](docs/windows-compatibility-investigation.md) | Windows `fcntl`, lock, and lifecycle audit for OpenShorts and SupoClip |
| [docs/phase-1b-openshorts-windows-port.md](docs/phase-1b-openshorts-windows-port.md) | OpenShorts native Windows CPU CLI proof of concept |
| [docs/phase-1c-supoclip-linux-feasibility.md](docs/phase-1c-supoclip-linux-feasibility.md) | SupoClip Linux Docker Compose feasibility test |
| [docs/environment-inventory.md](docs/environment-inventory.md) | Read-only Windows workstation snapshot for LLD planning |

## Run OpenShorts on native Windows

Use a separate, clean OpenShorts checkout and a dedicated Python environment. The application verifies the exact port commit, its parent and tree, the patch bytes, and the qualified model weights before each run. Follow the reconstruction commands for the active Windows revision. [OpenShorts Windows provisioning](docs/OPENSHORTS_WINDOWS_DETAIL_SPANS.md)

In your local settings file, enable `engines.openshorts` and set the absolute local paths shown in the [example settings](config/settings.example.yaml). Use the qualified Qwen GGUF, YOLO weights and local llama.cpp server. Map a source's exact SHA-256 to an external transcript JSON in `external_transcripts`, or configure the qualified faster-whisper model directory for sources with no supplied transcript. A configured external transcript that fails validation causes the job to fail. The adapter passes a verified private FFmpeg and FFprobe search path to the pinned launcher.

Register or upload the local MP4, then use the existing job API with `{"source_id":"<id>","mode":"single","engines":["openshorts"]}`. Use the existing job status, cancel, retry and clips endpoints. The default CLI deadline is 420 seconds. Logs, original outputs, transcript provenance and sidecars remain in each execution workspace. Published clips pass the common FFprobe and full-decode checks.

## Compare and review clips

In **Jobs**, choose a source, mode and engines. Select Fallback engines in priority order, or choose a primary for Shadow. In **Clips**, select the source and optionally a job. Each readable result remains available independently, including results from a partially successful comparison.

Choose **Evaluate** to save normal editorial ratings. To run a blind review, select clips and choose **Blind review selected**. The review uses opaque playback links until you choose **Reveal engines**. Blind ratings are saved separately from normal ratings. [Phase E core evidence](docs/PHASE_E_CORE_EVIDENCE.md)
