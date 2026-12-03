# Phase E comparison and human-review evidence

**Determination requested:** Independently review the implemented comparison and human-review scope. Phase E as a whole remains in progress. The written evaluator design was accepted at `e36ec045470f8f0940442706dfe17154772359c2`. Its separate Windows inference and calibration gates remain open.

## Revision and behavior

The application repository is `jaig10/clippings` on `main`. The accepted Phase D revision is `da6f279a73c66ee33fb7a947f5f974bd5140d75c`. The reviewer submission identifies the exact Phase E core commit and clean working-tree status.

- Single, Compare, Fallback and Shadow share the existing durable queue and fenced Runner. Each engine has its own ordered execution, immutable snapshot, raw workspace and output validation. Compare continues after a failed or unavailable attempt. Fallback uses technical outcomes and preserves valid output. Shadow records primary readiness before starting its alternatives.
- Jobs expose technical statuses, engine roles and provenance separately from manual editorial reviews. A retry creates a child job with new execution workspaces. Sources and jobs can filter the clip browser, which displays versioned exact-duplicate and source-overlap groups without removing clips.
- Normal and blind evaluations remain independent. The server computes the six-criterion weighted score only after all ratings are present. Blind review uses randomized opaque labels and a session-scoped byte-range media route. Engine names and registered clip identifiers are absent from the active blind response. Reveal is explicit.

| Area | Files |
| --- | --- |
| Execution ordering, API and Runner | `app/job_plan.py`, `app/jobs.py`, `app/job_api.py`, `app/queue.py`, `app/runner.py` |
| Playback, review and grouping | `app/main.py`, `app/reviews.py`, `app/grouping.py`, `app/migrations/005_review.sql` |
| Operator UI | `app/ui/index.html`, `app/ui/sources.js`, `app/ui/compare.js`, `app/ui/style.css` |
| Provenance compatibility and tests | `app/clips_kitty.py`, `tests/test_phase_a.py`, `tests/test_phase_b.py`, `tests/test_phase_b2.py`, `tests/test_phase_c.py`, `tests/test_phase_e.py` |
| Evaluator qualification only | `scripts/verify_evaluator_provider.py`, `evidence/phase-e-core-windows.json` |

## Verification on native Windows

```powershell
$env:CLIPPINGS_TEST_FFMPEG = 'D:/ai/phase1-clippings-20261201/ffmpeg-9.1-essentials_build/bin/ffmpeg.exe'
$env:CLIPPINGS_TEST_FFPROBE = 'D:/ai/phase1-clippings-20261201/ffmpeg-9.1-essentials_build/bin/ffprobe.exe'
& ./.venv/Scripts/python.exe -m pytest -q
& ./.venv/Scripts/python.exe -m compileall -q app tests
node --check app/ui/sources.js
node --check app/ui/compare.js
```

The complete suite passed 54 tests in 108.25 seconds, with one existing Starlette TestClient deprecation warning. The focused Phase B, C and E suite passed 28 tests. The fixture cases checked ordered execution, an unavailable Compare attempt, successful Fallback after unavailability, a skipped Fallback alternative after success, a new child job scoped to the failed Compare attempt, early Shadow playback, and retention of the primary after cancellation. A controller supplied the alternative adapter outcome in the Shadow tests. The tests exercised the real common clip pipeline with FFmpeg and FFprobe. A separate backed-up Phase D database upgraded from schema 4 to 5, retained its real clip row and passed SQLite integrity checks.

An isolated Windows API and Runner were exercised through the browser. A comparison queued from the Jobs form finished `PARTIAL_SUCCESS` with a validated fixture clip and an unavailable OpenShorts attempt. The ordinary results view showed the playable clip. During blind review the only video element used the opaque route. Playback reported ready state 4, duration 2 seconds and no media error. A partial rating of 8 was saved without a weighted score, then the engine appeared after explicit reveal. SQLite integrity was `ok`, the clip hash matched the stored file, and the temporary API and Runner shut down. [Sanitized browser and provider evidence](../evidence/phase-e-core-windows.json)

## Remaining evaluator qualification

The new qualification script is a standalone harness. It compares two controlled image requests, checks structured output, measures Windows process resources and checks cancellation when the candidate can start. It contains no production scoring or ranking. The invocation below creates a fresh local evidence directory.

```powershell
$assets = 'D:/ai/phase-e-evaluator-20261203'
& ./.venv/Scripts/python.exe -m scripts.verify_evaluator_provider `
  --server 'D:/ai/phase1-clippings-20261201/tools/llama/llama-server.exe' `
  --model (Join-Path $assets 'SmolVLM2-2.2B-Instruct-Q4_K_M.gguf') `
  --projector (Join-Path $assets 'mmproj-SmolVLM2-2.2B-Instruct-f16.gguf') `
  --output (Join-Path $assets ('preflight-' + [guid]::NewGuid().ToString('N')))
```

The latest run verified all three hashes and returned `RESOURCE_UNAVAILABLE` with exit 3. It measured 96 MiB available physical memory and 3,725 MiB commit headroom. The written qualification threshold is 2,816 MiB available physical memory and 3,584 MiB commit headroom. No provider was spawned, and the image-request, cancellation and calibration branches have no success evidence from this workstation yet. Automatic scoring remains outside this submission, along with SupoClip, publishing and analytics.
