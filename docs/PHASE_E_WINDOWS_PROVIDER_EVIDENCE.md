# Phase E native Windows provider qualification evidence

**Determination requested:** Accept or revise the native provider smoke at the exact tested harness revision. Human references, corpus freeze, held-out calibration and automatic scoring approval are separate gates.

On 2026-12-03, the approved Windows Server 2022 x64 runner executed the unchanged harness from `133690af073cc8f60ce458eb6859c1f0c4c3597c`. The isolated workflow commit was `08433e61b60c94a1a565df620cda3c5d88b463b3`. It used a standard four-CPU GitHub-hosted runner, Windows build `10.0.20348`, image `20261129.381.1`, and Python `3.11.9`. The job checked the CPU server ZIP, then the harness checked the launcher, SmolVLM2-2.2B-Instruct Q4_K_M and matching F16 projector on both invocations. The provider was loopback-only and used the harness-generated red and blue frames. [Successful GitHub run](https://github.com/jaig10/clippings/actions/runs/47159848462) · [Exact workflow](https://github.com/jaig10/clippings/blob/08433e61b60c94a1a565df620cda3c5d88b463b3/.github/workflows/phase-e-native-provider-smoke.yml)

| Check | Result |
| --- | --- |
| Standalone preflight | `PREFLIGHT_READY`, 13,976 MiB available physical memory and 17,020 MiB commit headroom, above the 2,816 MiB and 3,584 MiB minima |
| Recheck immediately before provider launch | 13,953 MiB available physical memory and 16,996 MiB commit headroom |
| Server and CPU mode | llama.cpp build `12898` at `a3f7cb2b9`, three threads, 4,096 context, one inference slot, zero GPU layers and projector GPU offload disabled |
| Startup and requests | Started in 2.063 s. Red returned `red` in 17.375 s. Blue returned `blue` in 17.172 s. Both matched the enforced JSON shape. |
| Invalid result handling | The same parser rejected controlled malformed JSON, an invalid color and a truncated completion marker. These were synthetic response fixtures. |
| Resource usage | Peak Job Object commit 2,735.25 MiB. Total qualification elapsed 37.031 s. |
| Cancellation and shutdown | Interrupted an in-flight request. Provider reported exit 130, the Job Object reported zero active processes, and the loopback listener closed. |
| Harness outcome | `QUALIFIED_SMOKE`, exit 0 |

Applying the existing 125% of observed peak commit plus 512 MiB rule gives 3,931.0625 MiB for each measure, or **3,932 MiB** as a whole-MiB minimum for both available physical memory and commit headroom for this measured profile. The local workstation has previously failed the initial preflight. The hosted run establishes observed behavior on the qualified host and configuration.

The first workflow revision `62a7d70c01c1a381c9ac2f9c748e320bb4780a48` was rejected before GitHub allocated a job because it referenced runner context in job-level environment configuration. The corrected revision initialized the runner-local path inside the job and kept the accepted harness unchanged. [Initial workflow run](https://github.com/jaig10/clippings/actions/runs/47159680893) · [GitHub context rules](https://docs.github.com/en/actions/reference/workflows-and-actions/contexts#context-availability)

The complete sanitized archive was recovered from the successful job log and matched its SHA-256 `0a461af27a19e81560b3c852fe504dda7df503fdc10caa9f1d30f65476ea5174`. It includes the original runner, dependency, preflight, qualification and process receipts. Provider stdout and stderr were empty. [Raw evidence archive](../evidence/phase-e-provider-native-windows.zip) · [Readable evidence](../evidence/phase-e-provider-native-windows.json)
