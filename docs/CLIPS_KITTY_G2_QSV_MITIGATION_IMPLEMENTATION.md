# Clips Kitty QSV source-preparation mitigation evidence

**Status** · Offline implementation and tests complete. Awaiting independent authorization for any conversion attempt. [Approved proposal](CLIPS_KITTY_G2_QSV_MITIGATION_PROPOSAL.md) · [Review](https://chatgpt.com/g/g-p-6a297519a878819192612590b9dcd619-youtube/c/6b12cb80-e940-83ee-87da-ba1b2471c5ee)

The candidate-ID profile passes explicit eligibility through the up-front conversion call in `core/pipeline.py`. The engine verifies Windows, the managed profile, standard local MP4, VP9 input and QSV selection before appending one output option, `-async_depth 1`. The original flags, QSV preset, source registration, input protection, temporary-file replacement behavior and audio fallback are retained. Application code changes only the exact derived-engine pin. [Engine delta](../patches/clips-kitty-windows-qsv-preparation.patch)

| Artifact | Identity |
| --- | --- |
| Original upstream | `8a2e6114c3fc1d0f8b7285596db1bba8c6d1a672` |
| Base candidate-ID patch SHA-256 | `92273036e938322f6183bc399c297ac53e0ec173c7484da0d6bcbb27dc0b3fd7` |
| Previous candidate-ID revision | `90de0b3bfa015c9009f6243595854e705b9316d9` |
| Incremental QSV patch SHA-256 | `e1f44449639d7213e6092125479a09c3d3d9a47749b02e7e87b766ca1ae83a52` |
| New derived engine commit | `c68edb0f87823045d96418fe4972ca1f0cbb5f3d` |
| New derived tree | `a782278f7fa5f157c6f534eb2eed64b4c9527049` |

## Reproduction and scope checks

On a fresh D: checkout from the original upstream pin, both format patches applied cleanly in sequence. The final commit and tree matched the table and Git reported a clean checkout. The original upstream checkout was preserved.

~~~powershell
$app = 'D:/ai/clippings'
$checkout = 'D:/ai/ckqsv-verify'
git clone --no-hardlinks --no-checkout 'D:/ai/phase1-clippings-20261201/clips-studio' $checkout
git -C $checkout switch --detach 8a2e6114c3fc1d0f8b7285596db1bba8c6d1a672
git -C $checkout -c user.name=Codex -c user.email=codex@openai.com am --committer-date-is-author-date "$app/patches/clips-kitty-windows-candidate-ids.patch" "$app/patches/clips-kitty-windows-qsv-preparation.patch"
git -C $checkout show -s --format='%H %T %P'
git -C $checkout status --short
~~~

**48 tests passed** with portable CPython 3.13.5 and D: dependencies and scratch. The command selected `tests/test_windows_qsv_preparation.py`, `tests/test_windows_candidate_selection.py` and `tests/test_selection_fusion.py`. The 16 new tests use a fake FFmpeg process runner. They verify exact argument lists across eligibility cases, separate registered and local job paths, replacement only after success, and input preservation on failure or interruption. The existing 32 selection and fusion checks also passed. No FFmpeg conversion, app, Runner, provider or model was launched. Test receipts are under `D:/ai/phase-g-20261204/kitty-candidate-id-implementation-evidence`.

If separately approved, verify support for the encoder flag using the exact installed FFmpeg build before a single D: conversion run. Use the existing 120-second cap, source hash and four resource floors. Report memory, timing, codec and stream integrity, full decode and cleanup. Clips Kitty's live G2 qualification and Phase G remain open.
