# Host Environment Inventory (Pre-LLD Snapshot)

**2 December 2026 · Read-only snapshot**

Captured without installing packages, modifying services, or enabling Docker/WSL2 features, as input to `docs/LLD.md` decisions on process lifecycle, memory limits, storage paths, and engine runtime placement.

## Hardware & Operating System

| Item | Observed |
| --- | --- |
| OS | Microsoft Windows 11 Home Single Language (Build `26300`, `Windows-11-10.0.26300-SP0`, `AMD64`) |
| CPU | `Intel(R) Core(TM) i5-10210U CPU @ 1.60GHz` (4 cores, 8 logical processors) |
| Physical RAM | `8,132,704 KiB` (~7.76 GiB) total visible; `1,305,568 KiB` (~1.25 GiB) free at snapshot |
| Discrete GPU | `NVIDIA GeForce MX250`, `2,048 MiB` VRAM (`0 MiB` in use via `nvidia-smi`), driver `532.09` (`31.0.15.3209`) |
| Integrated GPU | `Intel(R) UHD Graphics`, `1,024 MiB` `AdapterRAM`, driver `27.20.100.9664` |
| Disk (`C:`) | `8.79 GiB` free (`156.31 GiB` used) |
| Disk (`D:`) | `202.73 GiB` free (`90.23 GiB` used) |

## Python, Media, and Model Tooling

| Tool / Environment | Location / Version | Notes |
| --- | --- | --- |
| System Python | `3.13.5` at `C:\Users\Jai Gaur\AppData\Local\Programs\Python\Python313\python.EXE` | On `PATH` |
| `git` | `2.33.0.windows.1` | On `PATH` |
| `uv` | `0.13.10` at `D:\ai\phase1-clippings-20261201\tools\uv\bin\uv.exe` | Portable from Phase 1 |
| `kitty-env` | `Python 3.13.5` at `D:\ai\phase1-clippings-20261201\kitty-env\Scripts\python.exe` | Includes `yt-dlp 2026.11.23` |
| `open-env` | `Python 3.11.18` at `D:\ai\phase1-clippings-20261201\open-env\Scripts\python.exe` | Includes `yt-dlp 2026.11.23` |
| `supo-env` | `Python 3.11.18` at `D:\ai\phase1-clippings-20261201\supo-env\Scripts\python.exe` | Dependency-only Phase 1 probe |
| `ffmpeg` / `ffprobe` | Absent from `PATH`; `9.1-essentials_build` under `D:\ai\phase1-clippings-20261201\ffmpeg-9.1-essentials_build\bin` | Must be configurable by explicit path |
| `yt-dlp` | Absent from system `PATH`; `2026.11.23` inside `open-env` and `kitty-env` | Must be configurable or installed in app venv |
| `llama-server.exe` | `1.1.0-dev` (build `12898`) at `D:\ai\phase1-clippings-20261201\tools\llama\llama-server.exe` | Local CPU GGUF inference server |
| Local model weights | `qwen2.5-0.5b-instruct-q4_k_m.gguf` (`491,400,032` bytes), `yolov8n.pt` (`6,549,796` bytes) | Under `D:\ai\phase1-clippings-20261201\tools` |

## Container & Linux Subsystem Status

| Check | Result | Meaning |
| --- | --- | --- |
| `docker version` | CLI `28.1.1` present; exits `1` (daemon unreachable) | No local Docker engine running |
| `wsl --status` / `wsl --list --verbose` | Exits `50` / `1` (`Windows Subsystem for Linux is not installed`) | No local WSL2 Linux environment |

## LLD Planning Implications

1. **Storage placement:** Keep source videos, engine data/cache directories, model weights, scratch workspaces, and exported clips on `D:` (`202.73 GiB` free), avoiding `C:` (`8.79 GiB` free).
2. **Explicit binary & venv configuration:** Do not assume `ffmpeg`, `ffprobe`, `yt-dlp`, or engine Python packages live on system `PATH`; configure explicit executable/interpreter paths per app and engine adapter.
3. **Memory & concurrency:** With `7.76 GiB` physical RAM (~`1.25 GiB` free idle at snapshot), keep `max_concurrent_engines: 1`, sequential job execution, CPU-first defaults, and strict child-process cleanup (e.g., Win32 Job Objects / explicit server shutdown) so idle engines and `llama-server` do not stay resident.
4. **SupoClip placement:** Because neither Docker daemon nor WSL2 is installed locally, treat SupoClip in the LLD as an optional remote/separate Linux-backed adapter that fails cleanly (`UNAVAILABLE`) when no Linux endpoint is configured, without blocking Windows-native Clips Kitty and OpenShorts operation.
