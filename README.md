# YouTube Shorts Clipping & Evaluation Platform

Local-first Python/FastAPI modular monolith for processing long-form videos across multiple replaceable AI clipping engines, normalizing and validating generated clips, and comparing outputs through human evaluation.

## Current Status

- **Phase 0 (Foundation):** `ACCEPTED` — [AGENTS.md](AGENTS.md) and [docs/HLD.md](docs/HLD.md) (v1.0.0)
- **Phase 1 (Engine Feasibility & Compatibility):** `ACCEPTED`
  - **Clips Kitty:** `FEASIBLE_WITH_LIMITATIONS` on native Windows (headless API + local model) — [Phase 1 report](docs/phase-1-engine-feasibility.md)
  - **OpenShorts:** `FEASIBLE_WITH_LIMITATIONS` on native Windows via bounded CPU CLI patch — [Windows investigation](docs/windows-compatibility-investigation.md), [Phase 1B report](docs/phase-1b-openshorts-windows-port.md), [patch](patches/openshorts-windows-cli.patch)
  - **SupoClip:** `FEASIBLE_WITH_LIMITATIONS` as an optional Linux-backed engine — [Phase 1C report](docs/phase-1c-supoclip-linux-feasibility.md)
- **Next Gate:** Prepare `docs/LLD.md` once explicitly authorized, grounded in the Phase 1 findings and [environment inventory](docs/environment-inventory.md).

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
