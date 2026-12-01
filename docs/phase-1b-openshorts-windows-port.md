# Phase 1B — OpenShorts native Windows CLI port

**1 December 2026 · ACCEPTED**

**Verdict:** Passed the defined native Windows CPU local-MP4 smoke test. Both a supplied transcript and fresh local ASR produced a readable vertical clip. Cancellation during live model inference and during a live FFmpeg child returned exit code 130 and emptied the process tree. Recommend accepting this narrow profile for the initial comparison after independent review.

| Artifact | Revision or location |
| --- | --- |
| Upstream base | `28be61e92f478393bf387108ba88b9c491bb66f2` |
| Tested port commit | `3200a8690526e22640950bb9ad450ee8e1263762`, on a detached local checkout |
| Unified Git patch | [openshorts-windows-cli.patch](../patches/openshorts-windows-cli.patch) |
| Patch SHA-256 | `C2AD8BEA34AC2458BAF7B0C0BE94DE310D5CCD185E3FF549438F52C0E749EED6` |
| Review evidence | [Evidence ZIP](../evidence/phase-1b-review-evidence.zip) · [Local evidence directory](D:/ai/phase1b-openshorts-20261201) |

The isolated checkout is **D:/ai/phase1b-openshorts-20261201/openshorts**. Its port commit has the exact upstream revision as its parent. A read-only `git apply --check` passed against the original pinned checkout, whose tracked files remained unchanged.

## Port behavior

- **CLI scope.** `main.py` imports `yt_account` within its YouTube download function. The native `windows_cli.py` launcher accepts a local MP4, requires a fresh output directory, and forces the CPU profile. It uses x264, a single clip worker, the existing OpenShorts reframe and render pipeline, and either the provided transcript or a local faster-whisper model. A supplied transcript that cannot be read is a hard error in this profile. A run with no successfully rendered clip is also a hard error.
- **ASR lock.** `windows_asr_lock.py` uses the real Windows `LockFileEx` and `UnlockFileEx` APIs for a one-byte exclusive lock on each persistent ASR sidecar. A single native call tries acquisition without blocking. The slot manager retains its poll and timeout behavior for blocking callers. Only a lock violation is treated as contention. Filesystem and other locking errors surface. The handle is closed after unlock and the kernel releases it when a holder process dies. The exercised workflow has no shared lock. Three cross-process tests cover contention and forced-holder exit, a waiting process after explicit unlock, and an invalid lock directory. [Lock test output](D:/ai/phase1b-openshorts-20261201/asr-lock-test.log) · [Win32 locking API](https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-lockfileex)
- **Model budget.** The profile sends compact, schema-validated score and detail prompts to its private llama.cpp server and asks for one candidate per detail request. The detail model chooses the source window, start and end, score, title and hook. The profile leaves promotional descriptions empty. It rejects an invalid time span, missing score coverage, or a completion that reaches its token cap. Model readiness has a 35-second budget. The score call has a 192-token cap and a 75-second read timeout. The detail call has a 448-token cap and a 120-second read timeout. Both use a five-second connection timeout and no retries or format downgrades. The default overall wall deadline is 420 seconds and also bounds startup, ASR, rendering and cleanup initiation. [llama.cpp Windows build](https://github.com/ggml-org/llama.cpp/releases/tag/b12898)
- **Lifecycle.** The launcher owns the engine, the private loopback model server, and descendants in a Win32 Job Object using kill-on-close. It waits for the actual Python bootstrap to report its PID and be assigned before allowing any engine or model spawn. On a cancellation marker, Ctrl+C or Ctrl+Break, the parent stops the job and verifies zero active processes before returning. The automated interruption trials used the marker. Normal completion shuts down the provider and then checks the same accounting. The launcher records aggregate user/kernel CPU time and peak committed memory from Windows job accounting. [Win32 Job Objects](https://learn.microsoft.com/en-us/windows/win32/procthread/job-objects)

The prior timeout came from the unbounded long detail prompt, which was still generating at 300 seconds. With the compact prompt, the two successful detail requests returned 48 tokens each, both with `finish=stop`. The profile-based prompt change is confined to this Windows launcher path.

## Environment and reproduction

Windows 11 Home x64, Intel Core i5-10210U (4 cores, 8 logical processors), 7.76 GiB physical RAM. Existing Python 3.11.18 venv with Torch 2.11.0+cpu, Torchvision 0.26.0+cpu, faster-whisper 1.2.1, CTranslate2 4.9.1, PyAV 18.1.1, MediaPipe 0.10.14, TransNetV2 1.0.5, Ultralytics 8.4.46, httpx 0.28.1 and Pydantic 2.14.4. Used FFmpeg and FFprobe 9.1 Essentials, llama.cpp b12898 with Qwen2.5-0.5B-Instruct Q4_K_M, YOLOv8n weights, and the existing Systran faster-whisper-tiny snapshot. Model settings were 4,096 context, three CPU threads, one slot and zero GPU layers. No new package, service, Docker, WSL2, paid inference provider or private account was needed. [Runtime versions](D:/ai/phase1b-openshorts-20261201/python-environment.json) · [Input and model hashes](D:/ai/phase1b-openshorts-20261201/inputs-sha256.json)

The common sample is an 84.833-second H.264/AAC MP4 with generated narration and a test pattern. Its SHA-256 is `8C646876FA8660AB4E059BF49FCCF8980BEF9B99128ED3E7EBF785CC15ED6C0D`. The external transcript is the same 21-segment Clips Kitty JSON from Phase 1. Its SHA-256 is `E015EB02C1E8B78BFE93D8703F9BB5422476D72128E4B7F6690D21F9D8A7349A`. [Phase 1 media provenance](phase-1-engine-feasibility.md)

For a separate pinned checkout and repeat on this host, use the following PowerShell commands. Give each run an empty output path and use the same ASR lock directory across runs.

~~~powershell
$old = 'D:/ai/phase1-clippings-20261201'
$audit = 'D:/ai/phase1b-openshorts-20261201'
$patch = 'D:/ai/clippings/patches/openshorts-windows-cli.patch'
$base = '28be61e92f478393bf387108ba88b9c491bb66f2'

git clone --no-hardlinks --no-checkout "$old/openshorts" "$audit/openshorts-repro"
Set-Location "$audit/openshorts-repro"
git checkout --detach $base
git apply --check $patch
git apply $patch

$env:PATH = "$old/ffmpeg-9.1-essentials_build/bin;" + $env:PATH
$env:PYTHONUTF8 = '1'
$env:PYTHONDONTWRITEBYTECODE = '1'
$python = "$old/open-env/Scripts/python.exe"
$common = @(
    '-i', "$old/sample-bridge.mp4",
    '--llama-server', "$old/tools/llama/llama-server.exe",
    '--model', "$old/tools/qwen2.5-0.5b-instruct-q4_k_m.gguf",
    '--yolo-model', "$old/tools/yolov8n.pt",
    '--asr-lock-dir', "$audit/asr-slots"
)
$transcript = "$old/kitty-data/transcripts/local_a0c06868852d.json"
$whisper = "$old/hf-cache/hub/models--Systran--faster-whisper-tiny/snapshots/d90ca5fe260221311c53c58e660288d3deb8d356"
& $python tests/test_windows_asr_slot.py
& $python windows_cli.py @common -o "$audit/external-repro" --transcript $transcript
& $python windows_cli.py @common -o "$audit/local-asr-repro" --whisper-model $whisper

foreach ($run in 'external-repro','local-asr-repro') {
    $clip = "$audit/$run/sample-bridge_clip_1.mp4"
    & "$old/validate-clip.ps1" -Video $clip -Result "$audit/$run"
}
~~~

The validation script runs FFprobe, full FFmpeg video and audio decode with `-xerror`, and an audio-level check. The [cancellation verifier](D:/ai/phase1b-openshorts-20261201/verify-cancellation.ps1) was run from the scratch directory with `-Stage model` and then `-Stage render`. It waits for a live model task or an FFmpeg PID tied to its own output path, requests cancellation, and asserts exit 130, zero active job processes, removal of the captured PID, and closure of the provider listener. Its output directories and markers must be fresh for each repetition.

## Verified results

Model timings include the HTTP request. CPU seconds are aggregate user plus kernel time across the process tree. Peak memory is committed memory as measured by the Windows Job Object.

| Check | External transcript | Fresh local ASR |
| --- | ---: | ---: |
| Launcher exit / active job processes at exit | 0 / 0 | 0 / 0 |
| Model readiness | 1.17 s | 1.24 s |
| Transcription | 21 supplied segments, ASR skipped | 21 segments, 10.42 s |
| Score request (prompt/output tokens) | 4.47 s (376/37) | 5.34 s (376/37) |
| Detail request (prompt/output tokens) | 6.25 s (420/48) | 6.62 s (420/48) |
| Rendering | 24.95 s | 24.51 s |
| Launcher wall time | 50.12 s | 61.47 s |
| Aggregate CPU | 132.15 CPU-s | 149.85 CPU-s |
| Peak job commit | 1,752.4 MiB | 1,848.5 MiB |
| Peak individual process commit | 867.5 MiB | 1,342.6 MiB |
| Files produced and decoded | One 1080×1920 H.264/AAC MP4 | One 1080×1920 H.264/AAC MP4 |

Both output files were 25.100 seconds and 8,020,266 bytes. Both streams decoded fully with exit code 0. Mean audio level was −18.3 dB, peak −1.7 dB. The two outputs selected the same source window, 0.00–25.02 seconds, and were byte-identical with SHA-256 `88E9C5D7BD31C8C94952AC3AD4C83A314569863D5749719D916BD07D9D23F42C`. [External run](D:/ai/phase1b-openshorts-20261201/external-final.log) · [External clip](D:/ai/phase1b-openshorts-20261201/external-final/sample-bridge_clip_1.mp4) · [External FFprobe](D:/ai/phase1b-openshorts-20261201/external-final.ffprobe.json) · [Local-ASR run](D:/ai/phase1b-openshorts-20261201/local-asr-final.log) · [Local-ASR clip](D:/ai/phase1b-openshorts-20261201/local-asr-final/sample-bridge_clip_1.mp4) · [Local-ASR FFprobe](D:/ai/phase1b-openshorts-20261201/local-asr-final.ffprobe.json) · [External decode result](D:/ai/phase1b-openshorts-20261201/external-final.validation.json) · [Local-ASR decode result](D:/ai/phase1b-openshorts-20261201/local-asr-final.validation.json)

| Cancellation trial | Observed work at interrupt | Result |
| --- | --- | --- |
| Inference | The local model server had an active score task. | Exit 130 after 14.89 s of launcher time. Provider PID gone, zero active job processes, no listener. [Result](D:/ai/phase1b-openshorts-20261201/cancel-model.json) |
| Render | A live `ffmpeg.exe` command was writing under the cancelled run's output directory. | Exit 130 after 28.20 s of launcher time. FFmpeg and provider PIDs gone, zero active job processes, no listener. [Result](D:/ai/phase1b-openshorts-20261201/cancel-render.json) |

An early external-transcript run rendered successfully and exposed a Windows `resource` import error in the exit accounting callback. The tested port commit guards that import and obtains CPU and memory figures from the Windows Job Object. [Early prototype log](D:/ai/phase1b-openshorts-20261201/external-1.log)

## Limits and review gate

- Qualification covers this short narrated MP4 and this model/host combination. The synthetic picture gives little evidence about face tracking or editorial quality. Longer videos, other languages, additional models and sustained workload remain to be validated.
- The profile emits one vertical clip on the test input. It skips automatic layout, captions, promotional copy and the optional Pro/GPU render lanes. The tested model path needs usable speech. The full HTTP API, URL ingestion, remote worker and cloud deployment are outside this patch's qualification.
- Cancellation is process-tree cleanup. An interrupted run can retain partial media, temporary files and logs in its isolated output directory. Accept clips from a successful run after validation and retry into an empty output directory.
- The console handlers are wired for Ctrl+C and Ctrl+Break. The two recorded cancellation tests exercised the programmatic marker. Both normal runs and both interrupted runs had zero active job processes at exit.

**Independent review outcome: ACCEPTED** at exact commit `efef9bf7c08300c65957bada366b99cdd178a117` with the limitations documented above (real-video editorial quality, raw ZIP binary audit, keyboard Ctrl+C/Ctrl+Break signals, broader compatibility, and HTTP/remote/cloud integration remain outside this qualification). SupoClip was subsequently assessed in Phase 1C; main application and LLD work await explicit authorization.
