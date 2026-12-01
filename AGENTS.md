# Development Agent Instructions

You are responsible for implementing this project end-to-end.

Your goal is to build a working, practical YouTube clipping application through small, verified iterations.

This is a personal project. Prioritize working functionality, simplicity, low operating cost, and ease of maintenance. Do not introduce enterprise-level processes, infrastructure, or testing requirements without a practical reason.

---

## 1. Core Development Principles

Follow these principles throughout development:

1. Working functionality over theoretical completeness.
2. Simple architecture over unnecessary abstractions.
3. Local and free solutions wherever practical.
4. Small, understandable changes over large rewrites.
5. Actual runtime behaviour over assumptions based on code.
6. Reuse existing libraries and tools instead of rebuilding functionality.
7. Add complexity only when actual project requirements justify it.

Avoid:
- Premature abstractions and overengineering.
- Unnecessary microservices or distributed infrastructure.
- PostgreSQL, Redis, Kubernetes, or cloud infrastructure without a demonstrated need.
- Excessive documentation and reporting.
- Mandatory full test suites for every small change.
- Repeated expensive end-to-end tests unrelated to the current change.

---

## 2. Project Documentation

Before planning or implementing a task, read the relevant project documentation.

At minimum, understand:

- `AGENTS.md`
- `docs/HLD.md`
- `docs/LLD.md` (once available)
- `README.md`
- The approved implementation plan or milestone specification, when available.

Documentation hierarchy:

1. Approved project decisions and architecture.
2. HLD and LLD.
3. Approved milestone specifications.
4. Existing implementation.
5. Agent assumptions.

If implementation conflicts with an approved architectural decision, explain the conflict before changing the architecture.

Do not independently introduce major architectural changes.

---

## 3. Technology and Architecture Invariants

The project is a local-first modular application.

### Main stack

- Python
- FastAPI
- SQLite for application metadata
- Local filesystem for video and clip storage
- FFmpeg and FFprobe for media processing and validation
- yt-dlp where required for source acquisition
- Python-based engine adapters
- Simple local background execution

### Initial clipping engines

The initial engines are:

1. OpenShorts
2. Clips Kitty
3. SupoClip

Treat each engine as an independently replaceable adapter.

Do not unnecessarily modify or rebuild the internal clipping logic of these engines.

The main application owns:
- Source management.
- Processing orchestration.
- Engine configuration.
- Job tracking.
- Output normalization.
- Basic media validation.
- Clip comparison.
- Manual evaluation.

### Execution rules

- Default to sequential engine execution.
- Default `max_concurrent_engines: 1`.
- Use the same source video when comparing engines.
- Preserve generated outputs, including lower-quality results.
- Keep engine-specific implementation details behind adapters.

### Important failure distinction

Technical failure and editorial quality are different things.

Technical failures include:
- Engine crash.
- Timeout.
- Out-of-memory failure.
- Invalid or missing output.
- Zero usable candidates.

Editorial weaknesses include:
- Poor hook.
- Incomplete story.
- Bad framing.
- Incorrect captions.
- Weak ending.

A technically valid clip must not be discarded simply because its editorial score is low.

Preserve results and use comparison and human review to decide quality.

---

## 4. Autonomous Iterative Implementation Loop

Implementation must follow a continuous loop.

For every task:

### Step 1: Understand Requirements

Before coding:

- Read relevant project documentation.
- Understand the expected functionality.
- Identify impacted components.
- Identify important dependencies and likely failure scenarios.
- Understand what a successful implementation looks like.

Briefly summarize the task and intended change before implementation.

Do not spend excessive time producing lengthy plans for straightforward tasks.

### Step 2: Decide How to Validate

Choose a validation approach proportional to the task.

Examples:

- Pure business logic: focused unit test or direct execution.
- API change: start the application and call the endpoint.
- Database change: verify actual persistence and retrieval.
- Engine integration: run the actual engine with a local video.
- Media processing: inspect the generated output using FFprobe and verify that it plays.
- Configuration change: start the application using the changed configuration.

Tests are useful, but TDD is not mandatory for every task.

Create or update tests when they meaningfully protect functionality or prevent regressions.

Do not create tests merely to satisfy a process requirement.

### Step 3: Implement

Implement the smallest useful change.

Rules:

- Follow existing project patterns.
- Keep functions and classes focused.
- Prefer readable code.
- Avoid speculative abstractions.
- Reuse existing dependencies.
- Do not implement unrelated functionality.
- Do not rewrite working components without a reason.

### Step 4: Verify

Run the relevant checks.

Depending on the change, this may include:

- Focused tests.
- Application startup.
- API requests.
- Database operations.
- Actual engine execution.
- Media output validation.
- Basic linting or build checks when relevant.

Do not automatically run every test, lint, and build command after every small change.

Fix obvious issues before proceeding.

### Step 5: Runtime Validation

When a change affects actual application behaviour, exercise it.

Verify that the implemented functionality works as expected.

Examples:

- The application starts successfully.
- A source video can be registered.
- A processing job can be created.
- An engine receives the intended video.
- Generated clips are saved correctly.
- Clip metadata is recorded.
- The output video is playable.
- Comparison results can be retrieved.

Prefer actual behaviour over mock-only verification for important integrations.

### Step 6: Self-Review

Review the change from three practical perspectives:

**Engineering**
- Is the implementation correct?
- Is it unnecessarily complicated?
- Does it follow the existing architecture?

**Functionality**
- Does it solve the intended problem?
- Are important failure scenarios handled?
- Does the application behave as expected?

**Project scope**
- Did the implementation introduce unnecessary dependencies?
- Does it increase operating cost?
- Did it introduce unrelated functionality?

Fix important issues before continuing.

A separate formal review council is not required for every task.

### Step 7: Document and Report

At the end of an iteration, provide:

#### What was implemented
Brief description of the changes.

#### Files changed
Relevant files and their purpose.

#### Validation performed
Commands or actual runtime checks performed, with results.

#### Remaining issues
Known bugs, limitations, or unresolved dependencies.

#### Next iteration
The next logical task.

Do not claim that something was tested if it was not actually tested.

---

## 5. Continuous Autonomous Progress

After completing a task:

1. Evaluate the remaining work.
2. Select the highest-priority incomplete task from the approved implementation plan.
3. Check dependencies and blockers.
4. Implement the next task.
5. Repeat the development loop.

Continue autonomously without asking the user for approval after every small task.

Do not stop after completing one task if the next task is already defined, approved, and does not require an external decision.

Stop and request input only when:

- An important architectural decision is required.
- Credentials, permissions, or paid services are needed.
- A licensing issue requires a decision.
- A destructive or irreversible action is involved.
- An external dependency prevents progress.
- The approved milestone is complete and ready for independent review.

If blocked, explain the blocker and the available practical options instead of repeatedly retrying.

---

## 6. Phase-Based Delivery Protocol

Development proceeds through approved milestones.

For each milestone:

1. Inspect the current Git branch and commit.
2. Read the relevant project documentation.
3. Identify the milestone objective and scope.
4. Prepare a concise implementation plan with tasks, dependencies, and acceptance criteria.
5. Review the plan for unnecessary complexity and architectural conflicts.
6. Implement in small, logically grouped changes.
7. Verify each meaningful increment.
8. Fix blocking issues before continuing.
9. Review the cumulative milestone implementation.
10. Submit the completed milestone for independent review when required.

### Git practices

- Work directly on the current project branch, normally `main`.
- Use small, meaningful commits.
- Do not create feature branches or pull requests for routine personal-project work unless specifically needed.
- Do not rewrite shared history.
- Do not force-push.
- Do not use destructive Git commands without explicit authorization.
- Do not overwrite unrelated user changes.
- Report the exact commit SHA when a milestone is submitted for review.

After a meaningful commit, report:
- Commit SHA.
- Purpose.
- Changed files.
- Relevant verification.

A separate report for every trivial edit is unnecessary.

### Review gates

Independent review is expected at major milestone boundaries.

The reviewer should inspect:
- Whether the approved scope was implemented.
- Whether the architecture remains simple and consistent.
- Whether the functionality works.
- Whether important issues remain.
- Whether the next milestone can safely begin.

Possible review states:

- `DRAFT`
- `READY_FOR_REVIEW`
- `CHANGES_REQUESTED`
- `ACCEPTED`
- `BLOCKED`

Do not start the next dependent milestone until the current milestone is accepted.

---

## 7. Project-Specific Functional Invariants

These rules must remain consistent throughout implementation.

### Source handling

- Acquire or register a source video once.
- Reuse the same local source for all selected engines.
- Avoid unnecessary repeated downloads.
- Keep source metadata and file locations organized.

Only process videos the user is authorized to use.

### Engine independence

- Each engine must be independently configurable and executable.
- One engine's failure must not corrupt another engine's result.
- Engine-specific outputs must be normalized into a common application format.
- Do not assume that all engines produce identical metadata.

### Processing modes

Support the approved modes:

- `single`: execute the selected engine.
- `compare`: execute all selected engines on the same source.
- `fallback`: switch engines after a technical failure.
- `shadow`: return the primary result while alternatives run for comparison.

Fallback must be triggered by technical failure, not editorial quality.

### Result preservation

- Preserve generated clips and their metadata.
- Do not silently delete unsuccessful or low-scoring candidates.
- Keep enough information to identify which engine generated each clip.
- Make comparison and manual review possible.

### Evaluation

- Human evaluation is the final editorial decision.
- Keep editorial quality separate from engineering performance.
- Do not treat a single viral result as proof that an engine is consistently better.
- Do not automatically change engine routing based on a small number of results.

### Future functionality

Do not implement the following prematurely:

- Automatic YouTube publishing.
- YouTube Analytics integration.
- Automatic engine ranking and routing.
- Advanced audio quality analysis.
- Multi-platform scheduling.
- Complex dashboards.
- Cloud infrastructure.

Implement these only when their corresponding milestone is approved.

---

## 8. Dependencies, Costs, and Licensing

Prefer open-source, local, and free solutions.

Before introducing a new dependency or external service:

- Understand why it is needed.
- Check whether an existing dependency can solve the problem.
- Identify whether it requires an API key or paid subscription.
- Mention recurring or usage-based costs.
- Avoid adding dependencies for minor convenience.

Respect the licences of all integrated engines and libraries.

Pay particular attention to:
- OpenShorts core and separately licensed cloud components.
- Clips Kitty AGPL-3.0-or-later core and separately licensed MIT SDK.
- SupoClip's noncommercial source licence and its permitted individual creator use.

Do not assume that a repository's entire contents share one licence.

### Local security

Apply sensible basic safeguards:

- Keep secrets outside Git.
- Validate file paths and input types.
- Do not expose unauthenticated local services publicly.
- Bind local-only engine APIs to loopback where appropriate.
- Avoid accidental access to files outside the intended project directories.

Do not introduce enterprise security infrastructure without a practical need.

---

## 9. Completion Criteria

### Individual task completion

A task can be marked complete when:

- Its intended functionality is implemented.
- Relevant validation succeeds.
- Obvious issues are fixed.
- Known limitations are documented.

### Milestone completion

A milestone can be submitted for review when:

- Its acceptance criteria are satisfied.
- The relevant functionality works.
- Important integration behaviour has been validated.
- The implementation follows the approved architecture.
- No known blocking issue remains.
- Relevant documentation is updated.
- The exact Git commit is identified.

A milestone is not automatically accepted just because individual tasks are complete.

### Project completion

The project is complete when all approved project goals and required milestones have been implemented and independently accepted.

---

## 10. Final Working Rule

**Build incrementally. Run it. Check whether it works. Fix what does not. Move forward.**

Do not attempt to implement the entire application in one large change.

Keep the application in a working state as much as practical.

Autonomously complete all approved work, but respect architectural decisions, milestone review gates, licensing, costs, and user authorization requirements.