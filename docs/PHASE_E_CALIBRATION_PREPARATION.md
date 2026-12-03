# Phase E calibration preparation

The independent reviewer authorized corpus preparation, blind human references, offline validation and analysis tools, and portable Windows preflight while provider qualification is pending. The reviewer accepted the calibration pilot and preflight checkpoint at `bbb098f83302a6d13d9fa1778ffdab926b0aea8a` and accepted the caption-evidence correction and reference classification at `80a281f05edce0dec81a5dfc31a47df519568d1d`. The original thresholds and the separate approvals for automatic scoring and later phases still apply. [Accepted evaluator design](PHASE_E_EVALUATOR_DECISION.md)

## Calibration pilot

Three published originals provide narrated animation, a two-person interview, and vertical field reporting. The initial nine clip files exercise different cut boundaries, captions and audio levels. The clips are candidates for the calibration split. They have no human ratings and are not frozen. Keep all clips from these originals and their derivatives out of the held-out split. The media and captions are retained locally. [Source and clip fingerprints](../evidence/phase-e-calibration-pilot.json)

| Category | Source and allowed use |
| --- | --- |
| Narrated animation | NASA Scientific Visualization Studio, *Moon Phase and Libration, from the Other Side*. The SVS help page identifies its content as public domain unless noted. Credit NASA’s Scientific Visualization Studio. [Original and credits](https://svs.gsfc.nasa.gov/4253/) · [Usage](https://svs.gsfc.nasa.gov/help/) |
| Interview | NPS Park History Program, *Oral History Topics and NPS Archives*. The item credits NPS and its accompanying guidance identifies NPS-credited multimedia without a copyright symbol as public domain. [Original, credit and usage](https://www.nps.gov/media/video/view.htm?id=7DFA167F-495E-48EC-AEF9-66E6710484B8) |
| Vertical field reporting | USGS Office of Communications, *Cascading Hazards: Earthquake Triggered Landslides*. The item lists public-domain usage. [Original and usage](https://www.usgs.gov/media/videos/cascading-hazards-earthquake-triggered-landslides) |

Rendered captioned variants use the publisher caption track at the matching source time. Quiet variants scale the original audio by 0.18. The muted variant omits the audio stream. A missing supplied caption track does not imply that the entire picture is free of text. Each pilot clip passed FFprobe inspection and full FFmpeg decode. The intended edit characteristics are selection notes. Editorial reference scores require the independent ratings below.

The first held-out candidate batch contained nine technical passes from three additional original works. The reviewer accepted that progress checkpoint at `2f56ba0d87b4b50f2883ff4c418fcdfcf036514c`. The batch receipt SHA-256 was `e14fe62ce981f4d58533d077c512a73efa14e4e4f141cc5707f860a784dbf6d3`.

The expanded inventory reached the candidate count minimums with 42 playable clips from 13 distinct originals. The 24 additional outputs passed FFprobe and full FFmpeg decode. The complete inventory was rehashed and checked against its source lineage, with all clip hashes, work IDs and original byte hashes unique in their respective roles and no original work shared between splits. The private inventory SHA-256 is `b95869234ad5beae9721e81298414bfe90c35cd6b7a4eb718defe352ebe3ccb5`. The candidate inventory stays private and its digest is separate from the eventual reference freeze.

| Split | Clips | Original works | Narrated animation clips | Interview clips | Field reporting clips |
| --- | ---: | ---: | ---: | ---: | ---: |
| Calibration | 18 | 6 | 3 | 9 | 6 |
| Held-out | 24 | 7 | 7 | 6 | 11 |

The reviewer accepted the candidate and packet progress checkpoint at `133690af073cc8f60ce458eb6859c1f0c4c3597c`. FFprobe inspection of the 42 source clips copied into both packets found only MP4 brand, encoder, stream handler and undefined-language tags. Candidate source names, split labels, selection notes and engine identifiers were absent from the inspected container, stream and chapter metadata.

Private caption-review materials include clip-relative frame samples in all three thirds for four calibration and 14 held-out candidates, paired with the matching source caption entries. Readability and spoken correspondence remain pending human verification. No human ratings have been collected.

## Corpus and reference freeze protocol

### Source separation and coverage

Expand to at least 18 calibration and 24 held-out clips. Use at least three categories in each split. Assign each original work one stable ID and one split. Other encodes, excerpts or edits inherit that ID and split. The held-out set uses different original works from all calibration works, including the three pilot originals. Report the number of clips and distinct original works per split and category. Record publisher authorization, source and clip SHA-256, source-to-clip lineage and a clip-level inclusion or exclusion reason. Keep different intended edit quality, caption and audio conditions. During analysis, report how many original held-out works contribute to decisive pairs alongside the approved pair count.

### Caption evidence

Record `caption_track` for a supplied subtitle or caption input. Separately record `visible_caption_evidence` for the rendered clip. Caption accuracy requires at least three distinct readable caption cues spanning the opening, middle and ending that match timestamped speech. Apply the same coverage rule to visible captions already embedded in an original. Assess observable word or timing errors with the [approved anchors](PHASE_E_EVALUATOR_DECISION.md#evidence-requirements-and-scoring-anchors). When cues cannot be read, timed or paired with speech, the criterion is null with a reason. A sidecar provides transcript evidence and requires corroborating visible cues for caption accuracy.

Record each observed cue in `caption_cues`, using clip-relative milliseconds. Link it to a hash-verified readable frame sampled within the displayed cue and a hash-verified corresponding transcript artifact with its speech interval. Use the measured clip duration to classify frame times into thirds. The visible and speech intervals can differ when documenting a real timing error. Use an empty cue list if there are no qualifying observations. Numeric caption ratings require at least one qualifying observation in each third. Keep frame and transcript artifacts private and review their readability, timing and content correspondence against the clip.

### Blind collection and reference calculation

Give each of two human raters an independently ordered blind copy labeled with opaque IDs and a consistent playback interface. Remove revealing file names and hide engine metadata, split, selection notes, model results and prior ratings. The raters complete and submit their ratings independently without discussing individual clips or revising scores in response to another rater. Preserve both original ratings. Each of the six criteria receives an integer from 0 to 10 or null with a reason if evidence is insufficient.

The local helper `python -m scripts.prepare_calibration_raters $inventory $mediaRoot $newPacketDirectory` reads a candidate inventory with `clips` entries containing `id`, media-root-relative `path` and `sha256`. It verifies and copies the exact MP4 bytes into two independently shuffled packets, each with its own opaque filenames, playback links, blank CSV, and scoring anchors. Both 42-clip packets were generated and checked locally. Give each rater only their own `packet-a` or `packet-b` directory. Keep `private-coordinator-key.json`, the candidate inventory, source links and all sample-selection notes with the coordinator.

Preserve each returned sheet as UTF-8 CSV. Use the private coordinator directory containing the original packet files and its key. Supply two distinct pseudonymous rater IDs and a new output filename.

```powershell
python -m scripts.import_calibration_ratings $inventory $packets $returnA $returnB $newReviewFile --rater-a human-a --rater-b human-b
```

The importer rejects incomplete or swapped sheets, verifies that the inventory hashes match the exact MP4 bytes under the returned opaque labels, and preserves each original score and reason. It records the submitted-byte digests and which criteria require a separate blind adjudication. Keep the output private. Confirm actual rater independence and verify caption evidence separately before accepting the imported ratings into a corpus freeze.

| Original ratings for a criterion | Reference calculation |
| --- | --- |
| Two numeric ratings differing by at most two points | Use their arithmetic mean. |
| Two numeric ratings differing by more than two points | Use a third independent human rating for that criterion. Hide the original numeric scores, the raters' identities and model results from the adjudicator. Preserve the adjudication separately. If the adjudicator records null with a reason, the reference is null. |
| One or both original ratings null | Record a null reference and preserve the original reasons. A single numeric rating is insufficient for an independent reference. |

Use the approved weights for all assessed criteria. For a full weighted reference require all six. For a provisional group require the same assessed subset and include story, hook and framing. Normalize the weights over that exact subset. Freeze source and clip hashes, dataset membership, the rubric and weights, original ratings, adjudications and reproducible reference calculations. Keep media and private rating records local. Record the held-out manifest digest before model testing. The separate qualification step and all [calibration thresholds](PHASE_E_EVALUATOR_DECISION.md#calibration-and-degraded-operation) apply to the later experiment.

### Private manifest verification

Run `python -m scripts.verify_calibration_corpus $manifest $mediaRoot` from the repository Python environment. The command reads the final manifest and media without changing them. It verifies actual source and clip hashes, split and rating consistency, and prints the SHA-256 of the exact manifest bytes with its split counts. Freeze that digest before held-out inference. The manifest uses the following fields.

| Level | Required fields |
| --- | --- |
| Manifest | `rubric_version` (`"1"`), `weights` from the application rubric, `frozen_before_held_out_inference` attestation, `sources`, `clips` |
| Source | `id`, stable `work_id`, canonical original-work `origin`, `split` (`calibration` or `held_out`), `category`, documented `authorization`, `duration_ms`, media-root-relative `path`, `sha256` |
| Clip | `id`, `source_id`, `source_sha256`, `split`, source `start_ms` and `end_ms`, measured clip `duration_ms`, `path`, `sha256`, `inclusion_reason`, `ffprobe_passed`, `full_decode`, `caption_track`, `visible_caption_evidence`, `caption_cues`, `ratings`, `reference` and `adjudications` when required |
| Caption cue | `id`, `start_ms`, `end_ms`, `frame` with `path`, `sha256`, `at_ms` and `readable`, and `speech` with `path`, `sha256`, `start_ms` and `end_ms`. Both artifact paths are media-root-relative. |
| Original rating | Pseudonymous rater `id` and `criteria` keyed by `story`, `hook`, `framing`, `captions`, `ending`, `editing`. Each criterion contains `score` and a `reason` if null. |
| Adjudication | Map keyed by criterion. Store the third `rater_id`, `score` and a `reason` if null. |
| Reference | `criteria` with the derived numeric values or null, `weighted_score_ratio` as a reduced `[numerator, denominator]` or null, and `type` of `full`, `provisional` or `unscored`. The exact non-null criterion set identifies a provisional group. |

The verifier checks the consistency of stored claims. Retain separate local evidence for the rights assessment, original-work identity across different encodes, media validation, rater independence, and timing of the freeze. Keep a private exclusion log for candidates that never enter the manifest. The pilot evidence predates the freeze and has no independent ratings.

### Offline calibration report

Before held-out inference, record `repeat_clip_ids` in the frozen manifest. Select at least 12 distinct held-out clips. Represent each reference group for which repeatability will be claimed. After approved inference, run `python -m scripts.analyze_evaluator_calibration $manifest $mediaRoot $recording` with private, validated result records. The command first verifies the manifest and current media bytes. It reads recorded outcomes and scores, calculates metrics and prints a JSON report. Keep the report and associated resource receipts private until review.

The recording contains `frozen_manifest_sha256` and exactly three `runs`. The first run covers every held-out ID and the second and third cover the exact frozen repeat sample. Each run has a distinct `id`, the same `profile` and `results`. The profile fields are `rubric_version`, `evaluator_version`, `prompt_version`, `extraction_asr_version`, `calibration_version`, `server_sha256`, `model_sha256` and `projector_sha256`. Each result has `id` equal to the frozen clip ID, `clip_sha256`, terminal `outcome` and a six-key `scores` object. Keep a row for every planned clip, including failed or abstained results with null scores. Numeric criterion scores in successful results must already have passed evidence validation.

The report keeps full and provisional groups separate by exact criterion vector. It counts decisive human-reference pairs at the approved 1.5-point cutoff. A missing matching model score or a model tie earns no pair agreement. It reports matched pairs separately alongside total decisive pairs and distinct source counts. Criterion median absolute error uses matched examples with at least 12 required per group. Repeatability counts a planned clip/criterion as stable when all three runs supply the same group vector and their score range is at most one point. A group with fewer than 12 planned repeat clips has insufficient repeat evidence. Top-three overlap is diagnostic and is omitted when a tie at the cutoff or incomplete coverage makes it ambiguous. The tool reports measurements for review. It leaves scoring and ranking decisions outside the command.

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
