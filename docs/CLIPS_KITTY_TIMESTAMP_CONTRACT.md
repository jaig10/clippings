# Clips Kitty timestamp response contract

## Finding

Clips Kitty `8a2e6114c3fc1d0f8b7285596db1bba8c6d1a672` asks for timestamps in absolute source seconds. `analysis/highlights.py:148–168` slices existing transcript segments and formats their original times. The prompt's transcript rules require times taken from those lines, and audiovisual events, when present, use the same source coordinates. There is no offset subtraction before the request or addition after the response. The instructions are in the pinned `config/prompts/score_clips.txt`.

The model is instructed to emit numeric start/end values, with an example at `124.5–162.0 s`. The only in-slice response in the corrected G2 replay (B1) returned that exact pair before normalization. Its normalized span fit inside the request slice. That positional check cannot establish whether the model chose the moment from the supplied transcript. The equality is evidence consistent with example copying, and it does not by itself prove the model's reason for choosing those values. [Corrected replay](CLIPS_KITTY_G2_OFFLINE_REQUEST_BUDGETS.md)

| Boundary | Behavior on the pinned path |
| --- | --- |
| Chunking and prompt | `analysis/highlights.py:148–168,405–427` creates chronological, sometimes overlapping chunks. It supplies absolute transcript times and optional events for the slice. The prompt requires times taken from the transcript but gives absolute numeric timestamps in the example. |
| Provider request | `llm/base.py:71–81` uses JSON mode for the Ollama backend. `app/ollama_bridge.py:43–60` asks llama.cpp for a JSON object and forwards the requested completion limit. It returns response text without finish reason. JSON-object mode does not encode the candidate schema, slice bounds or a valid choice list. |
| Parse and validation | `analysis/highlights.py:458–512` parses numeric values without receiving the slice. `find_highlights` flattens candidates across chunks, then checks source-wide bounds and normalizes against the full transcript. Source-wide checks can therefore accept a range that was absent from the response's input slice. |
| Observed result | A2 returned `106.7–123.1 s` for a slice beginning at `280.44 s`. B2 returned `120.9–161.0 s` for a slice beginning at `235.55 s`. A1 and B3 reached the completion cap and were rejected as incomplete. |

The numeric values cannot be safely reinterpreted as slice-relative. There is no contract for that interpretation. Reinterpreting arbitrary model output would also turn some unsupported candidates into seemingly valid clips.

## Proposed contract for independent review

Test a disposable offline prototype first. Build a compact list of selectable spans from the actual transcript segments in each slice. Each entry has a short, slice-scoped identifier and an engine-owned source-absolute span. The model returns only an allowed identifier or an explicit no-selection value. Use constrained structured output if supported by the existing pinned provider. Keep token counts and raw fit evidence for the full prompt. Move the rewrite behind the local Windows analysis profile only if the prototype gives consistent evidence.

Resolve the identifier against the request-local span map before combining candidates from different slices. Require the source, chunk and duration bounds both before and after any boundary adjustments. Preserve common media validation and distinguish an empty valid selection, malformed output, completion-limit exhaustion and out-of-slice timestamps in the evidence. Keep reaction scoring, conversion and render behavior out of the prototype.

| Proposed verification | Expected behavior |
| --- | --- |
| Known identifier and valid boundary | Exact source-absolute span resolves and remains in the supplied slice. |
| Identifier reused in a different slice or unknown identifier | Reject against the current request's map. |
| Span overlaps a source edge or violates minimum/maximum duration | Exclude it from the offered list and fail closed if it reaches validation. |
| Missing, duplicate, malformed or incomplete output or extra timestamps | Reject with a distinct diagnostic. |
| Explicit no selection | Record a valid empty result. |
| Full transcript and provider budget | Preserve all segment coverage, record prompt/completion usage and stop at the approved total budget. |

This audit used existing source and saved responses. It did not repeat inference or process media. The proposal addresses candidate grounding and bounded response shape. It leaves analysis throughput, rendering and editorial quality open.
