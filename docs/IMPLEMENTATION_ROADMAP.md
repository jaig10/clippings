# Implementation Roadmap

**Project:** YouTube Shorts Clipping & Evaluation Platform  
**Document status:** Execution contract  
**Version:** 1.0.0  
**Last updated:** 2026-12-04  
**Authoritative design:** `docs/HLD.md` v1.0.0 and `docs/LLD.md` v0.2.1  
**Current accepted implementation:** Initial release accepted at commit `2f848848e654b40be87d50d1450ba9da32411ac2` (runtime baseline `e59f27c7f0d5ac339c82ee277554bd2e426fd24e`).  
**Next authorized work:** Read-only Clips Kitty stage-timing diagnosis under Phase G. Any future implementation, automatic evaluator calibration/inference, Phase F (SupoClip), publishing, or Analytics requires separate scope and authorization.

---

## 1. Purpose

This document is the single execution roadmap for the implementation LLM. It describes the complete path from the accepted foundation to the initial usable application.

The implementation LLM must use this roadmap together with `AGENTS.md`, `docs/HLD.md`, and `docs/LLD.md`. It must not reinterpret, replace, or silently amend those approved design documents.

The workflow is deliberately gated:

**Implement one phase → submit evidence → independent review → explicit acceptance → next phase.**

The implementation LLM may prepare a proposal for a later phase, but it must not start that phase until the user has received an explicit `ACCEPTED` determination authorizing it.

## 2. Product goal

Build a practical, personal, local-first YouTube clipping application for Windows. A user should be able to add a video, run one or more existing clipping engines, retain and inspect the generated clips, compare results, and evaluate clip quality through a simple local browser UI.

The application orchestrates existing engines; it does not build a new clipping model.

The main application is responsible for:

- Safe source registration, storage, hashing and metadata.
- Durable jobs and a single background Runner.
- Engine execution and lifecycle orchestration through replaceable adapters.
- Common output normalization, technical validation and persistence.
- Comparing outputs from the same source.
- Editorial evaluation and optional human feedback.
- Keeping execution provenance and useful failure evidence.

### Product principles

1. Preserve every technically valid clip, even if its editorial quality is weak.
2. Technical failure and editorial quality are separate. Fallback is for technical failure only.
3. Compare engines using the same source bytes and retain each engine's independent result.
4. Do not claim that an editorial score predicts virality or views.
5. Keep the system local-first, low-cost and proportionate to a personal project.
6. Do not introduce distributed infrastructure or unnecessary services.
7. Do not publish to YouTube or integrate YouTube Analytics in the initial release.

## 3. Authority and document hierarchy

Read these documents before every phase:

1. `AGENTS.md` — implementation conduct and repository rules.
2. `docs/HLD.md` — accepted architecture and product boundaries.
3. `docs/LLD.md` — detailed contracts, schemas, API and phase gates.
4. This document — phase order, authorization state and submission loop.
5. Existing code and tests — actual implementation behaviour.

If these documents conflict, stop and report the exact conflict. Do not silently choose one or rewrite approved design decisions. A required design correction must be submitted as a narrowly scoped proposal and approved before implementation.

This roadmap does not supersede the LLD. The LLD remains authoritative for technical details and acceptance gates.

## 4. Current project state

| Phase | Scope | Status |
|---|---|---|
| Phase 1 feasibility | Three-engine smoke test and integration feasibility | Accepted; evidence commit `4e5d37c4c84bea6507669cabb1d32a2f27ac370a` |
| Phase A | Application foundation | **ACCEPTED**; commit `45f42cbefaa6a37b83251114690b0e0cafe920bb` |
| Phase B | Durable jobs, Runner and common clip pipeline | **ACCEPTED**; commit `3290413650e6ffd5d640780c85a51aca76a6e09c` |
| Phase B2 | Asynchronous YouTube ingestion | **ACCEPTED**; commit `7cf56404b60a96fbde2159ac19e198a831c0f4a0` |
| Phase C | Clips Kitty adapter | **ACCEPTED**; commit `26183b9461cef06ed7090d3249e19531d9831e99` |
| Phase D | OpenShorts adapter | **ACCEPTED**; commit `da6f279a73c66ee33fb7a947f5f974bd5140d75c` |
| Phase E | Comparison and optional manual/blind review | **CORE ACCEPTED** at `2075220d6716d2e30a1562df7f1c354bba4f7e06`. The initial-release scope amendment defers automatic scoring and ranking. Windows provider qualification is separate technical evidence accepted at `6415c4063e4621342e044fcb98dd66373367cce2`. |
| Phase F | Optional SupoClip adapter | **INTENTIONALLY_DEFERRED_FOR_INITIAL_RELEASE** by independent review. No Linux endpoint is configured. The adapter, remote integration test and HTTPS transport verification are deferred. |
| Initial release | Integrated native application and final acceptance (Section 10 & LLD Section 22) | **ACCEPTED**; commit `2f848848e654b40be87d50d1450ba9da32411ac2` (`ACCEPTED — INITIAL RELEASE COMPLETE`, runtime baseline `e59f27c7f0d5ac339c82ee277554bd2e426fd24e`; LLD Criterion 17 deferred with Phase F; evaluator inference/scoring/ranking, SupoClip, publishing, and Analytics remain outside scope). Next authorized phase: None without separate authorization. |

Phase A acceptance was based on independent source review of commit `45f42cbefaa6a37b83251114690b0e0cafe920bb`. The submitted Windows runtime evidence and 12-test result were reviewed as evidence; they were not represented as locally re-executed by the reviewer.

Phase B was accepted on 2026-12-03 at commit `3290413650e6ffd5d640780c85a51aca76a6e09c`. The reviewer inspected the two corrections and the submitted native Windows results, and authorized Phase B2 as the next phase. Determination: Focused Phase B closure review.

Phase B2 was accepted on 2026-12-03 at commit `7cf56404b60a96fbde2159ac19e198a831c0f4a0`. The reviewer inspected the P1 crash-atomic finalization & P2 Windows child-kill closures, `youtube_download` source_type enforcement, migration `004` v3->v4 upgrade safety, and submitted 33-test & live E2E evidence, and authorized Phase C — Clips Kitty adapter — subject to resolving the LLD Section 23 contract gate first.

Phase C was accepted on 2026-12-03 at commit `26183b9461cef06ed7090d3249e19531d9831e99`. The reviewer inspected the Clips Kitty contract memo (`8a2e6114c3fc1d0f8b7285596db1bba8c6d1a672`), adapter/Runner/process supervision changes, 37-test suite results, and real local-source vertical clip validation, and authorized Phase D — OpenShorts adapter — subject to resolving and submitting the LLD Section 23 / 10.2 OpenShorts provenance gate before adapter implementation.

The Phase D provenance gate review accepted `68b849467e093485d293cdbe86683aec53aa8be3` and authorized adapter implementation. The reviewer approved a private child lookup path verified against the configured absolute FFmpeg and FFprobe executables. The same configured paths are passed directly to the common validation tools. [OpenShorts provenance and compatibility decision](PHASE_D_PROVENANCE.md)

Phase D was accepted on 2026-12-03 at `da6f279a73c66ee33fb7a947f5f974bd5140d75c`. The reviewer inspected the implementation and submitted Windows evidence for both transcript modes, cancellation, timeout and fail-closed verification. Phase E is authorized, with the separate scoring decision required before automatic scoring implementation. [Phase D evidence](PHASE_D_EVIDENCE.md)

The Phase E reviewer accepted the written evaluator contract at `e36ec045470f8f0940442706dfe17154772359c2`. [Phase E evaluator decision](PHASE_E_EVALUATOR_DECISION.md)

The reviewer accepted the Phase E comparison and human-review core on 2026-12-03 at `2075220d6716d2e30a1562df7f1c354bba4f7e06`. The local workstation returned `RESOURCE_UNAVAILABLE` at the initial provider preflight. [Phase E core evidence](PHASE_E_CORE_EVIDENCE.md)

The reviewer accepted the native Windows provider qualification at `6415c4063e4621342e044fcb98dd66373367cce2`. The exact CPU profile passed the synthetic smoke on Windows Server 2022 and measured a post-qualification minimum of 3,932 MiB each for available physical memory and commit headroom before future model loads. Human references, caption verification, corpus freeze and held-out calibration remain separate gates. [Windows provider evidence](PHASE_E_WINDOWS_PROVIDER_EVIDENCE.md)

The initial release was independently accepted on 2026-12-04 at commit `2f848848e654b40be87d50d1450ba9da32411ac2` (`ACCEPTED — INITIAL RELEASE COMPLETE`, based on tested runtime baseline `e59f27c7f0d5ac339c82ee277554bd2e426fd24e`, 92 passed tests, and native Windows E2E verification with SupoClip absent; LLD Criterion 17 remains deferred with Phase F, and automatic evaluator inference/scoring/ranking, SupoClip, YouTube publishing, and Analytics remain excluded). No further phase is automatically authorized. [Release integration evidence](RELEASE_INTEGRATION_EVIDENCE.md)

The Phase G sports pilot at `72c527b2706dc30437b2e99090734395eeb60980` was accepted as limited Windows reliability evidence. The OpenShorts diagnostic at `388c0885f603c86ddac7c0a0309fa92faa568fd0` was accepted, then the replacement Windows port at app revision `4c224a712405095f3f2e1b1ffe20f4363b6a3afc` was accepted for the demonstrated G2 external-transcript path. The G2 local-ASR timeout remains recorded. The reviewer authorized a read-only Clips Kitty timing diagnosis and one unchanged-profile G2 diagnostic run only if the retained evidence is insufficient. Phase G editorial validation remains open. [Review determination](https://chatgpt.com/g/g-p-6a297519a878819192612590b9dcd619-youtube/c/6b126a16-5754-83ee-9345-96a22acaf751)

Do not redo an accepted phase or reopen accepted architecture/design reviews unless new evidence exposes a material defect.

## 5. Phase execution sequence

Phases must be completed in this order. A phase may be split into small internal tasks, but its external acceptance gate remains a single gate unless the reviewer explicitly authorizes staged acceptance.

### Phase B — Durable jobs, Runner and common clip pipeline

**Objective:** Establish reliable job execution and a reusable clip pipeline before integrating any clipping engine.

**Scope:**
- Job and engine-execution state machines and legal transitions.
- Durable SQLite queue claiming and single-Runner lease.
- Lease heartbeat, fencing and stale-owner write protection.
- Cancellation propagation and bounded process supervision.
- Startup recovery/reconciliation after interruption.
- Runner/API operational start and stop scripts.
- Common clip normalization contract.
- FFprobe metadata inspection and FFmpeg full-decode validation.
- Clip metadata persistence and atomic artifact publication.
- Windows filesystem replacement retry behaviour.
- Controlled fixture workflow that exercises the pipeline without a real clipping engine.

**Explicitly out of scope:** Clips Kitty/OpenShorts/SupoClip adapters, YouTube URL ingestion, automatic editorial evaluation, publishing and analytics.

**Acceptance gate:** A controlled fixture workflow can be queued and executed by the single Runner; a clip is normalized, validated, persisted and atomically published; interruption/restart reconciliation works; cancellation and lease fencing are demonstrated; evidence and logs are retained.

**Required submission evidence:** exact commit SHA; schema/migration changes; state-transition tests; Runner lease/heartbeat/fencing evidence; cancellation/process cleanup evidence; restart/reconciliation evidence; FFprobe/FFmpeg validation output; persisted clip and filesystem evidence; focused test output; known limitations.

### Phase B2 — Asynchronous YouTube ingestion

**Objective:** Allow a YouTube URL to become a durable source without holding an HTTP request open.

**Scope:**
- Durable `source_ingestions` table and state transitions.
- Queue ingestion work through the existing single Runner/lease; do not introduce a second worker system.
- Validate supported YouTube URL forms and hosts.
- Run configured yt-dlp as a bounded child process.
- Support cancellation and restart reconciliation.
- Hash, probe and publish the downloaded source through the existing source-management path.
- Ingestion status API and minimal UI status.

**Acceptance gate:** The URL request returns promptly with an ingestion identifier; the Runner completes or fails the task; source hashing, probing and publication are durable; cancellation and restart behaviour are evidenced.

**Explicitly out of scope:** Engine execution, publishing, analytics and a separate ingestion service.

### Phase C — Clips Kitty adapter

**Objective:** Integrate the Phase 1-qualified Clips Kitty local API profile through the common pipeline.

**Scope:**
- Resolve and verify the exact tested engine revision and checkout.
- Confirm actual service startup, health, task submission, polling, cancellation, output inventory/export and shutdown contracts.
- Assign and verify loopback port/lifecycle ownership.
- Implement the adapter and bounded process/service supervision.
- Capture immutable engine/adapter/configuration provenance and raw response/log evidence.
- Normalize and validate every candidate through the Phase B pipeline.
- Preserve valid outputs even when editorially weak.

**Gate dependency:** Resolve the Clips Kitty contract gate in LLD Section 23 before adapter implementation. Do not invent undocumented endpoints or lifecycle behaviour.

**Acceptance gate:** A real local source produces at least one technically validated and persisted clip through the existing Phase B pipeline. Failure, timeout, cancellation and cleanup paths are evidenced. If the engine cannot meet the gate, report it as unavailable/deferred; do not weaken the common pipeline.

### Phase D — OpenShorts adapter

**Objective:** Integrate the qualified native Windows CLI profile without compromising provenance or the common pipeline.

**Scope:**
- Reconcile the exact tested port commit, upstream base, reviewed patch, resulting tree and patch SHA-256.
- Verify pinned revision and patch before execution; fail closed on mismatch.
- Execute the qualified bounded Windows CLI profile.
- Collect raw output, sidecar metadata and useful logs.
- Preserve transcript source/provenance and engine configuration snapshot.
- Normalize and validate through the Phase B pipeline.
- Ensure process-tree cancellation and cleanup.

**Gate dependency:** Resolve the OpenShorts provenance item in LLD Section 23 before adapter implementation. Do not treat different commit references as interchangeable without repository evidence.

**Acceptance gate:** A real local source produces a technically validated and persisted clip through the same common pipeline; provenance, timeout, failure, cancellation and cleanup evidence are submitted.

### Phase E — Comparison and evaluation

**Objective:** Let users generate, browse, play and compare clips, with optional manual and blind review.

**Scope:**
- Compare, Fallback and Shadow mode semantics from the LLD.
- Independent execution outcomes and partial-result retention.
- Candidate grouping by source-time overlap where reliable timestamps exist.
- Clip browse/playback and comparison UI.
- HTTP byte-range playback and path-confined media access.
- Blind-review sessions with opaque clip identities and no engine-identity leakage.
- Optional manual evaluation with the six-criterion editorial rubric and a server-computed weighted score for complete submissions.
- Engineering-performance summaries kept separate from editorial quality.
- Evaluation persistence, including separate normal and blind contexts.

**Deferred evaluator:** Automatic evaluator inference, editorial scores and clip ranking are outside the initial release. Preserve the reviewed evaluator design, provider smoke evidence, calibration tooling and corpus preparation for later work. Future ranking requires separate authorization and the existing gates for independent human references and adjudication, caption evidence, corpus and reference freeze, held-out inference and calibration. Calibration is pending. [Evaluator decision](PHASE_E_EVALUATOR_DECISION.md) · [Calibration preparation](PHASE_E_CALIBRATION_PREPARATION.md) · [Provider evidence](PHASE_E_WINDOWS_PROVIDER_EVIDENCE.md)

**Initial-release acceptance gate:** End-to-end comparison preserves all technically valid outputs. Users can browse, play and compare clips without submitting evaluations. Optional blind review uses opaque identities until explicit reveal. Submitted manual reviews are persisted in separate normal and blind contexts, and the server computes the weighted score for complete reviews.

### Phase F — Optional SupoClip adapter

**Disposition for initial release:** `INTENTIONALLY_DEFERRED_FOR_INITIAL_RELEASE` — no Linux endpoint is configured; SupoClip adapter implementation, remote integration test, and LLD Criterion 17 HTTPS transport verification are deferred beyond the initial release, while native release operation with SupoClip absent (Criterion 16) is required.

**Objective:** Add SupoClip only as an optional externally hosted Linux-backed engine after the native application is stable.

**Scope:**
- Configure an explicit external Linux endpoint.
- Confirm actual API, authentication, task lifecycle, polling, retrieval and cancellation semantics.
- HTTPS by default; explicit opt-in for insecure transport only if the LLD permits it.
- Upload/submit source and retrieve results.
- Preserve remote execution provenance and diagnostics.
- Route outputs through the same local normalization and validation pipeline.
- Ensure missing/unavailable SupoClip never blocks local engines.

**Acceptance gate:** A configured endpoint passes an independent integration test, produces a validated persisted clip, and has documented limitations. If no endpoint is configured, the application must remain fully usable without SupoClip.

## 6. Global engineering rules

These rules apply to every phase:

- One authorized phase at a time. No speculative implementation of later phases.
- Keep the working tree and existing behaviour safe; inspect Git status and current HEAD before changes.
- Do not overwrite user changes or rewrite unrelated files.
- Keep changes small and aligned with the existing codebase.
- Do not add dependencies, services, abstractions or configuration knobs without a concrete need.
- Do not change approved API contracts, schema semantics, state machines or architecture without raising the conflict first.
- Use focused tests and runtime checks proportional to the change. TDD is useful but not mandatory for every edit.
- Do not claim a test passed unless it was actually run; distinguish automated test output, manual runtime evidence and static inspection.
- Never fabricate logs, hashes, commit SHAs, screenshots, media outputs or engine results.
- Do not run real engine workloads during Phase B; use controlled fixtures.
- Keep secrets and machine-specific private values out of Git.
- Preserve raw engine outputs, logs and provenance when later engine phases begin.
- Never discard a technically valid clip solely due to a low editorial score.
- Never trigger Fallback because an output is editorially weak.
- The initial release must leave automatic evaluator execution, automatic editorial scores and automatic clip ranking disabled.
- Keep API request handlers responsive; long-running work belongs to the Runner.
- Maintain the local-first/no-paid-subscription baseline. Any optional external model/API cost must be explicit and disabled/configurable by default.
- Do not add YouTube publishing or Analytics functionality to the initial release.

## 7. Mandatory phase submission format

At the end of each phase, stop implementation and submit a concise, evidence-backed report containing:

1. **Phase and determination requested.**
2. **Repository and branch; exact base and resulting commit SHA.**
3. **Git status** and confirmation whether the working tree is clean.
4. **Summary of implemented behaviour**, mapped to the phase scope.
5. **Changed files** with a short reason for each.
6. **Tests actually run**, exact commands and pass/fail counts.
7. **Runtime evidence** for behaviour that cannot be established by unit tests.
8. **Persistence/artifact evidence**, where applicable (database rows, paths, hashes, FFprobe output).
9. **Failure-path evidence** (timeout, cancellation, invalid input, restart, cleanup) relevant to the phase.
10. **Known limitations, deferred items and deviations** from the LLD/roadmap.
11. **Confirmation that no later phase was started.**

Do not mark a phase accepted in the report. Request independent validation.

## 8. Independent validation and authorization protocol

After submission, the implementation LLM must stop. The reviewer will inspect the exact commit and relevant files, evaluate evidence, and return one of these outcomes:

### ACCEPTED

- The phase's required behaviour and acceptance gate are satisfied.
- No unresolved blocking defects remain.
- The reviewer identifies the accepted commit SHA.
- The reviewer explicitly names the next authorized phase.

Only this outcome authorizes progression.

### CHANGES_REQUESTED

- One or more defects, missing evidence or unmet acceptance criteria remain.
- The reviewer lists findings with severity and exact remediation/evidence required.
- The implementation LLM may work only on those corrections within the current phase.
- The next phase remains unauthorized.

### HOLD / INSUFFICIENT_EVIDENCE

- The submitted evidence is inadequate to make a reliable determination, or a material dependency/contract is unresolved.
- The implementation LLM must provide the requested evidence or resolve the named gate.
- No later phase may begin.

A successful unit-test suite alone does not automatically mean a phase is accepted. Conversely, do not demand unrelated full-system tests when focused evidence is sufficient.

The reviewer must distinguish what was independently inspected or executed from what is only reported by the implementation LLM.

## 9. Progress ledger maintenance

After each accepted phase, update the table in Section 4 with:

- Status = `ACCEPTED`.
- Accepted commit SHA.
- Short reference to the review determination, if available.
- The next authorized phase.

The implementation LLM may update this roadmap's progress ledger only after receiving the reviewer's explicit acceptance. It must not self-approve, pre-mark a phase complete, or change the next authorized phase.

Do not rewrite historical acceptance records. Add a dated entry to the ledger if a correction or later regression requires clarification.

## 10. Initial release definition of done

The initial release is complete when:

- The native API and Runner start/stop locally without requiring Docker, WSL2, PostgreSQL, Redis or distributed infrastructure.
- Source upload/local registration and asynchronous YouTube ingestion work safely and persist across restart.
- SHA-256 source identity and duplicate handling work.
- Durable jobs, single-Runner lease/fencing, cancellation and restart reconciliation work.
- Clips Kitty and OpenShorts use their verified qualified profiles or report clear unavailable status.
- SupoClip remains optional and cannot block native engines.
- All engine outputs use the shared normalization, validation and atomic publication pipeline.
- Compare, Fallback and Shadow follow the LLD semantics and preserve partial successes.
- Clip browsing, playback, comparison and blind review work without identity leakage.
- Optional manual editorial reviews and engineering metrics remain separate. Persist submitted manual evaluations correctly.
- Automatic editorial assessment and ranking are deferred. Future implementation requires separate authorization and the defined evaluator validation gates.
- Logs, provenance, cancellation and failure diagnostics are usable.
- The LLD Section 22 initial-release acceptance criteria are satisfied or any explicitly deferred item has a reviewed disposition.

Completion requires a final independent review of the integrated application.

**Recorded Phase F initial-release disposition:**

- No Linux endpoint configured.
- SupoClip adapter implementation and remote integration test intentionally deferred (`INTENTIONALLY_DEFERRED_FOR_INITIAL_RELEASE`).
- LLD Criterion 17 HTTPS transport verification deferred with Phase F.
- Native release operates and completes integration with SupoClip absent (Criterion 16 satisfied).

## 11. Immediate instruction

**The scope amendment is accepted at `3e37692e0d8c02971520b5685b7b8fce8a4dc215`. The owner resumed the goal and the reviewer authorized initial-release integration and final acceptance work from that baseline on 2026-12-04.**

The implementation LLM must:

1. Read `AGENTS.md`, `docs/HLD.md`, `docs/LLD.md` and the Phase E scope, and inspect the current repository and working tree.
2. Confirm that HEAD contains the accepted Phase E core revision and verify the latest independent review decision.
3. Verify the integrated native application against Section 10 and all 35 LLD Section 22 criteria. Record current evidence, including the SupoClip-absent run and the reviewed criterion 17 deferral.
4. Submit the exact resulting revision for independent final acceptance. Preserve the evaluator and its qualification gates for a later release. Evaluator implementation and inference, SupoClip implementation, publishing and Analytics stay outside this integration scope.

---

**End of Implementation Roadmap v1.0.0**
