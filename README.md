# YouTube Shorts Clipping & Evaluation Platform

Local-first Python/FastAPI modular monolith for processing long-form videos across multiple replaceable AI clipping engines, normalizing and validating generated clips, and comparing outputs through human evaluation.

## Current Status

- **Phase 0 (Foundation):** `ACCEPTED` — [AGENTS.md](AGENTS.md) and [docs/HLD.md](docs/HLD.md) (v1.0.0)
- **Phase 1 (Engine Feasibility & Compatibility):** `ACCEPTED`
  - **Clips Kitty:** `FEASIBLE_WITH_LIMITATIONS` on native Windows (headless API + local model) — [Phase 1 report](docs/phase-1-engine-feasibility.md)
  - **OpenShorts:** `FEASIBLE_WITH_LIMITATIONS` on native Windows via bounded CPU CLI patch — [Windows investigation](docs/windows-compatibility-investigation.md), [Phase 1B report](docs/phase-1b-openshorts-windows-port.md), [patch](patches/openshorts-windows-cli.patch)
  - **SupoClip:** `FEASIBLE_WITH_LIMITATIONS` as an optional Linux-backed engine — [Phase 1C report](docs/phase-1c-supoclip-linux-feasibility.md)
- **Phase A:** Local application foundation is ready for independent review. The implementation is based on [LLD v0.2.1](docs/LLD.md). [Verification evidence](docs/PHASE_A_EVIDENCE.md)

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
