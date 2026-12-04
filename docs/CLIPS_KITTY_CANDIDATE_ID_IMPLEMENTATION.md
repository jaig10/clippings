# Clips Kitty candidate-ID implementation evidence

**Review status** · Proposed implementation for independent code review. The approved design is pinned at app commit `7830cbf935df35200fb1c6c41cc98fb5eb9935b3`. The changes add a default-off managed Windows profile for standard local MP4 jobs. The real-source G2 run is a separate review gate. [Approved design](CLIPS_KITTY_CANDIDATE_ID_INTEGRATION_PROPOSAL.md) · [Accepted standalone prototype](CLIPS_KITTY_CANDIDATE_ID_LIVE_EVIDENCE.md)

## Engine patch and provenance

| Artifact | Identity |
| --- | --- |
| Upstream base | `8a2e6114c3fc1d0f8b7285596db1bba8c6d1a672` |
| Patch SHA-256 | `92273036e938322f6183bc399c297ac53e0ec173c7484da0d6bcbb27dc0b3fd7` |
| Derived engine commit | `90de0b3bfa015c9009f6243595854e705b9316d9` |
| Derived engine tree | `cc4e060c958c0a90c5f9dc5f1d1090e9d20abc1b` |

Verified the [checked-in patch](../patches/clips-kitty-windows-candidate-ids.patch) from the unmodified upstream checkout into a fresh D: clone. The resulting revision and tree matched the table and the working tree was clean. Use the following commands to recreate the verified checkout. Set the managed Clips Kitty settings `candidate_id_selection: true` and `candidate_id_repo_dir` to that distinct checkout only for the opt-in. The opt-in uses the derived checkout's tracked `config/settings.yaml`. The patch carries forward the established local G2 settings, with isolated storage supplied by the Runner. Settings validation, settings verification, snapshot construction and launch validate the checkout binding. The legacy settings retain their existing config override behavior. Keep the existing local llama.cpp bridge, CPU llama.cpp process and Qwen 2.5 0.5B GGUF for the G2 run.

~~~powershell
$upstream = 'D:/ai/phase1-clippings-20261201/clips-studio'
$candidate = 'D:/ai/clips-kitty-candidate-ids-verified'
$app = 'D:/ai/clippings'
git clone --no-hardlinks --no-checkout $upstream $candidate
git -C $candidate switch --detach 8a2e6114c3fc1d0f8b7285596db1bba8c6d1a672
git -C $candidate -c user.name=Codex -c user.email=codex@openai.com am --committer-date-is-author-date "$app/patches/clips-kitty-windows-candidate-ids.patch"
git -C $candidate show -s --format='%H %T %P'
git -C $candidate status --short
Get-FileHash -Algorithm SHA256 "$app/patches/clips-kitty-windows-candidate-ids.patch"
~~~

## Tests on native Windows

All test workspaces, runtimes, dependency paths, scratch and evidence were on D:. Application tests used portable CPython 3.11.18, the existing app site-packages and FFmpeg and FFprobe 9.1. Engine tests used portable CPython 3.13.5, the existing engine dependencies and the reproduced checkout. `TEMP`, `TMP` and `TMPDIR` pointed to D:. The following commands show the focused suite selections with the same short Windows base paths. Each new invocation should use a fresh or disposable base directory.

~~~powershell
$tools = 'D:/ai/phase1-clippings-20261201/tools/python'
$ff = 'D:/ai/phase1-clippings-20261201/ffmpeg-9.1-essentials_build/bin'
$env:CLIPPINGS_TEST_FFMPEG = "$ff/ffmpeg.exe"
$env:CLIPPINGS_TEST_FFPROBE = "$ff/ffprobe.exe"
$env:PYTHONNOUSERSITE = '1'
$env:PYTHONPATH = 'D:/ai/clippings/.venv/Lib/site-packages'
& "$tools/cpython-3.11.18-windows-x86_64-none/python.exe" -m pytest tests/test_clips_kitty_selection_bridge.py tests/test_phase_c.py tests/test_phase_e.py -q --basetemp D:/ai/cktests-config-gate

Set-Location -LiteralPath $candidate
$env:PYTHONPATH = 'D:/ai/phase1-clippings-20261201/kitty-env/Lib/site-packages;D:/ai/clippings/.venv/Lib/site-packages'
& "$tools/cpython-3.13.5-windows-x86_64-none/python.exe" -m pytest -o addopts='' -q tests/test_windows_candidate_selection.py tests/test_selection_fusion.py --basetemp D:/ai/ckengine-gate
~~~

| Suite | Outcome |
| --- | --- |
| App bridge, adapter, legacy lifecycle and Phase E modes | 31 passed. This includes legacy snapshot behavior, pin and dirty-tree rejection, strict schema and response metadata, stalled and trickling socket deadlines, managed cancellation during an active structured request, and existing fallback-mode coverage. |
| Patched engine selection and fusion | 32 passed, including all 13 prototype resolver behaviors, additional response checks, deterministic transcript coverage, over-budget failure before provider use, one-attempt failure on truncation, exact neutral candidate fields and timestamps, and the existing fusion/threshold behavior. |

The cancellation fixture first confirmed the provider had received the schema-constrained request and then held its response open. The app recorded `CANCELLED`, the fake engine received the cancellation request, and all three owned stages reported zero active processes. The engine, bridge and model listener ports were checked after shutdown. The legacy lifecycle fixture ran through FFprobe and full FFmpeg decode on synthetic media. An earlier app test invocation with a deeper pytest directory hit Windows path-length failures in fixture finalization. The same suites passed with the shorter D: test base. Raw receipts and test logs remain under `D:/ai/cktests-config-gate` and `D:/ai/phase-g-20261204/kitty-candidate-id-implementation-evidence`.

## Remaining validation

The structured profile has been verified with controlled requests and synthetic integration fixtures. G2 still needs the separate authorized production-path run through actual ASR, the managed bridge, model, fusion and export. Use the original registered G2 bytes and exact app and engine revisions. Retain the established 1 GiB system-drive, 10 GiB D:, 512 MiB available RAM and 2 GiB Windows commit-headroom checks, with D: working paths and an abort below the C: floor. Capture ASR provenance, request and stage timings, token counts, process and resource observations, and full FFmpeg decode and FFprobe results for any exported artifact.
