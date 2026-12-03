# Phase D OpenShorts provenance gate

**Determination requested:** Accept the pinned Windows CLI provenance and resolve the media-tool configuration contract before authorizing adapter implementation.

## Verified identities

| Item | Verified value |
| --- | --- |
| Upstream engine | [mutonby/openshorts](https://github.com/mutonby/openshorts) |
| Upstream base commit | `28be61e92f478393bf387108ba88b9c491bb66f2` |
| Upstream base tree | `d3168ad117676baf03fb38e0342b1705ca4d0473` |
| Tested OpenShorts port commit | `3200a8690526e22640950bb9ad450ee8e1263762` |
| Tested port's sole parent | `28be61e92f478393bf387108ba88b9c491bb66f2` |
| Independently reconstructed port tree | `1815f332f46ba32f700813d1d814d11831ed1c61` |
| Phase 1B delivery commit in `jaig10/clippings` | `efef9bf7c08300c65957bada366b99cdd178a117` |
| Patch Git blob in the delivery commit and Phase D base | `af618896ae7993c09efb276ae55735b4bcf0b6eb` |
| Patch SHA-256 | `c2ad8bea34ac2458baf7b0c0be94de310d5ccd185e3ff549438f52c0e749eed6` |
| Evidence ZIP Git blob in both application commits | `c64e5444924e71d8e12e28912e9d9b4934453aba` |

`3200a869` identifies the engine source used by the Windows smoke. It exists in the detached, clean Phase 1B OpenShorts checkout. `efef9bf7` identifies the reviewed application-repository delivery containing the patch, evidence ZIP and Phase 1B report. The patch in the ZIP and current checkout matches the delivery's Git blob byte for byte. The original upstream checkout remained at the base. Reconstruction used an isolated Git index and object directory.

## Verification and reproduction

From a separate OpenShorts scratch checkout with the upstream base object, use PowerShell and set the patch path to the application repository's reviewed artifact. The temporary index starts from the pinned base. The expected result of `git write-tree` is `1815f332f46ba32f700813d1d814d11831ed1c61`. A newly authored commit can have different Git metadata, so this tree check alone does not establish the identity of the recorded engine commit. On the tested checkout, verify the exact commit, its parent and its tree separately.

```powershell
$base = '28be61e92f478393bf387108ba88b9c491bb66f2'
$patch = 'D:/ai/clippings/patches/openshorts-windows-cli.patch'
Get-FileHash -Algorithm SHA256 -LiteralPath $patch
$env:GIT_INDEX_FILE = Join-Path ([System.IO.Path]::GetTempPath()) ("openshorts-" + [guid]::NewGuid() + ".index")
try {
    git read-tree $base
    if ($LASTEXITCODE) { throw 'Cannot load the pinned base' }
    git apply --cached --check $patch
    if ($LASTEXITCODE) { throw 'Reviewed patch does not apply' }
    git apply --cached $patch
    if ($LASTEXITCODE) { throw 'Reviewed patch failed to apply' }
    git write-tree
    if ($LASTEXITCODE) { throw 'Cannot identify the patched tree' }
} finally {
    Remove-Item -LiteralPath $env:GIT_INDEX_FILE -ErrorAction SilentlyContinue
    Remove-Item Env:GIT_INDEX_FILE
}
```

The ZIP passed CRC validation. Independent SHA-256 computation matched the report for the archived synthetic input (`8c646876fa8660ab4e059bf49fccf8980bef9b99128ed3e7ebf785cc15ed6c0d`), external transcript (`e015eb02c1e8b78bfe93d8703f9bb5422476d72128e4b7f6690d21f9d8a7349a`) and both archived output clips (`88e9c5d7bd31c8c94952ac3ad4c83a314569863d5749719d916bd07d9d23f42c`). The new checks establish artifact identity and patch reconstruction. The Phase 1B runtime results remain historical evidence at this gate. [Phase 1B report](phase-1b-openshorts-windows-port.md) · [Reviewed patch](../patches/openshorts-windows-cli.patch) · [Review archive](../evidence/phase-1b-review-evidence.zip)

## Qualified CLI contract

- The launcher `windows_cli.py` accepts a local MP4 and a fresh output directory. It takes the llama.cpp server, local GGUF model and YOLO paths explicitly. It takes an explicit external transcript or an existing faster-whisper model directory, plus an ASR lock directory, loopback port, cancellation marker and wall timeout. The qualified default is 420 seconds, CPU-only with x264 and one clip worker.
- The launcher checks the local port, then controls its private llama.cpp server on loopback. It attaches the bootstrap to a Win32 Job Object before opening the spawn gate. Phase 1B exercised cancellation in live model inference and FFmpeg rendering and recorded exit 130, zero active Job Object processes and a closed provider listener. The launcher uses exit 124 for its wall deadline. Phase D must confirm app-owned containment, cancellation and timeout across the nested Job Objects on native Windows.
- The workflow emits MP4, renderer metadata and a layout sidecar. Phase D must preserve raw output and logs, capture transcript mode and the pinned execution configuration, and send discovered outputs through common pipeline validation before registration. Engine exit status alone cannot register a clip.
- Runtime verification must compare the base, patched commit and tree, review patch SHA-256, tracked checkout cleanliness and configured executable paths. A mismatch makes the engine unavailable. Provisioning remains an operator step outside queued jobs.

## Media-tool decision for review

LLD Section 10.2 calls for configured media tool paths and argument arrays. The exact reviewed launcher has no FFmpeg or FFprobe path flags. Its `parse_args()` uses `shutil.which`, and its engine subprocess resolves the tools by name. Adding flags would change the reviewed engine tree.

Approve using the existing configured absolute application paths to construct and verify a private child lookup path for FFmpeg and FFprobe. Verify that lookup resolves the configured executables before starting OpenShorts. Use explicit paths for the Python executable, launcher and model arguments. Do not use the user's ambient PATH for media tool selection. Any necessary Windows system directories should be explicitly selected. The common pipeline will still invoke its configured FFmpeg and FFprobe executables by absolute path. The pinned OpenShorts tree stays eligible for runtime validation if the reviewer approves this transport for its media settings.

This submission contains provenance and the focused compatibility decision. Adapter implementation awaits the gate determination.
