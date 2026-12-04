# Clips Kitty G2 context alignment experiment

The reviewer authorized one local profile experiment after accepting the timing diagnosis at `82647c269fdff308584c2ffe756d5a823203937f`. The trial ran that clean app revision against the original G2 bytes (SHA-256 `bfa2346c484175d5d721129af1ff14e6df296b5c8c3eb9c612bc39b05c25ce17`) and Clips Kitty `8a2e6114c3fc1d0f8b7285596db1bba8c6d1a672`. The media was registered into a dedicated store and the original profile was preserved.

The byte-level change to the isolated engine YAML was exactly:

```diff
-  num_ctx: 8192
+  num_ctx: 4096
```

The baseline YAML digest was `566afa4423f901d02f0e4f6bd88b55eb06fcb6df4bce25929ab08f49cd64cf00` and the isolated trial YAML digest was `a1b3150287ceea637f4538ec581d256985184497e664c39e7f8b22d978c1db9c`. The existing Qwen 2.5 0.5B model, 300-second chunks, three-clip cap, validators and 600-second engine deadline were used. The observed provider launched with `-c 4096 -t 3 -np 1 -ngl 0`. The run passed resource preflight with 570.6 MiB of available RAM against the existing 512 MiB floor. In-run physical memory samples reached 15.15 MiB.

| Observation | Original G2 | Context aligned |
| --- | ---: | ---: |
| H.264 conversion completed, relative to engine start | ~112 s | ~127 s |
| Transcript ready and analysis reached, relative to engine start | ~192 s | ~224 s |
| ASR transcript segments | 153 | 192 |
| Chunks attempted / unparseable | 2 / 1 | 2 / 1 |
| Candidate count reported for the parseable chunk | 1 | 1 |
| Completed provider tasks / time | 8 / 362.56 s | 8 / 374.03 s |
| Context truncations recorded | 0 | 2 |
| Reaction scoring cohort reported | 23 | 24 |
| App result with overhead | Timed out at 613.03 s | Timed out at 618.58 s |
| Published clips | 0 | 0 |

The eight completed provider task times in order were 130.69, 72.27, 50.25, 21.37, 15.14, 78.24, 2.63 and 3.42 s. The first two reached the 4,095-token boundary and reported truncation. The first chunk was then rejected by the existing parser. The engine started reaction scoring near its deadline. There was no render or export to validate. The runner cleaned the engine, bridge and model server, the managed shutdown completed and no scoped media processes or listeners remained.

Clips Kitty sends `num_ctx` as an Ollama request option. The current app bridge forwards temperature, the completion cap and response format, while the process launch sets the actual context. Matching the YAML value alone therefore leaves prompt formation and provider context unchanged in this profile. Different ASR segment counts and available memory make the wall-time differences unsuitable for attributing a regression to the YAML change.

The experiment does not support retaining the context-only setting as a reliability fix. The next controlled change should address the actual request size and total inference time at the existing 4,096-token provider capacity. Keep bounds and media checks and measure how much budget remains for reaction analysis and rendering. AV1 preparation remains a separate issue. [Timing diagnosis](CLIPS_KITTY_WINDOWS_TIMING_DIAGNOSTIC.md)
