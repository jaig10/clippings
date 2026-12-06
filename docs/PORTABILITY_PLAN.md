# Native runtime portability

The portability target is one local app on Windows, macOS and Linux, with the same API, database, job modes, clip metadata and comparison UI. Each engine is enabled only for a tested host/profile combination. The initial Windows release and the pending Phase G comparison are distinct from this portability work. [Initial release and phase status](IMPLEMENTATION_ROADMAP.md)

## Shared runtime increment

- Keep existing Windows defaults and explicit overrides. On macOS, default storage to the user's Application Support directory. On Linux, use an absolute `XDG_DATA_HOME` or the local user data directory. Resolve FFmpeg and FFprobe from PATH on macOS and Linux. Keep explicit executable paths supported.
- Add the macOS physical-memory observation using the documented `psutil.virtual_memory().available`, installed only on macOS. Continue to fail closed if the required measurements cannot be read. Leave Windows and Linux resource measurement behavior intact. [psutil memory documentation](https://psutil.readthedocs.io/stable/#psutil.virtual_memory)
- Reuse the existing OS-specific lifecycle implementation. Test locking, cancellation and child cleanup on real Linux and macOS runner images, alongside native Windows tests from D:.
- The GitHub workflow uses generated synthetic media and test fixtures. No user video, transcript, credentials or model weights are sent to CI. The app remains local. [Standard hosted runners](https://docs.github.com/en/actions/reference/runners/github-hosted-runners)

## Engine qualification follows

| Engine | Current gate | First portable increment |
| --- | --- | --- |
| Clips Kitty | The current managed candidate-ID profile is explicitly Windows-only. The narrowed QSV preparation patch also targets Windows. | Leave the qualified Windows profile intact. Define a macOS/Linux profile using native Python, FFmpeg and a loopback CPU provider. Run one cached H.264 input end-to-end on each target before enabling it. Confirm job-local cache provenance, timeout, cancellation, full decode, and the engine commit, configuration and model weights. |
| OpenShorts | Current app adapter validates Windows executable identity and the reviewed Windows-only profile. | Use a separately pinned native local-MP4 profile. Keep native POSIX locks and process-group cleanup. Preserve the same transcript contracts, span validation and quiet loopback provider. Require a playable export and an in-flight cancellation cleanup test on each target before enabling it. |
| SupoClip | Optional external Linux-backed engine; deferred from the initial release. | Keep the shared runner compatible with a future external adapter. SupoClip integration is a separate milestone. |

The first qualification target is Windows x64, Ubuntu Linux x64 and macOS Apple Silicon. Test evidence applies to the exact tested OS and architecture. Intel Macs and other host variants need their own evidence. A fixture export or an engine's successful startup does not qualify that engine for real-world jobs. A Phase G comparison still requires both engines to receive the same registered source bytes.
