# Preliminary blind editorial comparison

Three existing exports of the original bridge fixture were copied under randomly assigned A/B/C labels. A separate CPU faster-whisper tiny pass produced review transcripts from each finished MP4. I rated the anonymized transcript sequences and inspected anonymized contact sheets sampled every three seconds before reading the engine mapping. Scores use 1 (weak) to 5 (strong) and represent one evaluator. Pacing reflects spoken segment timing and sequence. Performance, voice delivery and fine-grained cut timing were outside this transcript-and-frame review. The panel has no human subject and captions were disabled, so subtitle readability and subject framing are unscored. [Transcripts and sampled frames](../evidence/phase-1-editorial-and-kitty-evidence.zip)

| Blind label | Hook | Relevance | Standalone completeness | Narrative coherence | Pacing | Ending | Subtitle readability | Subject framing |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- |
| A | 4 | 5 | 4 | 5 | 4 | 5 | Unscored | Unscored |
| B | 2 | 4 | 1 | 3 | 3 | 1 | Unscored | Unscored |
| C | 5 | 5 | 2 | 4 | 4 | 1 | Unscored | Unscored |

- **A** opens with an unfamiliar observation about a bridge gap, explains the lesson and applies it to a garden gate. It has a concrete ending when the latch finally closes. The word “Now” and the bridge reference assume some prior context.
- **B** starts with the narrator’s expectation about the repair, with the crew already implied. The measuring-tape reversal creates curiosity but the clip stops at the first water-height mark, before the second mark and their significance are explained.
- **C** leads with the strongest self-contained premise, then introduces the scene and the unexpected measurement. It stops around the introduction of the marked post, before the reason for the measurement. The independent ASR pass has obvious substitutions in the last line, so the precise final word is uncertain.

## Reveal

| Blind label | Engine | Export duration | Engine-reported source window |
| --- | --- | ---: | --- |
| A | Clips Kitty | 26.667 s | 57.34–83.60 s |
| B | SupoClip | 18.333 s | 00:10–00:28, whole-second API fields |
| C | OpenShorts | 25.100 s | 0.00–25.02 s |

The clips offer different editorial uses. A is a payoff with an application, C is a strong opening, and B is a middle segment that needs the missing explanation. All remain in the evidence. No score threshold or deduplication removed any export. The two OpenShorts transcript modes produced the same bytes and are a single editorial item with two execution records.

The result supports comparing candidates from different engines on one source. One synthetic source, one output per profile, different transcript/model settings, and fallback paths in two runs give insufficient evidence for a permanent winner. A later editorial trial would need authorized real footage with faces and representative speech, matched clip budgets and caption settings, and independent human ratings.
