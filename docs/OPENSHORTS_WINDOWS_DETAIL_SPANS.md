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

**Qualification remains open.** The runtime evidence verifies that the candidate-span contract resolves a source-bounded clip and reaches rendering. G2 still needs an exported file, FFprobe, full decode and playback before accepting the replacement pin. The branch retains the candidate and evidence for independent review. The accepted release pin remains on main.
