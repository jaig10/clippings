# G2 reduced-buffer QSV conversion result

**Result** · The installed encoder confirmed support for `-async_depth 1`. The single isolated conversion crossed the available-memory floor at 3.172 s and was cancelled. The test produced no validated media. [Approved implementation](CLIPS_KITTY_G2_QSV_MITIGATION_IMPLEMENTATION.md) · [Run authorization](https://chatgpt.com/g/g-p-6a297519a878819192612590b9dcd619-youtube/c/6b12cb80-e940-83ee-87da-ba1b2471c5ee)

The run used app revision `1d268d2cf4f3ae16b880fbc7e0d0264182714a1e` for the harness and derived engine `c68edb0f87823045d96418fe4972ca1f0cbb5f3d` for the conversion arguments. The registered G2 source SHA-256 remained `bfa2346c484175d5d721129af1ff14e6df296b5c8c3eb9c612bc39b05c25ce17`. FFmpeg reported version `9.1-essentials_build-www.gyan.dev`, and the executable matched the reviewed hash `ed8f66cb877087a96f5bbb40a2944f0e764f2ad8870d5cb647360d912e62bc07`. All test paths and outputs were on D:.

The encoder help describes `async_depth` as QSV processing parallelism, supports a minimum of 1, and lists 4 as the default. The retained help output has SHA-256 `340cd6b264c12630945f4586a9e3c7a393b5eae30f3119cf825a5456e4c45a3a`. The one conversion used the following argument sequence, with `-async_depth 1` the only encoding option added from the baseline attempt.

~~~text
-y -v error -hwaccel auto -i INPUT -c:v h264_qsv -global_quality 23 -preset medium -async_depth 1 -pix_fmt yuv420p -c:a copy -movflags +faststart OUTPUT
~~~

| Host measure | Floor | Preflight | Minimum observed |
| --- | ---: | ---: | ---: |
| Available RAM | 512 MiB | 714.10 MiB | **495.43 MiB** |
| Windows commit headroom | 2 GiB | 3.131 GiB | 2.754 GiB |
| C: free | 1 GiB | 1.325 GiB | 1.324 GiB |
| D: free | 10 GiB | 193.120 GiB | 193.119 GiB |

Twelve host samples were recorded, eleven with FFmpeg counters. FFmpeg peaked at 235.71 MiB working set, 293.62 MiB sampled private bytes and 296.75 MiB peak commit, with 1.92 CPU seconds through the last sample. The monitor terminated the Windows Job Object at the RAM floor. Cleanup completed in 3.187 s, with exit code 130 and zero active owned processes. The interrupted 262,192-byte temp MP4 remains diagnostic evidence. FFprobe and full decode were inapplicable because conversion did not complete. The app, Runner, model and ASR did not run.

The first isolated diagnostic started with 955.27 MiB available RAM and ran 19.703 s before cancellation. This attempt started with 241.17 MiB less available, and its shorter window yielded fewer samples and lower observed FFmpeg peaks. The trials therefore cannot isolate the memory or throughput effect of reducing encoder depth, and this run does not qualify the mitigation. It also does not yield a Clips Kitty comparison clip. [Baseline conversion measurement](CLIPS_KITTY_G2_ISOLATED_CONVERSION.md)

Raw evidence remains in `D:/ai/ckqsv-live`, including the exact command, encoder help, process samples and cleanup receipt.
