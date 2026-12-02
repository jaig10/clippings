# Phase B implementation evidence

**Determination requested:** Independently validate Phase B and decide whether it meets the roadmap acceptance gate.

## Repository and revision

- Repository `jaig10/clippings`, branch `main`.
- Accepted Phase A ancestor `45f42cbefaa6a37b83251114690b0e0cafe920bb`.
- Clean Phase B base `ee63b5cf19e64457a467a80d6103e9ae1b45c688`.
- Queue implementation `3d61d25954a58027d363a442dafac52c534f7bdc`.
- Runtime implementation `eca81a186bd135ee305cb3fd90e91fe4636833b2` and Windows bootstrap hardening `a5b76300af5210a5e2e2eeeee4dc7505e6750d32`. The review handoff identifies the exact submission commit containing this report and the runtime evidence.
- The implementation checkout started clean and was checked for uncommitted changes at handoff.

## Implemented behavior

- The versioned API persists jobs and execution snapshots, exposes statuses and clip metadata, records cancellation intent, and creates a child job on retry. Creation enforces idempotent replay, rejection of mismatched idempotency keys, and the active duplicate rule.
- The standalone Runner takes one local ownership lock and a renewable SQLite lease. A monotonic lease epoch fences writes, including clip registration. Restart checks the previous process receipts and reconciles abandoned work into a terminal interruption state. Queued work remains eligible for execution.
- The opt-in fixture stream-copies up to 12 seconds from a registered source. The Runner checks source integrity, normalizes the candidate, confines paths to the execution workspace, checks media with FFprobe, and decodes the entire clip with FFmpeg. It retains raw output and validation evidence. It stages the clip on the destination volume, retries transient Windows replacement failures, publishes it atomically, and includes metadata in a fenced SQLite transaction.
- On Windows, the Runner assigns a gated process bootstrap to a kill-on-close Job Object before the bootstrap launches FFmpeg. The receipt records process identity and cleanup results. An unconfirmed process cleanup blocks automatic recovery while the prior owned process may still be alive.
- The PowerShell scripts supervise the API and Runner as separate processes and request graceful shutdown by marker. The local source UI shows job status. Clip metadata is available through the API.

## Changed files

| Files | Purpose |
| --- | --- |
| `app/migrations/002_processing.sql` | Add jobs, executions, clips, Runner lease and database constraints. |
| `app/jobs.py`, `app/queue.py` | Define state transitions and persist request, claim, lease and fenced result operations. |
| `app/job_api.py`, `app/main.py` | Mount versioned job and clip routes while keeping existing source routes. |
| `app/runner.py` | Run the fixture, monitor cancellation and lease, and reconcile work at startup. |
| `app/processes.py`, `app/process_child.py`, `app/windows_process.py` | Gate, supervise and account for owned subprocesses and descendants. |
| `app/clips.py`, `app/fixture.py`, `app/intake.py` | Produce the controlled candidate, share media probe parsing, validate and publish clips. |
| `app/settings.py`, `config/settings.example.yaml` | Configure tool paths and runtime limits, including explicit fixture opt-in. |
| `app/operations.py`, `app/__main__.py`, `scripts/start.ps1`, `scripts/stop.ps1` | Launch, stop and record the API and Runner processes. |
| `app/ui/index.html`, `app/ui/sources.js` | Display jobs for the selected source. |
| `tests/test_phase_a.py`, `tests/test_phase_b.py` | Assert migration compatibility and exercise transitions, media and failure paths. |
| `README.md`, `docs/PHASE_B_EVIDENCE.md`, `evidence/phase-b-windows-fixture.zip` | Document Windows operations and retain a synthetic fixture and runtime evidence. |

## Verification on native Windows

Windows reported build 26300. The checkout virtual environment ran Python 3.13.5 and SQLite 3.49.1. FFmpeg and FFprobe were from the installed Gyan 9.1 essentials build.

```powershell
$env:CLIPPINGS_TEST_FFMPEG = 'D:/ai/phase1-clippings-20261201/ffmpeg-9.1-essentials_build/bin/ffmpeg.exe'
$env:CLIPPINGS_TEST_FFPROBE = 'D:/ai/phase1-clippings-20261201/ffmpeg-9.1-essentials_build/bin/ffprobe.exe'
& ./.venv/Scripts/python.exe -m pytest -q tests/test_phase_a.py tests/test_phase_b.py
& ./.venv/Scripts/python.exe -m compileall -q app tests
node --check app/ui/sources.js
```

Pytest reported 20 passed, zero failures, and one Starlette TestClient deprecation warning about `httpx`. Python compilation and JavaScript syntax checks exited 0. The suite covers upgrading a database with an existing Phase A source, legal transitions, stale-lease write rejection, duplicate and replay behavior, child retry, fixture publication, active cancellation, timeout, corrupt media and retained raw output, and refusal to replace an unconfirmed launch marker.

Separate PowerShell operational checks ran `./scripts/start.ps1` and `./scripts/stop.ps1` on an isolated data directory and port. Both returned 0, the API returned health OK and schema 2, the listener closed, and the managed marker was cleared. The managed API and Runner logs contain startup and shutdown events.

An independent local runtime check used a separate API and Runner, actual FFmpeg child processes and a temporary data root. It verified a successful fixture, an HTTP 409 active duplicate, an idempotent replay, a second Runner rejected with exit 1, and a database integrity result of `ok`. The API stayed responsive during an owned process while its Runner lease heartbeat advanced by about 1.014 s in the archived run. The Runner exited 0 at graceful shutdown and the API listener closed. Sanitized media, probe and process evidence are packaged in the [Windows fixture evidence](../evidence/phase-b-windows-fixture.zip).

## Persistence and failure paths

| Check | Observed result |
| --- | --- |
| Published clip | Persisted clip row and file under `data/clips/<clip-id>.mp4`, 1,432 bytes, 1.2 s, MPEG-4, 64 × 96, 10 fps. |
| Content verification | SHA-256 `673bf40a113b6326cbc9f572fea29f23e78e4e59dbaebe4d3428ef303f1dc5b6`. Independent complete FFmpeg decode returned 0 using `ffmpeg -threads 2 -v error -xerror -i <clip> -f null -`. |
| Input and artifact provenance | Registered input retained under `data/sources/<source-id>/original.mp4`. Raw candidate, probe metadata, decode logs, process receipts and publish receipts retain execution provenance under `data/jobs/<job-id>/executions/<execution-id>/`. |
| Live cancellation | API cancellation produced terminal `CANCELLED`; the Windows process receipt recorded exit 130, three total Job Object members and zero active. A separate owned-tree check with a nested child reached zero active members out of four. |
| Simulated hard Runner interruption | An owned Runner was terminated while its FFmpeg bootstrap was active. Closing the Job Object eliminated the owned child. After lease expiry the replacement Runner acquired epoch 2, reconciled the abandoned job and execution as `INTERRUPTED`, and completed another queued fixture. |
| Timeout and invalid output | Focused tests exercised a real owned child timing out and termination being observed. A raw corrupt candidate remained in the execution directory while the pipeline rejected it without adding a published clip. |
| Stale write protection | Focused tests and independent SQLite checks rejected previous-epoch transitions and clip registration after ownership advanced. |

A pre-hardening run intermittently failed during the FFprobe bootstrap. The failed run contained its readiness file and a cleanup receipt, but lacked a start receipt and an operating-system error code. The revised supervisor waits a bounded time on transient Windows access or sharing errors when reading the readiness file or opening the receipt, and records the affected stage, action and error numbers if setup still fails. The regression test injected Windows sharing violations on both operations while running a real owned process and verified a successful exit with zero active Job Object members. Four subsequent integrated runs and one independent rerun completed fixture export, cancellation and restart recovery without reproducing the failure.

## Independent review corrections

The reviewer requested two changes to submission `8ac9f97be7c55f6c01b19b18ed89254d838b33d4`. This follow-up requests independent validation of both corrections. The review handoff identifies the exact follow-up commit.

- **Publication crash recovery.** `app/clips.py` validates the complete receipt schema and checks that its UUID, workspace and final path agree. `app/runner.py` checks the existing final file's confinement, size and SHA-256 before handing a missing clip to `app/queue.py`. The queue verifies the job, execution, source and engine relationship and checks ID/path collisions in the replacement Runner's fenced SQLite transaction. Startup retains and logs inconsistent evidence. Recovery leaves the job and execution `INTERRUPTED`.
- **SQLite contention.** `tests/test_phase_b.py` uses two production-configured SQLite writer connections and observes when the contender reaches `BEGIN IMMEDIATE`. Following a 250 ms hold, the successful write returned after 0.332 s. Under a maintained hold, the second attempt raised `SQLITE_BUSY` after 5.533 s with the configured 5,000 ms busy timeout. The test rolled back the held transaction, verified the expected rows, inserted a new row, and checked SQLite integrity.

The Windows crash test ran the real controlled fixture in a child Runner process and injected a hard exit code of 73 at clip registration, after atomic publication and before SQLite insertion. The replacement acquired epoch 2 and registered one 1,172-byte clip with SHA-256 `c4410d60a75c52d975c43da37ec3bf11e8fd5e787bdfa9294e5c63b71fa108c4`. Epoch 3 replay kept the same row and file. Regression cases retained malformed, misdirected, missing, hash-mismatched and misattributed publication evidence. A subsequent startup rejected conflicting metadata for an existing clip ID/path without replacing the row or file.

The independent Windows process run tested the same crash point against the original submission and observed zero clip rows after restart. On the correction, epochs 2 and 3 retained exactly one clip row and the same 1,431-byte file, SHA-256 `8a115cc06062090a1b91083631935c7bb1a9514f2542af2218b2bf741313429d`. Independent full decode exited 0, SQLite integrity was `ok`, and a later queued job succeeded. [Publication recovery evidence](../evidence/phase-b-publication-recovery.json)

The follow-up ran `& ./.venv/Scripts/python.exe -m pytest -q -s tests/test_phase_a.py tests/test_phase_b.py` with the same native media tool paths. Pytest reported 22 passed with the existing Starlette TestClient warning. The original synthetic fixture ZIP remains the evidence for the first submission.

## Limits and phase boundary

The current profile exercises single-mode local fixtures on native Windows. No real clipping adapter or engine session was exercised. Full workflows for compare, fallback, shadow and browser playback are scheduled for later phases. Optional loudness diagnostics were deferred. Recovery evidence uses process termination as a crash simulation. Physical power loss, host sleep and POSIX runtime behavior were not exercised. A direct API Ctrl+Break run produced orderly Uvicorn shutdown logs and Windows exit code 3. The supported managed scripts used the stop marker and exited 0.

Implementation stopped at the Phase B review gate. No subsequent phase was started. Phase B2 depends on independent acceptance.
