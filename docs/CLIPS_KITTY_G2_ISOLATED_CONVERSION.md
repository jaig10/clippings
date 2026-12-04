# Isolated G2 VP9-to-H.264 conversion measurement

**Result** · Cancelled by the 512 MiB available-RAM floor after 19.703 seconds. No app, Runner, inference provider, ASR, candidate selection or export ran. [Approved diagnosis](CLIPS_KITTY_G2_CONVERSION_MEMORY.md) · [Diagnostic approval](https://chatgpt.com/g/g-p-6a297519a878819192612590b9dcd619-youtube/c/6b12b885-14a4-83ee-9739-55771f6c6338)

## Reproduction

- The single run used the registered G2 MP4 bytes, SHA-256 `bfa2346c484175d5d721129af1ff14e6df296b5c8c3eb9c612bc39b05c25ce17`. The full app's local ingest had remuxed this file before its conversion, producing SHA-256 `5b55163d393d35d0cfec0caa660f0ac1527becbbfe10e7905d57bb3a299b30a4`. The diagnostic used the approved original registered bytes and did not repeat the remux.
- The conversion matched the pinned engine `90de0b3bfa015c9009f6243595854e705b9316d9` code in `video/encoding.py:32–36,111–116,268–284` and the original runtime log's Intel QSV choice. It used the previously configured FFmpeg executable, which reported `9.1-essentials_build-www.gyan.dev` and SHA-256 `ed8f66cb877087a96f5bbb40a2944f0e764f2ad8870d5cb647360d912e62bc07`.
- Effective first-pass flags were `-y -v error -hwaccel auto -i INPUT -c:v h264_qsv -global_quality 23 -preset medium -pix_fmt yuv420p -c:a copy -movflags +faststart OUTPUT`. The bounded run applied the reviewed 120-second limit and made one attempt. The input and scratch output were separate D: paths.

## Measurements

| Host measure | Floor | Preflight | Minimum observed |
| --- | ---: | ---: | ---: |
| Available RAM | 512 MiB | 955.27 MiB | **492.27 MiB** |
| Windows commit headroom | 2 GiB | 3.253 GiB | 2.533 GiB |
| C: free | 1 GiB | 1.318 GiB | 1.318 GiB |
| D: free | 10 GiB | 193.222 GiB | 193.159 GiB |

The monitor recorded 78 samples at approximately 250 ms intervals. Seventy-seven included the identified FFmpeg process.

| Process | Peak working set | Highest sampled private bytes | Reported peak process commit | CPU through last sample |
| --- | ---: | ---: | ---: | ---: |
| FFmpeg | 265.54 MiB | 336.19 MiB | 339.36 MiB | 21.95 s |
| Diagnostic harness | 46.83 MiB | 36.03 MiB | — | 2.13 s |

The host lost 463.0 MiB of available RAM from preflight to the abort sample. FFmpeg accounted for a substantial measured process footprint during conversion. The working set, private bytes and system availability are different measures. The monitor did not capture reliable per-process GPU dedicated/shared memory counters, and the remaining host-wide change is unattributed. This abort demonstrates memory pressure during isolated conversion even without inference or the app. It leaves complete conversion, downstream stages and a sufficient full-run launch margin unmeasured.

The cancellation terminated the Windows Job Object with exit code 130 and recorded zero active processes. Cleanup finished at 19.766 seconds. The 65,536,048-byte D: output was interrupted mid-conversion and is retained as raw evidence. It was neither exported nor playback-validated.

The D: evidence directory `D:/ai/ckconvert` retains the launcher, command identity and arguments, preflight readings, per-process samples, FFmpeg logs, termination receipt and intermediate. Launcher SHA-256 `cbbc916df5107b74e529ca6f0a97e5d678a67b7603e1db806cb2f0aa9477576d`.
