# G2 saved H.264 input qualification proposal

**Status** · Review requested for one bounded technical diagnostic. No conversion or engine run was performed for this proposal.

An earlier authorized G2 experiment finished converting the registered VP9 MP4 to H.264 and began transcription. Its job-local H.264 file was retained on D:. FFprobe now confirms both files start at zero and retain 1920×1080 video at 30000/1001 fps and AAC audio. Both have a container duration of 492.541678 s. The measured video stream durations differ by 0.001 s. [Earlier conversion and ASR evidence](CLIPS_KITTY_G2_CONTEXT_EXPERIMENT.md) · [Latest QSV diagnostic](CLIPS_KITTY_G2_QSV_MITIGATION_RESULT.md)

| Input | SHA-256 |
| --- | --- |
| Registered G2 VP9 source | `bfa2346c484175d5d721129af1ff14e6df296b5c8c3eb9c612bc39b05c25ce17` |
| Saved G2 H.264 derivative | `08ccb398b58a449b158c6baaae3f16c33c549062989c5243c7526f0f259661c2` |

## Proposed diagnostic

Register the saved H.264 derivative with the app as a new isolated D: diagnostic input. Preserve the original G2 source and its accepted OpenShorts result. Clips Kitty's existing `convert_slow_source` condition skips up-front conversion for H.264. Use one managed Windows candidate-ID job with the current derived engine `c68edb0f87823045d96418fe4972ca1f0cbb5f3d`, the same pinned local CPU model and bridge, and the existing tiny Whisper CPU configuration. Keep the 600-second outer deadline, 12-request and 360-second structured selection ceilings, and the operating floors of 512 MiB available RAM, 2 GiB Windows commit headroom, 1 GiB free on C: and 10 GiB free on D:. Abort and preserve cleanup evidence if a floor fails. No retries, code changes, profile changes, or changes to the original file.

Ask review to set the launch admission margin for this diagnostic. The 2 GiB admission condition in the earlier approval applies to the isolated VP9 conversion retry. The proposed diagnostic removes that conversion, but current evidence gives no complete-run memory estimate for fresh ASR, candidate selection, fusion and export. Record stage timings, transcript provenance, structured requests, resource readings, published clip metadata and FFprobe plus full decode for any output.

A successful run would establish Clips Kitty behavior on saved H.264 G2 input. The derivative has different source bytes from the registered VP9 file, so the accepted original-input OpenShorts clip cannot serve as its same-bytes comparison. To count this derivative toward Phase G, both engines must separately process the same registered H.264 bytes under an approved comparison. The remaining Phase G source coverage and owner editorial review still apply. [Phase G criteria](PHASE_G_USAGE_VALIDATION_PROPOSAL.md)
