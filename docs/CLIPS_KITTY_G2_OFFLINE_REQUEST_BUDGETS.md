# Clips Kitty G2 offline request-budget replay

Run from the clean application revision `8dd34615f323deb4eea3a570ef258240858eeef8` against Clips Kitty `8a2e6114c3fc1d0f8b7285596db1bba8c6d1a672`. This run used all 192 segments from the reviewer-specified G2 context-alignment trial, transcript SHA-256 `6c2a346a55203f7c68396dd82b27fb2e4145c57f9a45a87a2cadd50beba75c36`. Source SHA-256 was `bfa2346c484175d5d721129af1ff14e6df296b5c8c3eb9c612bc39b05c25ce17`.

The disposable harness kept the pinned Qwen 2.5 0.5B model and bridge, temperature 0.4, provider context 4,096 and completion cap 768. It used the pinned `score_clips.txt` instructions and existing JSON mode, candidate parser, range checks and duration normalization. Neither variant included audiovisual events because the original event list was unavailable. The provider rendered the complete chat prompt and tokenized it using the model tokenizer. Both variants preserved all transcript segments in order and split only at segment boundaries.

## Results on the specified transcript

The four-minute inference replay used five requests in order A1, B1, A2, B2, B3. Preflight recorded 885.18 MiB available against the unchanged 512 MiB memory floor. Shared provider caching, non-fixed sampling and differing prompts limit direct timing comparisons. Both process exits and closed loopback ports were verified.

| Request | Segment range and source time | Prompt / completion tokens | Wall time | JSON and parser result | Normalized candidate |
| --- | --- | ---: | ---: | --- | --- |
| A1, 3,072 prompt budget | 1–119, 5.33–275.64 s | 3,071 / 768 | 103.58 s | Incomplete at completion cap, rejected | None |
| A2, 3,072 prompt budget | 120–192, 280.44–484.72 s | 2,355 / 80 | 30.77 s | Valid JSON, accepted | 106.02–124.15 s, outside supplied slice |
| B1, 2,560 prompt budget | 1–93, 5.33–235.55 s | 2,538 / 86 | 5.25 s | Valid JSON, accepted | 124.47–164.22 s, within supplied slice |
| B2, 2,560 prompt budget | 94–177, 235.55–443.70 s | 2,542 / 68 | 35.59 s | Valid JSON, accepted | 121.37–164.22 s, outside supplied slice |
| B3, 2,560 prompt budget | 178–192, 444.28–484.72 s | 1,034 / 768 | 45.28 s | Incomplete at completion cap, rejected | None |

The provider recorded zero context truncations in five requests. Variant A covered the transcript in two calls totaling 134.34 s and returned one parser-accepted candidate, with zero inside its supporting slice. Variant B used three calls totaling 86.13 s and returned two parser-accepted candidates, with one inside its supporting slice. All three normalized candidates passed the engine's **source-wide** range and duration checks. Total wall time was 220.47 s with no retries.

| Request | Prompt SHA-256 | Raw response SHA-256 |
| --- | --- | --- |
| A1 | `7a0fb4bef31a99e23ca31115f482fc934aaeeb0f108d2cb9f6e14e352a8d0c5c` | `b5480c1021e41d468da85c8412cca37beb4f0fbc4be4099acc3241d5ae560375` |
| A2 | `2b98eca77349e4a389d874c9d2bdc48d6176b742e80cdbff5b603bd50f9b9ca2` | `61c066b0e28f4cb348b4cca3d273ee8a2053087694fdd088b02c3da1d1738163` |
| B1 | `9c77839136e35d80f88c88fdb40c284b3d07aab222985e97a00c713a103dc510` | `c2a462de028ebeb49eaa1cec6323d6ed81ab784168aea26e36130046baabae93` |
| B2 | `2fb07f0004fe1d53fdf5218392f75b79aaad59d81299b9d2b23ad786fea75b4e` | `90b8a0a1101a40c1cb5bb49ae4d9ddc8bfd90e9d2df4bbd6a6aa6ce9a89e4056` |
| B3 | `3a32709853aba6145dceb00b83c703437394b4531695528a9de0afa9c8d73509` | `afb96277cfee2bdf0f296fcc4ea9cad8bae64b553a0e6442f3c5b064be859a17` |

## Evidence disposition

The preliminary replay in `8dd34615f323deb4eea3a570ef258240858eeef8` mistakenly used the older 153-segment G2 transcript. Its recommendation to advance the 3,072-token budget is superseded by this controlled result. Both transcripts refer to the same G2 source. The difference in outcomes across transcripts reinforces the need to separate context fit from output completeness and timestamp grounding.

Neither budget consistently produced complete, slice-grounded candidates on the specified transcript. The offline run leaves downstream analysis, rendering, total job performance and editorial quality open. No app code, settings or engine sources changed. Future request-contract work requires its own review.
