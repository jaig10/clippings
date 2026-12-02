# Phase A application foundation evidence

**Status:** Ready for independent review. Windows verification ran on 2 December 2026.

## Acceptance

| Check | Evidence |
| --- | --- |
| Documented startup and clean shutdown | Python 3.13.5 ran `python -m app`. Uvicorn completed startup on `127.0.0.1:18080`. Ctrl+C ran the application shutdown hook, disposed both SQLite engines, finished the server process and closed the listener. |
| Health and browser shell | Live `GET /api/v1/health` returned HTTP 200, `status=ok`, `database=ok`, and `schema_version=1`. The Sources page and Jobs, Clips and Evaluation navigation loaded. Both intake forms submitted successfully in the browser using already registered fixtures and displayed the duplicate result. |
| SQLite and migrations | An empty database migrated to version 1. The automated restart test reopened it with two sources. The live database reported WAL mode, `integrity_check=ok` and two persisted records. A two-connection test demonstrated that an active writer excludes another writer and a concurrent reader can read the existing snapshot. The Phase A schema contains only `sources`. |
| Streamed upload | Live raw HTTP upload returned 201 for the original bridge fixture, 10,160,080 bytes, 84.833333 s, 640 × 360, H.264/AAC. SHA-256 `8c646876fa8660ab4e059bf49fccf8980bef9b99128ed3e7ebf785cc15ed6c0d` matched the request and managed file. |
| Allowlisted import | Live registration returned 201 for a generated local video, 1,553 bytes, 1.5 s, 96 × 64, MPEG-4 video. SHA-256 `e70f3589366af372cd162058943085bceb47244b0902c29f6947ffcc25d89a7f` matched the input and managed copy. |
| Hash, metadata and duplicate handling | Both records persisted READY, dimensions, duration, codec and stream presence. Live duplicate returned 200 with the original source ID. Two concurrent identical requests in the automated suite returned 201 and 200 with the same ID and one managed file. |
| Limits, disk pressure and invalid media | Tests checked declared-size and chunked overages (413), disk preflight and simulated disk-full writes (507), empty uploads, and actual FFprobe rejection of invalid bytes. Live invalid media returned 422. The disk tests simulated low space without filling the workstation volume. |
| Interruption and path safety | Tests verified that an interrupted stream leaves no temporary file, a failed atomic publication retains its staged copy, and traversal, out-of-root imports, UNC paths and cross-origin writes are rejected. Live out-of-root import returned 403. The live temp directory held zero incomplete uploads. |
| Automated suite | **12 passed** with FFmpeg and FFprobe 9.1 Essentials after the startup correction. Starlette emitted one test-client dependency deprecation warning about httpx. |
| Implementation boundary | The [consolidated LLD v0.2.1](LLD.md) retains the Phase B idempotency index contract. Phase A uses raw streaming, managed Windows storage, a SQL versioned migration and local source routes. Engine execution, YouTube acquisition, comparison, evaluation and publishing belong to later phases. |

## Reproduce

Follow the [Windows startup instructions](../README.md#run-phase-a-on-windows). For isolation, set `CLIPPINGS_DATA_DIR` to an empty directory on a local drive and use an explicit `CLIPPINGS_IMPORT_ROOTS` JSON array containing a test directory. Set `CLIPPINGS_FFPROBE_PATH` to the absolute binary path and optionally set `CLIPPINGS_PORT=18080`. The launcher sets `TEMP` and `TMP` to the managed temporary directory. Upload the synthetic bridge MP4 from the [Phase 1B evidence archive](../evidence/phase-1b-review-evidence.zip), then register a different valid file under the allowed directory. A repeated byte-identical submission should return the existing record. Check the stored files beneath `data/sources/<id>/` and issue `PRAGMA integrity_check` on `app.db`.

Validation used FastAPI 0.165.0, Uvicorn 0.55.0, SQLAlchemy 2.1.9, Python 3.13.5, and SQLite as bundled with Python. Use the [tests](../tests/test_phase_a.py) with real FFmpeg/FFprobe for an automated replay.

## FFprobe startup correction

The independent review of `d57a836` identified one required change. Startup now checks the configured FFprobe path and runs a five-second-bounded `-version` command. The real Windows launcher exited with code 3 for both a missing file and a non-executable file, with a configuration diagnostic and no listener or migrated database. With a valid executable it started successfully, reported healthy, reopened both persisted sources, and returned HTTP 200 for a duplicate upload. Runtime FFprobe timeout still returns `MEDIA_VALIDATION_TIMEOUT` and removes the incomplete staging file. The suite reran the existing valid and invalid media tests and added three focused cases.

## Git handoff

| Commit | Scope |
| --- | --- |
| `8e9089aa98444dccff31f99484581744ef6b3ac2` | Consolidate the v0.2.1 patch set into the recovered v0.2.0 baseline |
| `8225cc10b2c384643535b531cb397602c1e5b2e5` | Settings, structured logging, SQLite and the source migration |
| `ad934a58a9d7799fe046a62ecdaa10370c30b269` | Source intake, browser shell and focused tests |

The work used the checkout aligned with GitHub’s `main`. The separate original checkout retains its draft and pre-existing files. The final evidence commit is the review target. Phase B awaits the review decision. Power loss and actual 20 GiB files were outside this run. The configured limit and bounded streaming are covered by focused tests; unresolved crash artifacts are reported at startup for reconciliation.
