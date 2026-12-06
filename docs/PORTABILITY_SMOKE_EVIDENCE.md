# Native portability smoke evidence

The first portability increment was tested from `8f114c8e7e5f4c60f9d84f4edcef1cfd1a0badbc`. It covers the shared app runtime. [Portability plan](PORTABILITY_PLAN.md)

| Host | Evidence | Result |
| --- | --- | --- |
| Native Windows x64, test inputs and scratch on D: | Portable Python 3.11 and FFmpeg 9.1. Before the change, the existing 32 selected tests passed. After the change, those tests and eight platform-runtime tests passed. | 40 passed. One existing Starlette deprecation warning. |
| Native GitHub Ubuntu 24.04 x64 | [Core job](https://github.com/jaig10/clippings/actions/runs/47632917959/job/146029343479) | Passed |
| Native GitHub macOS 15 Apple Silicon | [Core job](https://github.com/jaig10/clippings/actions/runs/47632917959/job/146029343703) | Passed |

The test selection was `tests/test_platform_runtime.py tests/test_phase_a.py tests/test_phase_b.py tests/test_clips_kitty_selection_bridge.py`. The POSIX jobs used native FFmpeg and FFprobe and checked both executable paths before pytest. The test selection covers actual native memory observation, source intake, generated-media export and validation, job cancellation and cleanup, and the Clips Kitty bridge's structured response and deadlines with synthetic providers. Windows sharing-contention coverage remains platform-specific. The hosted job outcomes were verified from GitHub's jobs endpoint. The individual hosted test counts were not independently retrieved.

All input media in the hosted test was synthetic. The real Clips Kitty and OpenShorts engines still require native profile qualification on macOS and Linux. The existing Windows profiles and the D: cached-transcript Phase G test keep their existing gates. No operating system, Docker or WSL setup was changed on the local workstation.
