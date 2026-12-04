# Phase G proposal — Real-world usage and product validation

**Status** — Proposed for independent review. The initial release is accepted at `2f848848e654b40be87d50d1450ba9da32411ac2`. Use its tested runtime baseline, `e59f27c7f0d5ac339c82ee277554bd2e426fd24e`, for the pilot. [Initial-release evidence](RELEASE_INTEGRATION_EVIDENCE.md)

## Objective

Find out whether the current workflow produces vertical clips the owner would publish, and identify the highest-priority improvement from observed failures. This is a small usage study, with conclusions limited to the selected videos and profiles.

## Video set

Select three to five owner-controlled videos, using YouTube links the owner authorizes for processing or the original local MP4s. Include one long conversation or interview, one educational or technical video, and one video with several plausible standalone moments. Before running either engine, record the video category, approximate length, available transcript, and one or two timestamps the owner expects to make good clips. Those timestamps are reference examples. The owner can also choose previously unmarked moments.

Keep video paths, links, transcripts and any private notes in the local study records. The review submission can use source aliases, sanitized observations and aggregate results.

## Repeatable run and review

1. Check both pinned engines and report any preflight failure or unavailable dependency. Register each source once, then queue one Compare job with Clips Kitty and OpenShorts. Both engines receive the same source bytes. Record the source SHA-256, engine revisions, settings, transcript provenance, execution times, statuses and candidate counts. Report profile or transcript differences as observed.
2. Play every technically valid candidate in the comparison view. For each one, record **Publish**, **Needs edits**, or **Skip** and a short reason. Check whether the moment is interesting on its own, the opening and ending make sense, framing works vertically, audible captions are accurate where captions are available, and silence or abrupt cuts harm the result. Use **Unavailable** for evidence the clip does not provide. Optional blind review can help when engine identity might influence the judgment.
3. For each source, check which marked moments appeared in either engine's results and note strong unmarked moments. Log problems as **Technical** for failed jobs or invalid output, **Editorial** for moment selection, hooks or cut quality, and **UX** for workflow friction. Record the relevant clip timestamp or job evidence, how often the issue occurred, and its impact on the publication decision.
4. Summarize technically valid outputs, publishable candidates, edits needed, and the most consequential problems by engine and source type. Recommend one next engineering priority and cite the observed evidence. If the results do not support a clear priority, identify the specific uncertainty to test next.

### Study-only editorial dispositions

Record these labels in the local study log or review notes. Optional in-app evaluations continue to use the accepted LLD contract and its existing states (`selected`, `rejected`, `maybe`). The study uses the existing database, API and UI. YouTube upload and publishing stay outside Phase G.

| Disposition | Meaning |
| --- | --- |
| Publish | The owner considers the clip ready to publish as-is. This records an editorial judgment only. |
| Needs edits | The owner sees potential and would make changes before publishing. |
| Skip | The owner would pass on the clip. |

## Acceptance criteria

- Complete three to five authorized sources across the planned mix. Record each selected source and both execution outcomes, with at least three same-source comparisons where both engines return playable output before claiming a two-engine editorial comparison.
- Review every playable candidate with the same checklist. Include source-level coverage of expected moments and preserve negative results. A source or engine can produce zero publishable clips and still yield valid study evidence.
- Distinguish a successful run from technical failure or resource unavailability. If fewer than three sources support a two-engine comparison, submit the observed findings and the remaining comparison gap for review.
- Submit a concise findings report tied to the tested revisions and settings. Ask for acceptance of the usage evidence and a separate decision on any engineering follow-up.

## Boundaries

Use the existing application, profiles and optional review UI. Keep automatic scoring and ranking, the human-reference calibration program, SupoClip, publishing and YouTube Analytics outside this study. Actual publishing decisions remain with the owner. Keep implementation paused during Phase G. Phases H–L remain roadmap candidates whose timing and scope depend on the study findings and separate authorization.
