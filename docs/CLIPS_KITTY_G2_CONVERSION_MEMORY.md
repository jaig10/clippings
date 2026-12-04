# G2 conversion memory diagnosis

This diagnosis used retained D: records from the single cancelled G2 production-path run. It started no provider, engine or conversion process and made no configuration changes. [Qualification result](CLIPS_KITTY_G2_PRODUCTION_QUALIFICATION.md)

## Timeline

Elapsed times are relative to the launcher. System availability is host-wide physical memory. Peak commit and CPU are for the entire runner-owned process tree. The temporary file creation time anchors the conversion and falls between two monitor samples.

| Elapsed | Event or sample | Available memory | Runner tree peak commit | Runner tree CPU |
| ---: | --- | ---: | ---: | ---: |
| 0.0 s | Preflight | 946.4 MiB | — | — |
| 6.5 s | First sampled Running state, model server starting | 1,009.2 MiB | 67.4 MiB | 1.19 s |
| 11.1 s | Managed services started, before conversion | 909.0 MiB | 587.1 MiB | 4.45 s |
| 17.9 s | Pre-conversion trough | 620.6 MiB | 656.3 MiB | 7.88 s |
| 22.45 s | Last sample before temporary conversion file creation | 929.9 MiB | 707.2 MiB | 11.27 s |
| ~22.95 s | H.264 temporary file created | — | — | — |
| 23.97 s | Conversion in progress | 657.7 MiB | 969.4 MiB | 12.89 s |
| 26.30 s | Monitor below 512 MiB floor, cancellation requested | 508.4 MiB | 982.0 MiB | 15.92 s |
| 29.48 s | Launcher verified all four listeners closed | — | — | — |

At the last sample before the temporary file appeared, available RAM was 929.9 MiB. It dropped by 421.5 MiB by cancellation. The runner tree's peak committed memory rose by 274.8 MiB over those samples. Available RAM had also fluctuated before conversion. A separate ten-sample idle check after cleanup observed 844.5–978.2 MiB available and 3.191–3.216 GiB Windows commit headroom. That check did not launch the provider.

## Attribution and limits

The engine log selected Intel QSV and reported starting VP9-to-H.264 conversion. The 8,126,512-byte temporary MP4 was still being written at cancellation. The engine completed no source replacement, transcript or candidate selection. At the pinned engine revision, `video/encoding.py:268–284` writes this temporary file through its own FFmpeg subprocess. The app receipts identify each managed service and its cleanup, while the monitor queries the aggregate runner job. Neither records the FFmpeg PID's working set or private bytes. The conversion overlaps the last large memory drop, but the retained data cannot allocate the host-wide change among FFmpeg, QSV/shared memory, the other managed processes and concurrent host activity. The provider was resident and answered two model-list requests. The logs show no inference during this interval.

This establishes a conversion-stage resource blocker on the observed run. It provides no direct memory measurements for ASR, structured inference, fusion, or export, and no supported estimate of a sufficient full-run launch margin.

## Proposed next measurement for review

A separately approved reproduction could run only the existing VP9-to-H.264 preparation against a disposable D: copy of the identical G2 input, with no loaded provider. It would preserve the same FFmpeg build and QSV configuration, stop at the same four resource floors, and record per-process working set and private bytes alongside host availability and commit. A time-aligned process record could distinguish the converter from baseline variation. A conversion-only result would leave the full production-path qualification open. An unchanged full-run retry from the observed idle range would repeat the same resource uncertainty.
