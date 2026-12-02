# Phase 1 determination

**FEASIBLE_WITH_CHANGES** for a personal, CPU-first application using a shared local MP4 and sequential engine adapters. All three engines produced a valid clip from the same source. The evidence qualifies two native Windows profiles and one optional Linux-backed profile. The requested audit and design recommendations are ready for independent review. Implementation remains gated on an approved LLD.

| Question | Finding |
| --- | --- |
| Which engines work locally? | Clips Kitty’s headless API and the pinned, patched OpenShorts CLI ran on native Windows. SupoClip ran self-hosted on a Linux runner using PostgreSQL, Redis and ARQ. Native Windows SupoClip remains unqualified. |
| Which are free to use? | The tested local profiles require no paid subscription. OpenShorts core is MIT. Clips Kitty’s engine is AGPL-3.0-or-later. SupoClip allows qualifying self-hosted personal use under its pinned license. Confirm the license bounds for the intended deployment. |
| Which can be integrated programmatically? | All three. Clips Kitty and SupoClip use their HTTP contracts. The qualified OpenShorts integration uses its CPU CLI and process exit plus output validation. |
| Which supply machine-readable metadata? | All three. Kitty has source ranges, clip IDs/scores and clip-local words. OpenShorts emits a JSON sidecar with selections and transcript. SupoClip returns source ranges, excerpt, IDs, and score fields. Raw fields have different precision and semantics. |
| Can one installation support all three? | A single Windows application can expose all three adapters. Enable Kitty and OpenShorts locally and mark SupoClip unavailable until a qualified external Linux endpoint is configured. |
| Is the architecture unnecessarily complex? | The modular monolith, filesystem and SQLite fit the evidence. Shared PostgreSQL/Redis, parallel engine execution and universal transcript injection would add work beyond the demonstrated need. |
| Which should be primary? | Clips Kitty as the initial Windows operational baseline because the headless integration works with its unmodified engine and emits useful metadata. Pin the inference environment and keep its model and listener lifecycle explicit. The verified render used Intel QSV. Qualify software encoding before making it a requirement. |
| Which should be fallback or specialist? | Use OpenShorts as the Windows technical fallback and specialist for verified external transcripts. Keep SupoClip optional as a Linux-backed comparison engine. Weak clips, low scores and internal fallbacks that still export valid media do not trigger app fallback. |
| What changes are required in LLD v0.1.0? | Record verified I/O route and process contracts, explicit transcript capabilities, typed cancellation/reconciliation, raw score and source timestamp provenance, and sequential resource limits. [Section-by-section changes](LLD_GAP_ANALYSIS.md) |
| Is it ready for final LLD review? | The audit evidence and recommendations are ready to review. Before final approval, select the authoritative draft and resolve the implementation-gating entries. No LLD rewrite or application implementation is authorized by this determination. |

A synthetic fixture cannot qualify subject framing, rendered captions, long-video stability or editorial performance on real footage. The anonymized review does show that the selected windows serve different editorial purposes. Keep every valid candidate, group duplicates with provenance, preserve malformed output separately, and use technical failure alone to trigger fallback.

[Repository audit](ENGINE_AUDIT.md) · [Interface matrix](ENGINE_INTERFACE_MATRIX.md) · [Smoke tests](ENGINE_SMOKE_TEST_REPORT.md) · [Blind editorial comparison](ENGINE_QUALITY_COMPARISON.md) · [LLD gap analysis](LLD_GAP_ANALYSIS.md)
