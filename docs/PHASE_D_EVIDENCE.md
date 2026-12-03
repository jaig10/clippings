# Phase D OpenShorts adapter evidence

**Determination requested:** Independently validate Phase D and decide whether it meets the roadmap gate and authorizes Phase E.

## Revision and scope

- Repository `jaig10/clippings`, branch `main`.
- Phase C accepted implementation `26183b9461cef06ed7090d3249e19531d9831e99`.
- Phase D documentation-only provenance gate accepted at `68b849467e093485d293cdbe86683aec53aa8be3`. This is the adapter implementation base.
- Tested implementation commit `b78a534e9751d9b58067522cc27e99da55df2953`. The evidence commit carries the same production code.
- The submission message gives the exact resulting commit and verifies a clean working tree. The independent gate approved the private media-tool lookup documented in the [OpenShorts provenance memo](PHASE_D_PROVENANCE.md).

## Implementation

- Opt in to the native Windows CLI in the existing application configuration. The job API accepts the existing `single` request with engine key `openshorts`. The same Runner owns execution and the same common pipeline checks, decodes and publishes candidates.
- Before launch, the Runner checks the exact engine commit, patched tree and sole upstream parent, reviewed patch bytes, tracked checkout cleanliness, qualified model weights and actual local executable paths. The media lookup test runs in the configured engine Python with the private environment and the engine working directory. A failed check completes the execution as `UNAVAILABLE` without spawning the launcher.
- An operator-supplied source SHA-256 mapping selects an external transcript. The adapter retains the exact transcript bytes used and records their digest. Other sources use the qualified local-ASR model, and the adapter retains and hashes the emitted transcript. Invalid mapped transcripts fail without fallback. Each execution has its own fresh raw output and log directory.
- The Runner verifies nested Windows process containment, gives the launcher a brief opportunity to honor its cancellation marker, and forces bounded tree cleanup if still needed. It checks the private provider listener after process cleanup. Exit 124 with no usable clip produces a typed timeout. Raw output and sidecars remain available when media validation or execution fails.

| Changed files | Purpose |
| --- | --- |
| `app/openshorts.py` | Pin and verify the reviewed runtime, prepare inputs and environment, supervise execution and collect candidates and provenance. |
| `app/settings.py`, `config/settings.example.yaml` | Configure the optional local profile and exact-source transcript mapping. |
| `app/jobs.py`, `app/queue.py`, `app/runner.py` | Route existing jobs to the adapter and persist execution transcript evidence through fenced writes. |
| `.gitattributes` | Preserve the verified patch bytes across Windows checkout newline settings. |
| `tests/test_phase_d.py` | Exercise exact-source transcript selection, pinning, strict external input and safe optional metadata handling. |
| `evidence/phase-d-windows.json` | Retain sanitized native process receipts, FFprobe results, decode status, transcript hashes and timing evidence. |
| `README.md`, `docs/IMPLEMENTATION_ROADMAP.md`, this report | Record how to configure the profile, the accepted provenance gate and the runtime evidence. |

## Reproduction

Use the managed engine checkout and models described in the [Phase 1B report](phase-1b-openshorts-windows-port.md). Copy the example configuration, fill in the OpenShorts and media paths and set `CLIPPINGS_CONFIG`. Start the real API and Runner in separate processes using `python -m app` and `python -m app.runner`. Register or upload the 84.833-second narrated test MP4, then submit `{"source_id":"<id>","mode":"single","engines":["openshorts"]}` to `POST /api/v1/jobs`. Poll `GET /api/v1/jobs/<id>` and retrieve `GET /api/v1/jobs/<id>/clips`.

Map the sample SHA-256 to its reviewed external transcript for the external case and omit that mapping for the local-ASR case. Use an isolated data directory per case. The live cancellation case posts to `/api/v1/jobs/<id>/cancel` once the launcher logs that scoring is active. Set an intentionally short wall deadline for the timeout case, and point `patch_path` at a different file for the fail-closed case.

The full decode check used the configured FFmpeg binary with these arguments.

```powershell
& $ffmpeg -nostdin -v error -xerror -i $publishedClip -f null -
```

## Automated checks

The Windows suite uses the existing Python 3.11.18 application environment and FFmpeg/FFprobe 9.1. Run from the application checkout.

```powershell
$env:CLIPPINGS_TEST_FFMPEG = 'D:/ai/phase1-clippings-20261201/ffmpeg-9.1-essentials_build/bin/ffmpeg.exe'
$env:CLIPPINGS_TEST_FFPROBE = 'D:/ai/phase1-clippings-20261201/ffmpeg-9.1-essentials_build/bin/ffprobe.exe'
& ./.venv/Scripts/python.exe -m pytest -q tests/test_phase_d.py
& ./.venv/Scripts/python.exe -m pytest -q
& ./.venv/Scripts/python.exe -m compileall -q app tests
node --check app/ui/sources.js
```

The three focused tests passed. The final full suite passed all 40 tests in 89.38 seconds, with one existing Starlette `TestClient` deprecation warning. Python compilation and JavaScript syntax validation exited 0. Direct preflight checks also rejected the unpatched engine checkout and a configuration that pointed FFmpeg to the FFprobe executable. Neither check invoked the OpenShorts launcher.

Earlier full-suite attempts each reported 39 passes and one failure in a different accepted phase. Under concurrent CPU inference, the Phase B2 synthetic download error exceeded that test's two-second limit. A standalone run observed the Phase C test reading an empty provenance JSON file during a write. These files were outside the Phase D change.

## Native Windows live results

The real local Runner processed the reviewed narrated MP4 twice through OpenShorts, once with the external transcript and once with fresh local ASR. Both jobs were `SUCCEEDED`. Each exported a persisted 25.100-second, 1,080 × 1,920 H.264/AAC MP4 of 8,020,266 bytes. FFprobe inspection and a full FFmpeg decode succeeded. Each file's SHA-256 matched its SQLite row and the historical Phase 1B clip bytes (`88e9c5d7bd31c8c94952ac3ad4c83a314569863d5749719d916bd07d9d23f42c`); SQLite integrity was `ok` for both databases.

Both model runs returned 37 output tokens for scoring and 48 for detail generation, with `finish=stop`. Launcher elapsed time was 71.84 seconds with the supplied transcript and 89.67 seconds with local ASR. Peak aggregate committed memory was 1,735.8 and 1,834.0 MiB, respectively. Both retained layout and metadata sidecars. The rendered candidate kept its 0.00–25.02-second source offsets in the clip record. The transcript digests and per-stage receipts are recorded with the [Windows results](../evidence/phase-d-windows.json).

| Case | Observed result |
| --- | --- |
| External transcript normal shutdown | Launcher exit 0; outer Job Object counted 22 total and zero active members. Provider listener closed. |
| Local-ASR normal shutdown | Launcher exit 0; outer Job Object counted 24 total and zero active members. Provider listener closed. |
| API cancellation during live model scoring | Job and execution `CANCELLED`; process receipt exit 130. Outer Job Object counted 14 total and zero active members. Provider listener closed. |
| Six-second launcher deadline | Job `FAILED`, execution `TIMED_OUT`, error `ENGINE_TIMEOUT`, exit 124. Outer Job Object counted 12 total and zero active members. Provider listener closed. |
| Patch path points to different bytes | Execution `UNAVAILABLE`; no launcher process or launcher log created. |

## Limits

The qualified profile covers a local MP4, one CPU clip worker and the reviewed local models. The tested synthetic narration and picture establish technical feasibility. They offer little evidence about editorial quality, face tracking on camera footage, long inputs or other languages. Provision the checked engine outside normal job execution. The Phase D submission contains no comparison, automatic evaluation, SupoClip, publishing or analytics implementation.
