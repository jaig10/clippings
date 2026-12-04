# OpenShorts Windows transcript span selection

The Windows-only detail stage chooses one transcript span identifier from a bounded list. The engine computes the corresponding source-absolute timestamps, verifies the source, window and duration bounds, and retains those transcript segment boundaries through selection. The local provider returns one JSON object with the identifier, score, title and hook. The parser rejects duplicate fields, and the schema rejects missing, unknown or malformed identifiers and extra timestamp fields.

## Port identity

| Artifact | Phase 1B qualification | Transcript-span revision |
| --- | --- | --- |
| Upstream base | `28be61e92f478393bf387108ba88b9c491bb66f2` | `28be61e92f478393bf387108ba88b9c491bb66f2` |
| Windows port commit | `3200a8690526e22640950bb9ad450ee8e1263762` | `e0da345101a17072de566188f85ecf9b3142af5e` |
| Git tree | `1815f332f46ba32f700813d1d814d11831ed1c61` | `7ceb511a2aecd8dee9affb6a862c8bb2cbbaec0d` |
| Patch SHA-256 | `c2ad8bea34ac2458baf7b0c0be94de310d5ccd185e3ff549438f52c0e749eed6` | `9925b80c58b3013f64259af677cf915e656137c2abab11539b497f9d6d5deb16` |

The previous port and patch remain available as historical qualification evidence. The upstream pin, model weights, model settings, resource floors and verification checks carry forward. [Original qualification](PHASE_D_PROVENANCE.md) · [Replacement patch](../patches/openshorts-windows-cli-detail-spans.patch)

## Reconstruct the exact revision

Use PowerShell from a separate OpenShorts checkout containing the upstream base object. Run this in a dedicated shell with `$patch` set to the absolute path of `openshorts-windows-cli-detail-spans.patch`.

```powershell
$base = '28be61e92f478393bf387108ba88b9c491bb66f2'
$expectedTree = '7ceb511a2aecd8dee9affb6a862c8bb2cbbaec0d'
$expectedCommit = 'e0da345101a17072de566188f85ecf9b3142af5e'
$expectedHash = '9925b80c58b3013f64259af677cf915e656137c2abab11539b497f9d6d5deb16'
if ((Get-FileHash -LiteralPath $patch -Algorithm SHA256).Hash -ne $expectedHash) {
    throw 'Patch SHA-256 mismatch'
}
$env:GIT_INDEX_FILE = Join-Path ([System.IO.Path]::GetTempPath()) ("openshorts-" + [guid]::NewGuid() + ".index")
try {
    git read-tree $base
    if ($LASTEXITCODE) { throw 'Cannot load pinned upstream tree' }
    git apply --cached --whitespace=error $patch
    if ($LASTEXITCODE) { throw 'Patch failed to apply' }
    $tree = git write-tree
    if ($LASTEXITCODE -or $tree -ne $expectedTree) { throw 'Tree mismatch' }
    $env:GIT_AUTHOR_NAME = $env:GIT_COMMITTER_NAME = 'Clippings Windows Port'
    $env:GIT_AUTHOR_EMAIL = $env:GIT_COMMITTER_EMAIL = 'clippings-port@users.noreply.github.com'
    $env:GIT_AUTHOR_DATE = $env:GIT_COMMITTER_DATE = '2026-12-04T13:10:00+05:30'
    $commit = git -c commit.gpgSign=false commit-tree $tree -p $base -m 'Port OpenShorts Windows CLI with transcript span selection'
    if ($LASTEXITCODE -or $commit -ne $expectedCommit) { throw 'Commit mismatch' }
} finally {
    Remove-Item -LiteralPath $env:GIT_INDEX_FILE -ErrorAction SilentlyContinue
    Remove-Item Env:GIT_INDEX_FILE
}
git switch --detach $expectedCommit
if ($LASTEXITCODE) { throw 'Cannot check out the verified commit' }
git status --short
```

Use the resulting checkout and the replacement patch as the configured OpenShorts `checkout` and `patch_path`.

## G2 qualification evidence

The registered MP4 matched the Phase G G2 source SHA-256 `bfa2346c484175d5d721129af1ff14e6df296b5c8c3eb9c612bc39b05c25ce17` and duration 492.54 s. The dedicated native Runner used the existing workstation memory floor of 512 MiB, the unchanged 420-second OpenShorts wall deadline and the pinned CPU model.

- The first local-ASR attempt returned `RESOURCE_PREFLIGHT_FAILED` with 254.6 MiB available. The retry started after memory recovered and passed normal runtime provenance verification.
- Local ASR completed in 92.45 s. The three scoring calls completed in 48.81 s and used 2,202 prompt and 115 completion tokens. Detail completed in 32.23 s and used 1,270 prompt and 66 completion tokens.
- Detail selected `window_001_1` and resolved it to `5.33–34.82 s`. The renderer then took those same endpoints. The job reached scene analysis and hit the unchanged overall deadline. The application reported `TIMED_OUT` after 426.27 s including overhead. No clip was published. The CLI shutdown recorded zero active processes, 1,256.31 CPU seconds and 1,912.4 MiB peak job commit.

Eleven focused engine tests passed, including schema failures for unknown, missing, duplicate or malformed identifiers, extra timestamps and source, window and duration violations. Three application adapter tests passed. A clean temporary index applied the patch to the pinned upstream base and reproduced the exact Git tree and commit.

The same-source external-transcript attempt used the application’s existing mode and a transcript saved by the local-ASR retry. It was blocked at preflight with 494.1 MiB available. A five-minute recovery window did not yield enough memory to launch it. The managed app and runner stopped, the provider and API ports stopped listening, and the run-scoped process check found no remaining media or engine processes.

The initial submission was held for a full export. The authorized retry below used the same candidate revision.

## Controlled external-transcript retry

The controlled retry retained port `e0da345101a17072de566188f85ecf9b3142af5e`, the original G2 media bytes, CPU model, memory floor and 420-second deadline. Available RAM at runner preflight was 522.9 MiB. The saved G2 transcript contained 160 segments and the runner recorded its exact SHA-256 as `41d2a9ad6f11c5046f393c98d7d8cac4bf43f01238065a39d66a3ecb15a6dfdd`.

| Stage | Result |
| --- | --- |
| Provider startup | 2.91 s |
| Transcript | Existing external-transcript path loaded 160 segments and skipped ASR. The engine does not emit a separate transcript-loading duration. |
| Scoring | 43.85 s in three completed model calls, 2,202 prompt and 115 completion tokens |
| Detail | 28.50 s, 1,270 prompt and 66 completion tokens. Selected `window_001_1`, source span `5.33–34.82 s`. |
| Input clip and reframe | Approximately 80 s between clip-processing and reframe-start log observations. Scene analysis reported 15 of 15 scenes in about 3 s after reframe preparation. Reframe reported 130.9 s and the complete render stage reported 211.05 s. |
| Runner and output | `SUCCEEDED` in 322.30 s. The existing pipeline registered one `VALID` clip, 29.50 s, 1080×1920, H.264 video and AAC audio. |
| Independent media checks | Fetched app-served bytes matched the registered SHA-256 `2b03220816c64b1a307945b090e10807346c32e1096922c41f686314660ee58c`. FFprobe and full FFmpeg video/audio decode each exited 0. Browser playback advanced from 9.2 to 17.9 s without a media error. |
| Process cleanup | The launcher reported 0 active processes, 1,089.30 CPU seconds and 1,818.3 MiB peak job commit. Runner logs recorded cleanup for OpenShorts, FFprobe and decode. The managed instance stopped and no scoped media processes or API/provider listeners remained. |

The G2 external-transcript qualification checks passed locally and are submitted for independent acceptance. The earlier G2 local-ASR run selected the same span and timed out before export. Startup still depends on the configured memory floor. This single OpenShorts clip does not establish a two-engine editorial comparison.
