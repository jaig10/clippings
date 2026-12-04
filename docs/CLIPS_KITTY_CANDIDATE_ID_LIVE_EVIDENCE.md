# Clips Kitty candidate-ID prototype live evidence

The approved disposable harness ran from application commit `c2763387a87ce55607b23bb4bf3ef85bc02e69f8` with Clips Kitty pin `8a2e6114c3fc1d0f8b7285596db1bba8c6d1a672` and the existing local Qwen 2.5 0.5B llama.cpp CPU provider. The exact harness SHA-256 was `16fa4983885ccf100401a02165aeb52e1bc9bbf0d4a625ae796580b37d583524`. It verified all 192 segments of the approved G2 context-alignment transcript, SHA-256 `6c2a346a55203f7c68396dd82b27fb2e4145c57f9a45a87a2cadd50beba75c36`. [Prototype authorization](CLIPS_KITTY_TIMESTAMP_CONTRACT.md) · [Preflight evidence](CLIPS_KITTY_CANDIDATE_ID_PREFLIGHT.md)

The guarded launcher recorded 1.34 GiB free on C:, 193.82 GiB free on D:, 771.48 MiB available RAM and 3.57 GiB Windows commit headroom. The harness, model, transcript, temporary files and evidence were on D:. The existing Windows system drive and page file remained on C:.

## Live results

The provider's structured chat response contained exactly one request-local identifier or the allowed `none` sentinel. This disposable harness called the pinned provider's schema-aware endpoint directly. The production bridge and adapter were untouched. Six non-overlapping requests included the full transcript, with eight prevalidated options per request. All six selected an ID, finished normally and resolved to source-absolute spans within their own slices.

| Request | Transcript segments | Slice in source seconds | Prompt / completion tokens | Selected ID | Resolved seconds | Wall time |
| --- | --- | --- | ---: | --- | --- | ---: |
| 1 | 1–42 | 5.33–92.22 | 1,073 / 15 | `r01-s06` | 56.52–83.63 | 17.17 s |
| 2 | 43–86 | 92.74–182.54 | 1,206 / 15 | `r02-s06` | 149.01–174.92 | 20.72 s |
| 3 | 87–117 | 182.74–270.78 | 943 / 15 | `r03-s05` | 252.16–270.78 | 15.42 s |
| 4 | 118–149 | 271.02–357.76 | 1,059 / 15 | `r04-s08` | 347.56–357.76 | 15.89 s |
| 5 | 150–178 | 358.80–447.58 | 922 / 15 | `r05-s08` | 434.88–447.58 | 14.33 s |
| 6 | 179–192 | 447.58–484.72 | 599 / 15 | `r06-s07` | 473.04–484.72 | 10.84 s |

Total request wall time was 94.38 s. The provider reported zero context truncations and zero completion-limit hits. The limit was 64 completion tokens per request. There were no retries. All 13 deterministic contract checks also passed. They cover `none`, unknown and cross-slice IDs, duplicates, extra timestamps, malformed or incomplete responses, and invalid bounds. The live run did not exercise `none` because every model response selected an offered ID.

The harness exited 0, process containment reported zero active processes, and the provider port stopped listening. Complete responses, prompts, mappings, provider logs and process receipts remain in the local evidence folder. This is one transcript's evidence of contract compliance. It establishes neither semantic quality nor the cost of full analysis and rendering. No clip was rendered and no production code or settings changed.

## Prompt and response hashes

| Request | Prompt SHA-256 | Response SHA-256 |
| --- | --- | --- |
| 1 | a90781f3a5328d0ba62b597cf050df624606809d16e42ff5bd82dd3f9d0eca70 | 36827c3be9554e18b2a88b36a1f7abe7dadbd4b011b0773788712408bb672861 |
| 2 | dcb97a09008d1e7978ceff829bbf85b98d995714ca230bc5e6df4e38e3fc0bdb | 8e2607979e0601e8338f4d07063b6c7aa8dc268d61a63e1ddf9836327dee4715 |
| 3 | baf47bd3c14655f8d69b58d156adc859523725d5b5c93822d8c4ba29581fc2a6 | b711d81e05992d3e1ae9b889acd72aeb3e50053ce6dd97dd34259fc910ebe471 |
| 4 | fa23325f3dc0ccb68984469b19d1099f3581f9d70eaf5141c7a1c7139badbb28 | f4609bc6bf879f0559c0ee8f520b38ec824779a6f9915ed51e2d1fcdc9b8a745 |
| 5 | 9d96008a53ad0182636ca39e581abd1be8ae7e58df46e501e4b3b6e1c5085c69 | 9dcd7390707ee22ffa7bce83a8a73b1ba970b14a78c5d31210b841a90f278a21 |
| 6 | 9b6fe430727960a343b8e998351bdd67632c13e3d2548ae6ea2a5aec054c41cd | 6273dd32029c893c3f1cf4c51acd3f798f767325298fe599651829de7c542504 |
