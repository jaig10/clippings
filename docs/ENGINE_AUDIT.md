# Engine repository audit

The audit covers three pinned source checkouts. Live Git remote discovery on 2 December 2026 returned `main` for all three. Newer OpenShorts and SupoClip heads were observed and are outside the qualification.

| Engine | Upstream | Audited SHA | Observed default-branch head |
| --- | --- | --- | --- |
| Clips Kitty | [ColinGPT9/clips-studio](https://github.com/ColinGPT9/clips-studio) | `8a2e6114c3fc1d0f8b7285596db1bba8c6d1a672` | same |
| OpenShorts | [mutonby/openshorts](https://github.com/mutonby/openshorts) | `28be61e92f478393bf387108ba88b9c491bb66f2` | `670216fd206225a2e1c2acc7d4d93d09cfabfdac` |
| SupoClip | [FujiwaraChoki/supoclip](https://github.com/FujiwaraChoki/supoclip) | `0cdaab9ef5d8df87ee865685e20aa44fbf9fdf53` | `dd223a781aae1cc1970ec12ea0a2c9012c2dd1ef` |

## License and cost

| Engine | License at the audited revision | Practical constraint for this project |
| --- | --- | --- |
| Clips Kitty | Engine AGPL-3.0-or-later. Separately licensed MIT Python SDK. [Engine](https://github.com/ColinGPT9/clips-studio/blob/8a2e6114c3fc1d0f8b7285596db1bba8c6d1a672/LICENSE) · [SDK](https://github.com/ColinGPT9/clips-studio/blob/8a2e6114c3fc1d0f8b7285596db1bba8c6d1a672/sdk/python/LICENSE) | No fee for personal self-hosting. Review AGPL source obligations before distributing a derivative or offering a modified service over a network. |
| OpenShorts | MIT core and separate commercial license for `cloud/`. [Core](https://github.com/mutonby/openshorts/blob/28be61e92f478393bf387108ba88b9c491bb66f2/LICENSE) · [Cloud](https://github.com/mutonby/openshorts/blob/28be61e92f478393bf387108ba88b9c491bb66f2/cloud/LICENSE) | The qualified CLI uses the core. Keep cloud and remote-worker packages outside the qualification and check the separate terms before shipping them. |
| SupoClip | Noncommercial Source License 1.1. [License](https://github.com/FujiwaraChoki/supoclip/blob/0cdaab9ef5d8df87ee865685e20aa44fbf9fdf53/LICENSE) | Self-hosted noncommercial use and qualifying individual-creator monetization are permitted under the stated conditions. Broader business, agency, team, client or commercial redistribution uses require separate permission under the audited terms. |

The tested profiles did not need a paid account or mandatory subscription. Linux host capacity, downloads, and electricity are operational costs. Optional hosted model, transcription, cloud storage and publishing paths carry separate requirements.

## Runtime and installation

| Engine | Language and entry points | Qualified or documented requirements |
| --- | --- | --- |
| Clips Kitty | Python pipeline and FastAPI/Uvicorn headless HTTP. Desktop distribution is separate. The SDK is not a drop-in Python clipping API. | Upstream Python 3.10+ and FFmpeg. Tested Windows Python 3.13.5, PyAV 16.1.0, CPU Torch/Torchvision, faster-whisper tiny, YOLO pose weights and a loopback Ollama protocol bridge to llama.cpp Qwen2.5 0.5B. The CPU dependency setup omitted gaming OCR and CUDA cuBLAS. The winning render selected Intel Quick Sync Video hardware encoding automatically. A software-only render, desktop install and stock Ollama were untested. [Launcher](https://github.com/ColinGPT9/clips-studio/blob/8a2e6114c3fc1d0f8b7285596db1bba8c6d1a672/main.py#L170-L192) · [Setup](https://github.com/ColinGPT9/clips-studio/blob/8a2e6114c3fc1d0f8b7285596db1bba8c6d1a672/README.md) |
| OpenShorts | Python pipeline, direct CLI, FastAPI HTTP, and a dashboard. The upstream client CLI also wraps HTTP. | Upstream uses Python 3.11 and CPU/GPU dependency variants. Windows success used Python 3.11.18, FFmpeg/FFprobe 9.1, CPU Torch, YOLOv8n, faster-whisper tiny when needed, and private llama.cpp Qwen2.5 0.5B behind the reviewed Windows CLI patch. Gemini-dependent vision/silent and optional cloud generation/publishing were outside scope. [Upstream Dockerfile](https://github.com/mutonby/openshorts/blob/28be61e92f478393bf387108ba88b9c491bb66f2/Dockerfile) · [Port and commands](phase-1b-openshorts-windows-port.md) |
| SupoClip | Python FastAPI backend and ARQ worker, plus a separately deployed Next.js frontend. | Backend setup documents Python 3.11+, FFmpeg and English Tesseract support. Linux run used PostgreSQL 15, Redis 7, ARQ, local Whisper tiny, local media storage and Ollama Qwen2.5 3B. Optional providers include AssemblyAI, Soniox and hosted LLMs. No native Windows job passed. [Setup](https://github.com/FujiwaraChoki/supoclip/blob/0cdaab9ef5d8df87ee865685e20aa44fbf9fdf53/docs/setup.md) · [Provider configuration](https://github.com/FujiwaraChoki/supoclip/blob/0cdaab9ef5d8df87ee865685e20aa44fbf9fdf53/docs/configuration.md) · [Linux run](phase-1c-supoclip-linux-feasibility.md) |

Recent activity was evidenced by the inspected commit dates of 30 November for Clips Kitty and 1 December for the other two, and by newer observed heads for the latter. All three are suitable as pinned feasibility candidates. Their fast-moving internals, the Windows patch and the differing Linux stack make upgrades an explicit requalification task. No long-term maintenance or support guarantee was evaluated.

For installation commands, dependency evidence, media and process results, see the [smoke-test report](ENGINE_SMOKE_TEST_REPORT.md).
