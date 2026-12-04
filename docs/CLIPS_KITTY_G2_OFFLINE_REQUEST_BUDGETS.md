# Clips Kitty G2 offline request-budget replay

Run against application revision `428e9c058a3740a493cd4aec16b6414da4c61eef` and Clips Kitty `8a2e6114c3fc1d0f8b7285596db1bba8c6d1a672`. The harness replayed all 153 original G2 Clips Kitty ASR segments, transcript SHA-256 `956c4387136e99008a799c6ef8bde3e11bf2f07cd9710b6802a67782cef00636`. The original source hash is recorded in the [timing diagnosis](CLIPS_KITTY_WINDOWS_TIMING_DIAGNOSTIC.md).

The disposable local harness used the pinned Qwen 2.5 0.5B model and existing bridge, temperature 0.4 and provider context 4,096. It reused the pinned `score_clips.txt` instructions, ordinary JSON mode, the original 10–60 s duration settings and existing parser and timestamp normalization. The replay supplied transcript text. The original audiovisual event list was unavailable in the retained artifacts, so both variants omitted it. The provider rendered and tokenized the complete chat prompt. Both plans used consecutive, non-overlapping segment slices and covered the full transcript.

## Request results

Each request used a 768-token completion limit. Requests ran in order A1, B1, A2, B2 through one provider, so prompt caching and non-fixed model sampling limit direct timing comparisons. Both processes exited after the run and their ports stopped listening. Before startup, available RAM was 895.66 MiB against the unchanged 512 MiB floor.

| Request | Segments | Prompt / completion tokens | Through bridge | Truncated context | Strict JSON / existing parser | Candidate span |
| --- | --- | ---: | ---: | --- | --- | --- |
| A1, 3,072 prompt limit | 1–116 | 3,070 / 216 | 55.84 s | No | Yes / accepted | 13.74–34.62 s after normalization, within slice |
| A2, 3,072 prompt limit | 117–153 | 1,460 / 87 | 15.73 s | No | Yes / accepted | 396.52–415.24 s after normalization, within slice |
| B1, 2,560 prompt limit | 1–94 | 2,557 / 768 | 45.53 s | No | Incomplete at completion cap / rejected | None |
| B2, 2,560 prompt limit | 95–153 | 1,973 / 90 | 24.14 s | No | Yes / accepted | 182.22–204.79 s after normalization, outside this slice (303.50–484.72 s) |

The existing range and duration checks accepted the three normalized candidates against the **full source**. Only A's two candidates were also grounded within the transcript slice sent for their request. Variant A generated two candidate-bearing responses in 71.58 s. Variant B generated one parser-accepted response in 69.67 s, with zero slice-grounded candidates. Total request time was 141.25 s with no retries.

| Request | Prompt SHA-256 | Raw response SHA-256 |
| --- | --- | --- |
| A1 | `4cee820fc10d6004bbcd65f12fef072a4a30e31c4f157f80c073fd6ae477817a` | `393c0a550c8ad81e223dce3887b2a2e53f584d6a9883cfeea2e7df4f9c9b553b` |
| A2 | `ce2dd49f9e002ae40b41b5fab5770e921d373f9dab18e0297246a303eaed52a1` | `f004abae8a009d40964f90325e848d59734042d489b6a8263000fff2552d3167` |
| B1 | `bdd0b208013a716f0c151197a6848538098f0d3f77818200b4e02281767a5544` | `06ba72dc74a6f09710c9b642846c75bd581c2d5039e325dc2a51c58403bfb76a` |
| B2 | `d1126a27c8df1af904d38c902a15646399468f63ad53b9f32078905648c05f81` | `4228f8253edac6d596bcb7485f13690ff39319c7ebdc94d4b414763f68725bef` |

## Next decision

Advance the 3,072/768 budget to a separately reviewed controlled integration candidate. Verify the complete real prompt, including optional audiovisual events, and preserve source-wide transcript coverage. This result covers transcript-based candidate generation on one saved source. It leaves other provider requests, reaction analysis, rendering, total job performance and editorial quality open. No media was processed or exported in this replay.
