# G2 conversion retry resource proposal

**Status** · No-execution proposal for review. The last one-shot conversion authorization was consumed. [Reviewed cancellation](CLIPS_KITTY_G2_QSV_MITIGATION_RESULT.md)

On 4 December 2026, after the owner freed memory, a read-only recheck sampled the workstation ten times over nine seconds. The first spot check showed 1,101 MiB available RAM. The sampled range was 1,012–1,035 MiB available RAM, 4.561–4.575 GiB Windows commit headroom, 1.303 GiB free on C: and 193.119 GiB free on D:. The probe wrote its evidence on D: and launched no FFmpeg, engine or model process.

The earlier isolated conversions started with 955.27 and 714.10 MiB available RAM and were cancelled at the 512 MiB operating floor. The largest observed host-wide RAM drop was 463 MiB before cancellation. No trial reached steady state or completed conversion. The post-cleanup readings leave about 500 MiB above the existing operating floor, close to that observed partial drop. They do not establish adequate starting margin for a new attempt.

## Proposed retry conditions

- Authorize at most one isolated conversion on native Windows when the host can sustain **2 GiB available RAM for 30 seconds immediately before launch**, with workspace, temporaries and logs on D:. Use the current workstation if it can meet that admission target, or another native Windows workstation with sufficient free RAM and the same verified FFmpeg build and encoder support. Record host differences if hardware changes.
- Keep the existing operating floors during execution: 512 MiB available RAM, 2 GiB Windows commit headroom, 1 GiB C: free and 10 GiB D: free. The suggested higher starting memory leaves 1.5 GiB initial margin over the operating RAM floor. It is an experimental admission target; the full-run requirement remains unmeasured.
- Reuse the approved source hash, reviewed QSV depth-one arguments, exact FFmpeg build, D: disposable output and 120-second conversion cap. Keep the app, Runner, inference provider and ASR out of the diagnostic. Abort on any floor breach, preserve cleanup receipts, and verify a completed artifact with FFprobe and full decode. Compare memory and timing only with the limitations imposed by differing launch load and hardware.
- A successful conversion would qualify that isolated stage for this source. Any subsequent full Clips Kitty G2 attempt requires its own review, then Phase G still needs playable outputs from both engines for the editorial comparison.
