# G2 lower-memory diagnostic using retained media and transcript

The approved fresh-ASR diagnostic is still available. Its 1,536 MiB starting threshold leaves 1,024 MiB above the monitored 512 MiB floor for an unmeasured run through application startup, Whisper, selection, fusion and export. At the new read-only check this workstation had 720.5 MiB available. The launch threshold comes from the diagnostic approval. It is not a measured application RAM requirement. [Fresh-ASR proposal](CLIPS_KITTY_G2_H264_REUSE_PROPOSAL.md)

## Verified inputs

- Saved H.264 G2 derivative SHA-256: `08ccb398b58a449b158c6baaae3f16c33c549062989c5243c7526f0f259661c2`.
- The original and derivative each contain 21,212 AAC packets. FFprobe produced an identical ordered record of packet PTS, durations and payload hashes for both inputs. The SHA-256 of each record is `3c03b7381a0939698c866f18d0c0ea058fbabc7dc05b8205fbd1a7848f356fd7`.
- The saved Whisper transcript from the job that created this H.264 derivative contains 192 segments, spanning 5.33–484.72 s. Its hash is `6c2a346a55203f7c68396dd82b27fb2e4145c57f9a45a87a2cadd50beba75c36`. It is the transcript used in the accepted candidate-ID prototype. [Prototype evidence](CLIPS_KITTY_CANDIDATE_ID_LIVE_EVIDENCE.md)

## Proposed next run for review

Use one local Clips Kitty job with the retained H.264 derivative and its own prior transcript, on the same D: workstation with the existing app, engine, model and provider pins. H.264 skips conversion. Clips Kitty checks its normal per-video transcript cache before loading Whisper. Use a new isolated app store. Register the derivative, queue one job while its Runner is stopped, derive the expected Clips Kitty local ID from the resolved registered MP4 path, file size and integer modification time using the pinned engine's existing naming rule, and place a byte-identical copy in that job's normal transcript cache. Verify both hashes before starting the Runner. Treat an unexpected cache miss or source conversion as an abort. No app or engine source changes are proposed.

Set a separate initial memory gate for this cache-use diagnostic during review. Keep the previously agreed operating floors and budgets, one attempt, no retries and the existing 600-second outer deadline. Capture the cache hit, actual provider requests, exported clip validation and cleanup. A standalone selection prototype already demonstrated the text-only scoring path. This test would exercise the managed app path through fusion and export. A result would qualify the specified cached-input path only, with fresh ASR and the remaining same-bytes Phase G comparisons still open.
