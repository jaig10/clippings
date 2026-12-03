# Phase E calibration preparation

The independent reviewer authorized corpus preparation, blind human references, offline validation and analysis tools, and portable Windows preflight while provider qualification is pending. The original thresholds and the separate approvals for automatic scoring and later phases still apply. [Accepted evaluator design](PHASE_E_EVALUATOR_DECISION.md)

## Calibration pilot

Three published originals provide narrated animation, a two-person interview, and vertical field reporting. The initial nine clip files exercise different cut boundaries, captions and audio levels. The clips are candidates for the calibration split. They have no human ratings and are not frozen. Keep all clips from these originals and their derivatives out of the held-out split. The media and captions are retained locally. [Source and clip fingerprints](../evidence/phase-e-calibration-pilot.json)

| Category | Source and allowed use |
| --- | --- |
| Narrated animation | NASA Scientific Visualization Studio, *Moon Phase and Libration, from the Other Side*. The SVS help page identifies its content as public domain unless noted. Credit NASA’s Scientific Visualization Studio. [Original and credits](https://svs.gsfc.nasa.gov/4253/) · [Usage](https://svs.gsfc.nasa.gov/help/) |
| Interview | NPS Park History Program, *Oral History Topics and NPS Archives*. The item credits NPS and its accompanying guidance identifies NPS-credited multimedia without a copyright symbol as public domain. [Original, credit and usage](https://www.nps.gov/media/video/view.htm?id=7DFA167F-495E-48EC-AEF9-66E6710484B8) |
| Vertical field reporting | USGS Office of Communications, *Cascading Hazards: Earthquake Triggered Landslides*. The item lists public-domain usage. [Original and usage](https://www.usgs.gov/media/videos/cascading-hazards-earthquake-triggered-landslides) |

Rendered captioned variants use the publisher caption track at the matching source time. Quiet variants scale the original audio by 0.18. The muted variant omits the audio stream. A missing supplied caption track does not imply that the entire picture is free of text. Each pilot clip passed FFprobe inspection and full FFmpeg decode. The intended edit characteristics are selection notes. Editorial reference scores require the independent ratings below.

## Remaining corpus and reference freeze

1. Expand to at least 18 calibration and 24 held-out clips across at least three categories. Assign each original work and all its derivatives to one split. Keep different intended edit quality, caption and audio conditions. Record source rights, clip lineage, exact hashes and inclusion or exclusion decisions before rating.
2. Give each of two human raters an independently ordered blind copy labeled with opaque IDs. Hide engine identity, split, selection notes, model results and all prior ratings. Use the [approved anchors](PHASE_E_EVALUATOR_DECISION.md#evidence-requirements-and-scoring-anchors), including null for insufficient evidence. Preserve both original ratings. Have a third blind human rater adjudicate criterion differences greater than two points before seeing any model result. Average the two numeric ratings otherwise. Record unsupported criteria as unscored.
3. Freeze source and clip hashes, dataset membership, the rubric and weights, original ratings, adjudications, and reproducible reference calculations. Keep media and private rating records local. Record the held-out manifest digest before model testing. The separate qualification step and all [calibration thresholds](PHASE_E_EVALUATOR_DECISION.md#calibration-and-degraded-operation) apply to the later experiment.

## Portable native Windows preflight

Use the native Windows x64 CPU build of llama.cpp at `b12898`. The SHA-256 of `llama-b12898-bin-win-cpu-x64.zip` is `e0dd0ba5843d846f65bc7bcc3cc403153c4bb6a07ed51da601df119912dc79a4`. Keep the DLLs together with the extracted server. Use model and projector from GGUF distributor revision `1bc3c9f74ceafd4c8d4411cc9cf188bba3798f91`. The harness checks the extracted launcher, model and projector hashes on every run. [Windows release archive](https://github.com/ggml-org/llama.cpp/releases/download/b12898/llama-b12898-bin-win-cpu-x64.zip) · [Pinned model and projector](https://huggingface.co/ggml-org/SmolVLM2-2.2B-Instruct-GGUF/tree/1bc3c9f74ceafd4c8d4411cc9cf188bba3798f91)

Use Python 3.11 and install the repository test extra into a local environment. Set `$providerBin` to the absolute extracted `llama-server.exe` path and `$modelDir` to the absolute directory that contains the two GGUF files.

```powershell
python -m venv .venv
& ./.venv/Scripts/python.exe -m pip install -e '.[test]'
$providerArgs = @(
  '--server', $providerBin,
  '--model', (Join-Path $modelDir 'SmolVLM2-2.2B-Instruct-Q4_K_M.gguf'),
  '--projector', (Join-Path $modelDir 'mmproj-SmolVLM2-2.2B-Instruct-f16.gguf')
)
$preflightReceipt = Join-Path $env:TEMP ('evaluator-preflight-' + [guid]::NewGuid())
& ./.venv/Scripts/python.exe -m scripts.verify_evaluator_provider @providerArgs --preflight-only --output $preflightReceipt
```

`PREFLIGHT_READY` exits 0 and reports that the host met both thresholds at the sample time. `RESOURCE_UNAVAILABLE` exits 3. Preflight-only always leaves `provider_launched` false and never executes the server. The receipt includes the Windows version, architecture, processor, Python, installed physical memory, measured available physical memory and commit headroom. Run the same command without `--preflight-only`, using a fresh output directory, when the alternate host is ready. The full command rechecks capacity before each server invocation. Preserve the complete output directory for review. Only the full runtime success can satisfy provider qualification.

The portable preflight on 2026-12-03 matched the three pinned hashes. It stopped before launch with 886 MiB available physical memory and 3,400 MiB of commit headroom. The minima remain 2,816 MiB and 3,584 MiB respectively. [Windows preflight receipt](../evidence/phase-e-portable-preflight.json)
