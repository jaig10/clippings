# Phase 1 engine feasibility

**1 December 2026**  
Repository and environment audit, independent engine startup and real-video smoke tests

## Decision for review

**Shortlist Clips Kitty as the single initial engine.** It accepted the common MP4, completed asynchronous CPU processing, and exported one independently readable 9:16 clip. Its workable configuration includes explicit dependency pins and reduced tracking load. Keep OpenShorts as a candidate for a supported-runtime retest. Defer SupoClip.

| Engine | Real-video result | Recommendation | Lifecycle | Default host port |
| --- | --- | --- | --- | --- |
| Clips Kitty | Pass. One 26.667 s 1080×1920 clip with AAC audio exported and fully decoded. | FEASIBLE_WITH_LIMITATIONS | Adapter-managed headless API and controlled local model | 8765, configurable |
| OpenShorts | Stock startup blocked. Direct CLI fallback accepted video and transcript, then timed out during model inference with no clip. | BLOCKED | Adapter-managed on-demand CLI if revalidated | CLI requires no port. HTTP defaults to 8000. |
| SupoClip | Compose and native launch blocked. Local upload connection refused. | DEFER | Externally managed stack if reconsidered | API 8000 |

## Host and test input

The project directory contained **AGENTS.md.txt** and **docs/HLD.md.txt**. These were read as the supplied foundation documents. The directory and its parents did not contain Git metadata, so there is no project branch, status, or milestone commit to report. Each upstream engine was shallow-cloned under [the isolated audit directory](D:/ai/phase1-clippings-20261201). The application concurrency limits remain the accepted HLD values: one active job and one active engine execution.

| Host item | Observed |
| --- | --- |
| OS and CPU | Windows 11 Home Single Language, Intel Core i5-10210U, 4 cores / 8 logical processors |
| Memory | 7.76 GiB usable physical RAM. About 0.47–0.73 GiB was free at early snapshots, with about 1.9–2.2 GiB free virtual memory at two later snapshots. Those figures describe the host at the time of the audit. |
| GPU | Intel UHD Graphics and NVIDIA GeForce MX250, 2,048 MiB VRAM, driver 532.09. The baseline NVIDIA query reported 0 MiB in use. |
| Disk | About 4.77 GiB free on C: and 209.1 GiB on D: before setup. Portable tools, environments, logs and media were directed to D:. SupoClip's uv invocation used uv's existing default interpreter store on C:. |
| Runtimes | System Python 3.13.5 and Node.js 24.19.0. FFmpeg and FFprobe were absent from PATH. Portable FFmpeg/FFprobe 9.1 Essentials were installed in scratch. Ollama and common local model caches were absent at the paths checked. |
| Docker and Linux | Docker CLI 28.1.1 was installed. The Docker Desktop Linux named pipe was absent and the Docker Desktop service was stopped. WSL reported that it was unavailable. Both Compose attempts failed at the daemon connection. |

The same authorized [sample MP4](D:/ai/phase1-clippings-20261201/sample-bridge.mp4) was used wherever a native engine accepted input. It is an original story synthesized with Windows SAPI over an FFmpeg test pattern. It contains real decodable video and spoken audio, with no third-party video or account. Its synthetic picture is sufficient to test ingestion and file output and gives little evidence about face tracking or editorial quality. [Source generator](D:/ai/phase1-clippings-20261201/make-sample.ps1) · [FFprobe JSON](D:/ai/phase1-clippings-20261201/sample-probe.json)

- SHA-256: **8C646876FA8660AB4E059BF49FCCF8980BEF9B99128ED3E7EBF785CC15ED6C0D**
- 84.833 seconds, H.264 640×360 (16:9), AAC audio, 10,160,080 bytes.
- The local-model setup used a CPU build of llama.cpp b12898 and Qwen2.5-0.5B-Instruct Q4_K_M. Model weights and dependencies were downloaded from public endpoints. The inference target was loopback. No private credentials or paid providers were used. The small model choice was based on available host memory and was for technical verification only. [llama.cpp release](https://github.com/ggml-org/llama.cpp/releases/tag/b12898) · [Model repository](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF)

## OpenShorts

**Revision:** 28be61e92f478393bf387108ba88b9c491bb66f2. The root licence grants MIT terms for the core, with a separate commercial licence under **cloud/**. The cloud terms permit personal or internal self-hosting and separately restrict other uses. Imports from that directory exist in the API even with billing disabled, so keeping billing off alone is insufficient to assess redistribution of the full tree. [README](https://github.com/mutonby/openshorts/blob/28be61e92f478393bf387108ba88b9c491bb66f2/README.md) · [Core licence](https://github.com/mutonby/openshorts/blob/28be61e92f478393bf387108ba88b9c491bb66f2/LICENSE) · [Cloud licence](https://github.com/mutonby/openshorts/blob/28be61e92f478393bf387108ba88b9c491bb66f2/cloud/LICENSE)

**Installation and model path.** The documented entry point is Docker Compose with a Python 3.11 FastAPI backend, dashboard and optional rendering integrations. The Dockerfile includes FFmpeg, fontconfig and subtitle fonts, Node/Deno and yt-dlp helpers, a preloaded YOLOv8n model, and separate CPU/GPU dependency locks. CPU is supported. Source installs require equivalent media binaries and model access. For normal speech-driven selection, an OpenAI-compatible model endpoint can replace Gemini. The silent-video vision path still needs Gemini, and automatic vision-based layout selection can degrade or be disabled for local operation. Voiceover, generative video and posting have separate external integrations. [Dockerfile](https://github.com/mutonby/openshorts/blob/28be61e92f478393bf387108ba88b9c491bb66f2/Dockerfile) · [LLM backend](https://github.com/mutonby/openshorts/blob/28be61e92f478393bf387108ba88b9c491bb66f2/llm_backend.py)

**Invocation and retrieval.** The API reserves an upload with **POST /api/uploads**, accepts raw bytes with **PUT /api/uploads/{upload_id}**, and queues **POST /api/process** using that ID. Multipart file and supported source URLs are also handled. Poll **GET /api/status/{job_id}** or use terminal webhooks. **GET /api/jobs/{job_id}/download-all**, clip media URLs and local job directories are retrieval options. Dashboard and API are unnecessary for the direct CLI, which accepts a local file through **main.py -i**, writes files and metadata under **-o**, and exits. The separate **openshorts** client CLI wraps the HTTP API. A background runner can wait on the direct subprocess without tying up an application HTTP request. [API implementation](https://github.com/mutonby/openshorts/blob/28be61e92f478393bf387108ba88b9c491bb66f2/app.py) · [Direct pipeline](https://github.com/mutonby/openshorts/blob/28be61e92f478393bf387108ba88b9c491bb66f2/main.py)

**Transcript.** Selection uses engine-generated faster-whisper by default and has a Parakeet backend option. The inspected clipping path uses ASR of the source audio, internal resume checkpoints and optional URL-keyed transcript caching. The separate YouTube transcript tool does not establish caption use by clipping jobs. Direct CLI **--transcript** reads the engine's JSON shape and skips transcription when valid, falling back to ASR if invalid. The processing API exposes no equivalent external-transcript parameter. Caption burning is separate from ASR. **--skip-analysis** converts the entire video and bypasses clip selection. Generated metadata can contain full transcript segments and word timings. The API can return a clip transcript through **GET /api/clip/{job_id}/{clip_index}/transcript**. [Transcription code](https://github.com/mutonby/openshorts/blob/28be61e92f478393bf387108ba88b9c491bb66f2/transcribe_backends.py)

**Lifecycle.** Prefer an adapter-managed subprocess on demand if the direct CLI validates. It needs no port or resident engine process, although a local LLM process still needs ownership. If the API is needed, run a loopback Uvicorn instance on demand and probe **/health/ready**, plus process exit and a job-status deadline. Compose publishes backend 8000, frontend 5175 and renderer 3100 without loopback in its defaults. An additive ports override retained the wildcard publication in the resolved config. Replace the port list explicitly if using Compose, or start the native API with **--host 127.0.0.1**. The service launcher exposes **PORT** and binds wildcard inside its container. The POSIX API implements SIGTERM readiness/drain, with Uvicorn lifespan cleanup. Use **docker compose stop** or **down** for a dedicated Compose deployment, or a console interrupt for native Uvicorn. [Compose](https://github.com/mutonby/openshorts/blob/28be61e92f478393bf387108ba88b9c491bb66f2/docker-compose.yml) · [Launcher](https://github.com/mutonby/openshorts/blob/28be61e92f478393bf387108ba88b9c491bb66f2/serve.py)

**Stock runtime.** Compose failed before launch. Native Python 3.11.18, CPU Torch and the published requirements installed after removing an experimental NumPy cap that conflicted with py3langid. The CLI import failed on Windows at **yt_account.py**, and Uvicorn failed at **remote_worker.py**, both on **fcntl**. The stock API exited with code 1 after about 21 seconds without binding. A multipart sample submission after the failed start was refused. The fallback used a scratch compatibility module that maps the exclusive advisory locks tested here to Windows file locking. It rejected a second lock holder and granted the lock after release. [CLI import](D:/ai/phase1-clippings-20261201/open-native-import.log) · [API traceback](D:/ai/phase1-clippings-20261201/open-startup.log) · [API readiness](D:/ai/phase1-clippings-20261201/open-smoke.log) · [Upload attempt](D:/ai/phase1-clippings-20261201/open-upload-attempt.log) · [Lock probe](D:/ai/phase1-clippings-20261201/open-lock-check.log)

**Runtime result and recommendation — BLOCKED on this host.** With the scratch lock shim, the direct CLI opened the common MP4, accepted the Clips Kitty transcript and shortlisted a scoring window using the local model. At 300 seconds it was still in detailed model inference. The process terminated after console break and the inspected output directory contained no files. There was no engine listener in CLI mode. The helper model's working set was 455 MiB during inference in one snapshot. No usable idle API, render peak, processing completion time or clip was available to measure. Keep OpenShorts as a contingent second option, with adapter-managed direct CLI execution if a Linux/Compose or otherwise supported runtime yields a readable selected clip using a practical local model. [CLI log](D:/ai/phase1-clippings-20261201/open-cli-startup.log) · [Timeout and output enumeration](D:/ai/phase1-clippings-20261201/open-cli-smoke.log) · [Local inference log](D:/ai/phase1-clippings-20261201/llama-open-cli-startup.log) · [Working set](D:/ai/phase1-clippings-20261201/open-working-set.json)

## Clips Kitty

**Revision:** 8a2e6114c3fc1d0f8b7285596db1bba8c6d1a672. The engine/app uses AGPL-3.0-or-later. The separately licensed MIT Python SDK is for building plugins and related integrations. The SDK licence does not cover the runtime engine. [README and licensing](https://github.com/ColinGPT9/clips-studio/blob/8a2e6114c3fc1d0f8b7285596db1bba8c6d1a672/README.md) · [Engine licence](https://github.com/ColinGPT9/clips-studio/blob/8a2e6114c3fc1d0f8b7285596db1bba8c6d1a672/LICENSE) · [SDK licence](https://github.com/ColinGPT9/clips-studio/blob/8a2e6114c3fc1d0f8b7285596db1bba8c6d1a672/sdk/python/LICENSE)

**Installation and model path.** Upstream supplies a Windows desktop distribution and Docker workflow. Source documentation names Python 3.10+, Node.js 18+ for desktop, FFmpeg and Ollama with an installed model. Headless **python main.py serve** needs no desktop UI. The default local pipeline uses faster-whisper, an Ollama model and local vision/media tooling, with CPU fallback. The documented default Gemma 7B is a poor fit for the memory observed on this host. The source install on Python 3.13.5 failed resolving **rapidocr-onnxruntime>=1.4.4,<1.5**. A scratch CPU requirements copy omitted this gaming OCR package and the explicit CUDA cuBLAS wheel. CPU Torch/Torchvision were preinstalled. That headless installation succeeded. Its coverage excludes gaming OCR and CUDA. The external **ollama-bridge.py** test helper translated the limited Ollama requests from the unmodified engine to real local llama.cpp inference. Native Ollama and the packaged desktop route were assessed from upstream documentation. [API docs](https://github.com/ColinGPT9/clips-studio/blob/8a2e6114c3fc1d0f8b7285596db1bba8c6d1a672/docs/API.md)

**Invocation and retrieval.** Prefer **POST /videos/local** with an absolute readable path and **POST /jobs** for a supported URL. The API returns job IDs before processing. **POST /queue/resume** resumes the worker if paused. Poll **GET /jobs/{id}**, use **GET /jobs/{id}/log**, and list **GET /videos/{video_id}/clips**. Read returned paths or request **POST /clips/{clip_id}/export** into a project-controlled directory. A duplicate may return a null job ID. The local file is registered in the engine's own library and the queue and outputs persist in its data directory. [API source](https://github.com/ColinGPT9/clips-studio/blob/8a2e6114c3fc1d0f8b7285596db1bba8c6d1a672/server/api.py)

**Transcript.** The normal pipeline takes audio through Whisper, or an explicitly configured cloud STT, and does not use YouTube captions in the inspected path. Caption burning can be disabled independently. There is no public ingestion parameter for an external transcript or ASR bypass. The transcriber reuses **data/transcripts/{video_id}.json** if present, an internal and potentially version-sensitive cache. A plugin can consume transcript data as input but does not turn its own transcript into a supported import for the built-in pipeline. Clip-relative caption and word timing endpoints can expose stored words. [Transcriber](https://github.com/ColinGPT9/clips-studio/blob/8a2e6114c3fc1d0f8b7285596db1bba8c6d1a672/transcription/transcriber.py) · [Pipeline](https://github.com/ColinGPT9/clips-studio/blob/8a2e6114c3fc1d0f8b7285596db1bba8c6d1a672/core/pipeline.py)

**Lifecycle.** Prefer adapter-managed headless execution on demand if integrated. Configure one isolated data directory and one owner of its queue, with queue state reconciled at startup. The HTTP server defaults to unauthenticated **127.0.0.1:8765** and supports **--host** and **--port**. Monitor **/health**, **/health/preflight**, child exit and the job's progress rather than relying on a socket alone. Uvicorn startup starts the queue and publication workers, and shutdown invokes their stop methods. Use console Ctrl+C in foreground and wait for the workers. Cancellation is cooperative within parts of the pipeline and can wait for a transcription step to finish. Desktop mode would make lifecycle external. [Headless launcher](https://github.com/ColinGPT9/clips-studio/blob/8a2e6114c3fc1d0f8b7285596db1bba8c6d1a672/main.py) · [Queue worker](https://github.com/ColinGPT9/clips-studio/blob/8a2e6114c3fc1d0f8b7285596db1bba8c6d1a672/server/jobs.py)

**Initial runtime attempts.** The server returned health 200 on loopback after approximately 12–19 seconds and accepted an absolute file path in both attempts. Job 1 failed after approximately 17 seconds when the resolved PyAV 19.0.2 rejected faster-whisper's **metadata_errors** argument. The clip list was empty. PyAV 16.1.0 successfully opened the common file and exposed its AAC stream, and Job 2 generated a 21-segment transcript and reached CPU pose tracking after local candidate selection. At the 260-second polling deadline the job was still running and clip retrieval returned an empty list. Its queue and ASR cache were carried into the final retry. The listener's idle working set on Job 2's launch was 94.7 MiB. The separate CPU model process reported roughly 390–530 MiB at readiness across runs, and NVIDIA VRAM reported 0 MiB at the Kitty readiness check. On console break, Uvicorn logged complete application shutdown and port 8765 closed. [First job status](D:/ai/phase1-clippings-20261201/first-kitty-status.json) · [PyAV pin verification](D:/ai/phase1-clippings-20261201/kitty-av-retry.log) · [Initial runtime evidence](D:/ai/phase1-clippings-20261201/second-kitty-smoke.log)

**Final runtime result and recommendation — FEASIBLE_WITH_LIMITATIONS.** With one render worker and 1 fps pose sampling, the API reported ready in 4.1 seconds at **127.0.0.1:8765**, with a 117.5 MiB idle listener. It automatically requeued the interrupted Job 2, reused its cached transcript, and recovered from an unparseable text-model response by considering signal-peak candidates. The resumed run made one clip in about 3.8 minutes. The queued duplicate, Job 3, then recognized the processed video and returned without rendering it again. Clip ID 1 was listed, exported outside the engine data directory with HTTP 200, and returned timestamped words even though captions were not burned in. Retain terminal reconciliation for interrupted jobs, pin the tested dependencies for a source install, and validate model/track quality and longer sources separately. The test covered an unmodified headless engine with a temporary provider bridge. The desktop installer and stock Ollama route remain untested. [Recovered processing log](D:/ai/phase1-clippings-20261201/kitty-data/logs/job_2.log) · [HTTP and lifecycle log](D:/ai/phase1-clippings-20261201/kitty-smoke.log) · [Raw clip inventory](D:/ai/phase1-clippings-20261201/kitty-clips.json) · [Export response](D:/ai/phase1-clippings-20261201/kitty-export.json) · [Timed words](D:/ai/phase1-clippings-20261201/kitty-words.json)

The [exported MP4](D:/ai/phase1-clippings-20261201/kitty-export/high-energy-moment.mp4) covers the engine's selected source window of 57.34–83.60 seconds. FFprobe measured 26.667 seconds, H.264 video at 1080×1920 (9:16), AAC audio and 2,708,591 bytes. FFmpeg decoded both streams end to end with exit code 0 and measured a mean audio level of −17.9 dB. The clip words API returned 77 words with clip-relative timings. The file's SHA-256 is **7FC7EE9A469590F858D50419B50DC60CA8C45461DDCC40A26ED35F441B9D8815**. [FFprobe JSON](D:/ai/phase1-clippings-20261201/kitty-output.ffprobe.json) · [Decode result and digest](D:/ai/phase1-clippings-20261201/kitty-output.validation.json) · [Audio check](D:/ai/phase1-clippings-20261201/kitty-output.audio.log) · [Read-only job state](D:/ai/phase1-clippings-20261201/kitty-job-state-readonly.json)

## SupoClip

**Revision:** 0cdaab9ef5d8df87ee865685e20aa44fbf9fdf53. SupoClip Noncommercial Source License 1.1 permits noncommercial self-hosting and specific monetized uses by individual creators running their own instance. Broader commercial, internal business, client, agency, shared commercial team and commercial redistribution uses require permission under the audited licence. Earlier releases can carry earlier grants. [Licence](https://github.com/FujiwaraChoki/supoclip/blob/0cdaab9ef5d8df87ee865685e20aa44fbf9fdf53/LICENSE)

**Installation and model path.** The supported Compose stack includes a Next.js/Better Auth frontend, FastAPI API, ARQ workers, PostgreSQL and Redis. Standalone backend development uses uv, Python 3.11+, FFmpeg and Tesseract with English data. It still requires the database, schema and queue. The CPU Docker build and local Whisper/Ollama provider paths are explicit in code. Default AssemblyAI and cloud LLMs require external service access and credentials. Local Whisper and Ollama avoid those providers. Cloud storage and other cloud integrations are optional for this case. [Setup](https://github.com/FujiwaraChoki/supoclip/blob/0cdaab9ef5d8df87ee865685e20aa44fbf9fdf53/docs/setup.md) · [Configuration](https://github.com/FujiwaraChoki/supoclip/blob/0cdaab9ef5d8df87ee865685e20aa44fbf9fdf53/docs/configuration.md)

**Invocation and retrieval.** The same-host path is upload through **POST /upload** at the backend or **/api/upload** at the web frontend, then **POST /tasks/** with the returned upload source or supported remote URL. Ownership and authentication are enforced by user/API key or signed frontend headers. The API enqueues work for ARQ. Poll **GET /tasks/{task_id}** or optionally subscribe to SSE **/progress**. The submission HTTP request can finish before the render. List clips via **GET /tasks/{task_id}/clips** and retrieve local file responses or ZIPs from their task endpoints. Object-storage mode can return signed redirects. [API reference](https://github.com/FujiwaraChoki/supoclip/blob/0cdaab9ef5d8df87ee865685e20aa44fbf9fdf53/docs/api-reference.md) · [Task routes](https://github.com/FujiwaraChoki/supoclip/blob/0cdaab9ef5d8df87ee865685e20aa44fbf9fdf53/backend/src/api/routes/tasks.py)

**Transcript.** Selectable providers are AssemblyAI, Soniox, local OpenAI Whisper and YouTube captions. The YouTube captions provider needs a YouTube URL and returns plain text without normal word timings. It cannot service the common local upload in that mode. The worker retains word timings in a local or storage-backed **.transcript_cache.json** sidecar for speech providers. The editor and rerender paths can use that internal cache, and unlock explicitly reuses prior analysis. Word timestamps can change during edge correction. No supported task creation field accepts an external transcript or disables ASR while retaining the normal selection workflow. [Transcription code](https://github.com/FujiwaraChoki/supoclip/blob/0cdaab9ef5d8df87ee865685e20aa44fbf9fdf53/backend/src/media/transcription.py)

**Lifecycle.** Externally managed dedicated stack if reconsidered. Compose binds the backend to **127.0.0.1:8000**, frontend to **127.0.0.1:3107** with the environment template or **3001** without it, and Redis to **127.0.0.1:6379**. PostgreSQL is internal in the Compose definition. Native Uvicorn supports **--host 127.0.0.1 --port 18000**. To reassign the Compose backend, replace its published port, and point frontend construction and runtime API URLs at the appropriate host or service address. Start via **docker compose up -d --build**, stop/remove the dedicated project with **docker compose down**, or run API and worker separately for development. The API lifespan closes DB and Redis pools. Check **/health**, **/health/db**, **/health/redis**, **/health/worker**, and ARQ progress. The API can be started on demand only with viable backing services, and the rest of the externally managed stack can remain resident. [Compose](https://github.com/FujiwaraChoki/supoclip/blob/0cdaab9ef5d8df87ee865685e20aa44fbf9fdf53/docker-compose.yml) · [API lifespan and health](https://github.com/FujiwaraChoki/supoclip/blob/0cdaab9ef5d8df87ee865685e20aa44fbf9fdf53/backend/src/main.py)

**Runtime result and recommendation — DEFER.** Compose stopped at the unavailable Docker Linux named pipe. Frozen native dependency installation succeeded. Running Uvicorn on loopback failed importing POSIX-only **fcntl** from **media_storage.py** on Windows. Health checks refused the connection through the 75-second readiness window and the process had exit code 1. A subsequent multipart upload of the common file also received connection refused. No task ID, output or idle service measurement was available. The process exited and no SupoClip listener or container was started by the test. Even on a supported Linux/Docker host, its independently managed PostgreSQL, Redis and ARQ worker make it a less practical first integration here. Reconsider only with a working Linux stack and a successful no-key upload-to-file run. [Native traceback](D:/ai/phase1-clippings-20261201/supo-startup.log) · [Readiness log](D:/ai/phase1-clippings-20261201/supo-smoke.log) · [Upload failure](D:/ai/phase1-clippings-20261201/supo-upload-attempt.log)

## Port isolation and concurrency

OpenShorts and SupoClip resolve to host TCP 8000 in their respective Compose defaults. The OpenShorts loopback replacement was checked using Compose 2.35.1 and **ports: !override**. The resolved backend, frontend and renderer publications each had exactly one host address, **127.0.0.1**. An additive override had previously left two publications for backend 8000. The Windows socket test held **127.0.0.1:8000**, rejected an independent second exclusive bind with error 10048, and accepted **127.0.0.1:18000**. The host behavior and the composed settings establish the collision risk. Simultaneous execution of the two full stacks was unavailable on this host. [Resolved OpenShorts loopback config](D:/ai/phase1-clippings-20261201/open-compose-loopback.json) · [Resolved SupoClip config](D:/ai/phase1-clippings-20261201/supo-compose-default.json) · [Socket evidence](D:/ai/phase1-clippings-20261201/port-collision.log)

An on-demand OpenShorts CLI and headless Clips Kitty have no engine port collision. If both port-8000 APIs ever need to coexist, assign one a distinct loopback port. Sequential job dispatch does not release ports or resident memory. Complete and reconcile one engine execution before the next starts, then stop the adapter-owned engine and its private model process when they are no longer needed. SupoClip's dedicated stack would retain its service footprint while idle.

The final host check found zero matching test processes and zero listeners on the checked engine and supporting ports. The Docker daemon was still unreachable. Both Compose starts had failed before creating containers. [Final process and port check](D:/ai/phase1-clippings-20261201/final-cleanup.json) · [Docker status](D:/ai/phase1-clippings-20261201/final-docker-status.log)

## Resource budget

The measured idle footprints cover the API process and small local model, not active transcription, tracking and encoding peaks. The Qwen weight file is about 469 MiB, and the native environments and model/media caches occupy additional disk space. On this four-core host, an initial budget of roughly 2–3 GiB of available RAM for a small CPU engine run is a planning estimate. A 16 GiB host provides more headroom when Windows and other apps are active. The measurements do not establish a minimum or a requirement for a discrete GPU. SupoClip's PostgreSQL, Redis, API, worker and optional frontend add a resident footprint that could not be measured here.

## Shared transcript experiment

- **OpenShorts — VERIFIED through the direct CLI.** The process took the exact Clips Kitty Whisper JSON as **--transcript**, logged reuse of its 21 segments and skipped its own ASR before building the scoring window. This applies to the direct CLI. [OpenShorts runtime log](D:/ai/phase1-clippings-20261201/open-cli-startup.log) · [Input transcript](D:/ai/phase1-clippings-20261201/kitty-data/transcripts/local_a0c06868852d.json)
- **Clips Kitty — NOT SUPPORTED as a public external-transcript input.** The live run generated the timed transcript that was passed to OpenShorts. Its own stored file can serve as the canonical transcript. Job submission has no transcript input.
- **SupoClip — NOT SUPPORTED by the inspected task interfaces.** Its internal timed sidecar and provider settings do not provide a normal external-transcript field. There was no live SupoClip process to test an internal sidecar.

For the OpenShorts and Clips Kitty pair, reuse is **PARTIAL**. The one-way handoff and use of the same transcript were exercised, but OpenShorts produced no clip. A completed transcript-controlled output comparison across the pair remains unverified. Clips Kitty also adds audio and visual signals. The inspected supported interfaces do not offer a shared external input across all three.

## Commands and evidence

Commands run from the indicated engine or scratch directory. Paths abbreviated through **$audit = 'D:/ai/phase1-clippings-20261201'**.

~~~powershell
git status --short --branch
git -c credential.helper= clone --depth 1 https://github.com/mutonby/openshorts.git "$audit/openshorts"
git -c credential.helper= clone --depth 1 https://github.com/ColinGPT9/clips-studio.git "$audit/clips-studio"
git -c credential.helper= clone --depth 1 https://github.com/FujiwaraChoki/supoclip.git "$audit/supoclip"
docker version
docker desktop status
wsl --list --verbose
nvidia-smi --query-gpu=name,memory.total,memory.used,driver_version --format=csv
python -m pip install --target tools/uv uv
curl.exe -fL --max-time 150 -o ffmpeg.zip https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip
tar -xf ffmpeg.zip
& ./make-sample.ps1 -Ffmpeg "$audit/ffmpeg-9.1-essentials_build/bin/ffmpeg.exe"
& "$audit/ffmpeg-9.1-essentials_build/bin/ffprobe.exe" -v error -show_entries 'format=duration,size:stream=codec_type,codec_name,width,height,display_aspect_ratio' -of json sample-bridge.mp4
Get-FileHash sample-bridge.mp4
~~~

~~~powershell
# OpenShorts checkout
docker compose -p phase1-open config --format json
docker compose -p phase1-open up --build --no-start backend
docker compose -p phase1-open -f docker-compose.yml -f "$audit/open-loopback-override.yaml" up -d --build backend
$uv = "$audit/tools/uv/bin/uv.exe"
$env:UV_CACHE_DIR = "$audit/tools/uv-cache"
$env:UV_PYTHON_INSTALL_DIR = "$audit/tools/python"
& $uv python install 3.11
& $uv venv --python 3.11 "$audit/open-env"
& $uv pip install --python "$audit/open-env/Scripts/python.exe" --index-url https://download.pytorch.org/whl/cpu torch==2.11.0 torchvision==0.26.0
& $uv pip install --python "$audit/open-env/Scripts/python.exe" -r requirements.txt 'numpy<2'
& $uv pip install --python "$audit/open-env/Scripts/python.exe" -r requirements.txt

# Clips Kitty checkout
python -m venv "$audit/kitty-env"
& "$audit/kitty-env/Scripts/python.exe" -m pip --disable-pip-version-check install --retries 1 --timeout 20 -r requirements.txt
Get-Content requirements.txt | Where-Object { $_ -notmatch '^(rapidocr-onnxruntime|nvidia-cublas-cu12)' } | Set-Content "$audit/kitty-cpu-requirements.txt"
& $uv pip install --python "$audit/kitty-env/Scripts/python.exe" --index-url https://download.pytorch.org/whl/cpu torch==2.11.0 torchvision==0.26.0
& $uv pip install --python "$audit/kitty-env/Scripts/python.exe" -r "$audit/kitty-cpu-requirements.txt"

# SupoClip checkout, then its backend directory for uv
docker compose -p phase1-supo up -d --build
$env:UV_PROJECT_ENVIRONMENT = "$audit/supo-env"
& $uv sync --frozen --no-dev --extra cpu

# Scratch, after native setup and before OpenShorts took port 8000
python smoke.py supo
curl.exe --noproxy '*' -sS --max-time 5 -F 'video=@sample-bridge.mp4;type=video/mp4' http://127.0.0.1:8000/upload
& $uv pip install --python ./kitty-env/Scripts/python.exe av==16.1.0
python smoke.py kitty --local-model --seconds 260
python smoke.py open --local-model --seconds 260
curl.exe --noproxy '*' -sS --max-time 5 -F 'file=@sample-bridge.mp4;type=video/mp4' http://127.0.0.1:8000/api/process
python smoke.py open-cli --open-windows-lock --local-model --seconds 300 --transcript ./kitty-data/transcripts/local_a0c06868852d.json
python smoke.py kitty --local-model --seconds 480
& ./validate-clip.ps1 -Video ./kitty-export/high-energy-moment.mp4 -Result kitty-output
~~~

The scratch [smoke driver](D:/ai/phase1-clippings-20261201/smoke.py) starts native APIs on loopback, time-bounds readiness and polling, preserves relevant response bodies and retrieves available outputs. Separate [model bridge](D:/ai/phase1-clippings-20261201/ollama-bridge.py) and [Kitty settings](D:/ai/phase1-clippings-20261201/kitty-config.yaml) are for the CPU test only.

An early Ultralytics import generated user-profile settings at **%APPDATA%\Ultralytics\settings.json**. OpenShorts also generated an untracked **Ultralytics/** settings directory inside its scratch checkout. No tracked upstream engine source was edited.

The transcript and model digests and the native dependency resolution are preserved for reproduction. [Input digests](D:/ai/phase1-clippings-20261201/audit-input-hashes.json) · [OpenShorts environment](D:/ai/phase1-clippings-20261201/open-frozen.txt) · [Clips Kitty environment](D:/ai/phase1-clippings-20261201/kitty-frozen.txt) · [SupoClip environment](D:/ai/phase1-clippings-20261201/supo-frozen.txt)

| Engine | Dependency and Compose logs |
| --- | --- |
| OpenShorts | [Compose](D:/ai/phase1-clippings-20261201/open-compose.log) · [Loopback Compose start](D:/ai/phase1-clippings-20261201/open-loopback-compose-start.log) · [First native install](D:/ai/phase1-clippings-20261201/open-install.log) · [Native retry](D:/ai/phase1-clippings-20261201/open-native-retry.log) |
| Clips Kitty | [Original setup](D:/ai/phase1-clippings-20261201/kitty-install.log) · [CPU attempt](D:/ai/phase1-clippings-20261201/kitty-cpu-install.log) |
| SupoClip | [Compose](D:/ai/phase1-clippings-20261201/supo-compose.log) · [Frozen native install](D:/ai/phase1-clippings-20261201/supo-native-install.log) |

