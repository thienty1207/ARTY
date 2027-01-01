# ARTY — Architecture / Product Decision Records

**Baseline V1.0 · 14/12/2026.** Accepted here means explicitly agreed direction in discussion, not verified implementation. Proposed items require owner approval before affected release. Supersede with new ADR, never silently overwrite history.

| ADR | Status | Decision | Why / alternatives / consequences |
|---|---|---|---|
| ADR-001 | Accepted | ARTY; individual football skills coach | ART + TY; focus on short personal/reference clips, not Google-like livescore or 90-min analysis. Broad sports platform postponed. Trademark/domain not verified. |
| ADR-002 | Accepted | 50+6 scope, five phases from PDF | Preserve IDs and gates. Do not implement phase 5 before core validated; enablers not new product features. |
| ADR-003 | Accepted | Flutter + Dart mobile-first | One mobile codebase, custom video visualization, native plugin interfaces. React Native/Tauri alternatives not selected; native integration and iOS build still required. |
| ADR-004 | Accepted | FastAPI/Python as main backend V3 | Build fast, direct AI ecosystem; Go/Chi, Bun/Hono and Axum alternatives superseded. Do not migrate based on 20k accounts; profile actual bottleneck. |
| ADR-005 | Accepted | Modular monolith + independent workers | Faster/cheaper than full microservices, API and worker can scale independently; contract boundaries now, extraction later. |
| ADR-006 | Accepted | R2 direct upload + Redis/Celery queue + PostgreSQL | Avoid proxying video; queue heavy jobs; DB authoritative. Requires private upload, idempotency, recovery, rate limits and cost protection. |
| ADR-007 | Accepted | MediaPipe + Gemini with custom motion/rubric engine | Pose data and algorithms measure; LLM explains only. Native inference/local-first when feasible; Python reference and server fallback. No self-training initially. |
| ADR-008 | Accepted | PostgreSQL, SQLite/Drift, RevenueCat; Firebase Auth portion superseded | Based on V3 baseline; service and privacy terms/fees must be checked before launch. Identity selection is replaced by ADR-020. |
| ADR-009 | Accepted | Accuracy/evidence/privacy first | Unknown not fake zero; validated rubric, timestamp links, no unauthorized video or endorsement. Report quality gates before commercial use. |
| ADR-010 | Accepted (architecture: C, hybrid on-device first); release conditions open | [PoC reference pipeline Python first, native parity spike in phase 1](#adr-010) | Avoid developing two full pipelines before proving value. Device pose default only after benchmark; server fallback consented. Owner chose C on 24/12/2026. |
| ADR-011 | Proposed; limits part [approved for S002](#adr-023) on 18/12/2026 | Limits: 60s/100MB each, recommended 10–30s, 1 slot initially | Bound cost/RAM; tune by benchmarks, never imply 90-min support. Manual contact marker until ball tracking. Owner approved only the per-clip video limits for S002 (see ADR-023); the rest of ADR-011 stays Proposed. |
| ADR-012 | Proposed | Beta 18+, retention draft 30d cloud video/7d temp/30d backup | Minimize minor/privacy risk and storage. Need legal/owner review, explain user exports and deletion limits. |
| ADR-013 | Proposed | Performance and quality thresholds in ARCHITECTURE | Targets not measured; adjust after baseline and coach labels. Require sample size, abstention, evidence before enabling score. |
| ADR-014 | Proposed | Durable outbox, lease/fence, ledger; polling first | Prevent lost accepted jobs/duplicate charge and keep infrastructure simple. At-least-once means provider calls may repeat; monitor spend. |
| ADR-015 | Proposed | Android testing first, iOS same contract | Budget no Mac/GPU purchase; macOS/Xcode/cloud runner and signing needed for native iOS tests; no iOS release claim without real evidence. |
| ADR-016 | Proposed | Pricing, trial quota and refund policy config | No price approved; owner validates willingness-to-pay, cost/usable report, store policies. No hard-coded example prices. |
| ADR-017 | Proposed | Dark default + light, Inter, English-first + Vietnamese | Distinct sports identity, readable evidence-first UI. Validate contrast and user feedback. |
| ADR-018 | Proposed | Scale gates tied to SLO/queue/CPU/RAM/quota/cost | Start single host, scale stateless API/workers, extract services only with evidence; Rust/Go optional measured hotspot. |
| ADR-019 | Accepted | Debug-only Flutter Web UI Preview from S001 | Use `device_preview` plus an in-app dev toolbar for Brave and LAN iPhone review; simulate iPhone/Android/tablet, orientation, Light/Dark, English/Vietnamese, text scale and synthetic UI states. Hot Reload is required and verified on the pinned SDK. Keep preview/gallery out of production. Every UI SPEC supplies screenshots and preview instructions and waits for owner approval before DONE. |
| ADR-020 | Accepted, identity choice resolved by ADR-021 | Do not use Firebase | Owner explicitly rejected Firebase and initially left the identity choice open until S007. Keep a replaceable adapter and internal app user IDs. S001 uses a fake adapter only and does not provision a paid identity service. |
| ADR-021 | Accepted | ARTY manages email sign-in and sessions in FastAPI/PostgreSQL | [Owner decision](#adr-021) closes the open identity choice in ADR-020. Keep the Firebase exclusion, internal user IDs and S001 fake adapter. |
| ADR-022 | Accepted | [Reuse suitable libraries before considering custom Rust](#adr-022) | The owner chose to reserve Rust for demonstrated needs. No SPEC currently requires a Rust module. |
| ADR-023 | Accepted | [S002 video input is local-first: Android native probe through Pigeon, `image_picker` + `video_player` + `path_provider`, per-clip limits, self-assessed body visibility](#adr-023) | Owner decision 18/12/2026 (Prompt 4). Nothing is uploaded in S002; the versioned local manifest is the input of S003. |
| ADR-024 | Accepted (scope and direction); technical detail Proposed | [Core loop Analyze → Compare → Understand → Train → Retry → Improve: add S027 Training Session and S028 Drill Assessment & Retry to Phase 2; 26 → 28 SPEC; extension codes F51–F54](#adr-024) | Owner change request 18/12/2026 (Prompt 5). Extends ADR-002 without changing its 50 F + 6 B baseline or any SPEC code. Thresholds, quotas, pricing, retention and the drill catalog are NOT approved here. |
| ADR-025 | Accepted (behaviour); names are implementation detail | [S002 hardening: consent belongs to the pair of clips, a failed replacement keeps the old clip and blocks, one manifest check for writing and reading](#adr-025) | Owner authorisation 21/12/2026 (Prompt 08). Narrows ADR-023; manifest stays v1. |
| ADR-026 | Accepted (navigation behaviour); names are implementation detail | [Persistent five-tab shell with full-screen feature routes; Analyze landing is the entry to the two-clip flow](#adr-026) | Owner authorisation 22/12/2026 (Prompt 09). Unknown stays unknown: no account, score or session is invented. SPEC statuses unchanged. |
| ADR-027 | Accepted (behaviour) | [On the web the browser's Back follows real browser history; ADR-026's return to Analyze covers the app's Back and Android System Back](#adr-027) | Owner approval 23/12/2026 (Prompt 11). Clarifies ADR-026; no code change. |
| ADR-028 | Accepted for the experiment only | [libyuv in the Android pose spike for YUV→ARGB](#adr-028) | Owner authorisation 24/12/2026 (Prompt 12). Not approved for the app. |
| ADR-029 | Accepted (development only) | [Standalone Dart motion engine before real-device results](#adr-029) | Owner approval 24/12/2026 (Prompt 13). Not connected to UI, pipeline or release; ADR-010 release conditions unchanged. |
| ADR-030 | Proposed | [Evidence rules before a number is shown (`arty.reliability` v0)](#adr-030) | Per-phase values differ by tens of degrees between converters and models; needs coach/owner approval. |
| ADR-031 | Proposed; steps (a) and (b) approved in part | [The user points out who performs the action](#adr-031) | Owner approval 28/12/2026 (Prompt 16): labels, measuring tools and a stand-alone prototype. Step (c), the app's interface and contract, is not approved. Version 3 of the prototype followed nobody else on 442 drawn clips, also when two people dress alike (30/12/2026); on real video with several people it is not evaluated. |
| ADR-032 | Option B chosen; not implemented, not verified | [Operating-system isolation for real people's data](#adr-032) | What the repository can do stops mistakes, not a program that runs as the same Windows user. Owner chose a separate Windows account on 28/12/2026, to be set up when the pilot starts. |
| ADR-033 | Applied to the trial; not approved for release | [The pose trial inside the app, behind two flags](#adr-033) | Native decodes and runs the model, Dart follows the person. Off by default; a release build with the flag stops with an error. |
| ADR-034 | Proposed; applied to the trial | [The kicking leg and the contact are judged by the movement (`arty.pose_motion` v2)](#adr-034) | W36 and W37: the dominant foot decided which leg was measured, and a mark without a kick still gave angles. |

## ADR-004 — MVP backend review

15/12/2026 · Existing owner-approved V3 decision retained for S001–S015. The priority is a short path to a working two-clip comparison and useful diagnostics. No workload has been benchmarked yet.

| API option | What it catches early | Cost for ARTY with Flutter/Dart and the Python video worker |
|---|---|---|
| Python + FastAPI | Pyright strict checks annotated code. Pydantic validates incoming data at runtime. | One Python project shares schemas and domain logic between separate API and worker processes. Type checks must run in CI. |
| TypeScript | Static checks on typed API code | Adds a runtime and a second backend build. Dart and the Python worker still need compatible contracts. |
| Rust | Compiler checks types, ownership and borrowing | Adds a Rust build and a boundary with the Python worker. Video timing and model quality still require evidence from clips. |

Use OpenAPI for the mobile contract and correlate failures across API and worker as described in [ARCHITECTURE](ARCHITECTURE.md). Revisit the affected component only when profiling identifies a persistent bottleneck or recurring defects justify the integration cost. Keep the existing implementation available until a replacement proves contract parity and a measurable benefit.

## ADR-021

**Accepted · 15/12/2026 · S007, S013.** The owner selected ARTY-managed authentication in FastAPI/PostgreSQL, including email verification, account recovery and session revocation. This supersedes only the pending identity selection in ADR-020. Firebase remains excluded. S001 uses a fake adapter.

ARTY will handle email sign-in in the FastAPI auth module and store accounts and revocable sessions in PostgreSQL. A managed identity service could reduce account recovery work but would add a provider and its terms. Self-hosting puts email delivery, abuse prevention, recovery and security maintenance on ARTY.

Use a maintained [Argon2id library](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html), random opaque [session tokens](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html) stored as hashes server-side, expiry, rotation and revocation. Keep the mobile token in secure storage. Use separate expiring, single-use tokens for email verification and [password reset](https://cheatsheetseries.owasp.org/cheatsheets/Forgot_Password_Cheat_Sheet.html). Rate-limit sign-in and recovery and avoid revealing whether an email is registered.

Before release, demonstrate session revocation on logout, reset and account deletion. Reconsider a managed service if secure recovery or operational support becomes a launch constraint. Preserve internal user IDs and the adapter so changing the sign-in method keeps ownership intact. No email service has been provisioned.

## ADR-022

**Accepted · 15/12/2026 · Owner direction for motion processing.** Use an existing library when it meets the requirement. Reserve custom Rust for a specific gap that justifies its cost. This decision complements ADR-004, ADR-005 and ADR-007. It leaves the device versus server choice in ADR-010 open.

The team considered building a shared Rust library immediately, deploying a separate compute service, or isolating calculations behind versioned inputs and outputs. The last option preserves the ability to replace one calculation while the product and algorithms evolve. It avoids maintaining additional builds for Python, Android and iOS before a need is established. There are no ARTY benchmarks yet.

Revisit when the current implementation misses a user or resource target and measurements isolate the cause in ARTY's own computation. Document which existing alternatives were evaluated and why they fall short. Follow the [measurement and replacement plan](ARCHITECTURE.md#rust) for any proposal. Retain the reference implementation for comparison and rollback. Adopting a new language or extracting a service requires its own decision under the existing project rules.

## ADR-023

**Accepted · 18/12/2026 · Owner approval: Prompt 4 (SPEC-002 implementation). Related SPEC: S002 (consumed by S003; upload stays in S008, jobs in S009).** Partly approves ADR-011: only the video limits for S002. It does not approve the rest of ADR-011, ADR-010, ADR-012 or ADR-013.

**Context.** S002 needs two local clips, rights/consent, quality checks and a ready/rejected manifest. The [S001 readiness audit](../tests/evidence/SPEC-001/runtime-audit/spec-002-readiness.md) proved PyAV can read the fixture set in the worker image, and that the Android debug shell runs on the API 37 emulator. It did not prove a device picker, on-device probe, rotation display or thumbnail. ARCHITECTURE §4 says the PoC can be fully local.

**Options considered.** (1) Send each clip to the backend/worker to probe it: needs upload (S008) and jobs (S009), fails offline, puts personal video on a server before any consent for that. (2) Probe on the device through the plugin `video_player` only: gives duration and size but not container, codec, frame rate, 10-bit or decoder support, and cannot cut a thumbnail. (3) Probe on the device with the platform media APIs behind a small port, with `video_player` as the cross-platform fallback.

**Decision (option 3).**
- Flow: pick local video → rights/consent → local media adapter (size, container/track probe, duration, decode capability, rotation, thumbnail, optional brightness sample) → versioned local manifest → `ready`/`rejected` → S003. No Docker, backend, network or account is needed.
- Limits, per clip and independent: 60 000 ms and 100 000 000 bytes maximum, both inclusive; 10–30 s recommended (advice only, never a rejection); two clips (personal, reference); skill `shooting_basic`. One typed config (`VideoInputLimits`), changeable in one place.
- Dependencies (approved by the Owner, resolved on Flutter 3.50.3 / Dart 3.14.3 with `pub add --dry-run` before use): `image_picker` (system picker, no camera), `video_player` (preview and fallback probe), `path_provider` (ARTY-owned temp directory), and `pigeon` as a dev dependency for the typed native bridge. Not added: `file_picker`, `permission_handler`, `video_thumbnail`, `ffmpeg_kit`, any on-device AI library.
- Native: Android Kotlin (`MediaMetadataRetriever`, `MediaExtractor`, `MediaCodecList`) behind Pigeon in `frontend/lib/platform/`. Only paths and small typed values cross the bridge, never frames or Base64. The thumbnail is a small JPEG file in an ARTY-owned directory. Other platforms use the `video_player` fallback with fewer fields (unknown stays `null`). **iOS native (AVFoundation) is not written or run in S002**: there is no macOS/Xcode here, and unverified native code would be a claim without evidence. Recorded as `NOT RUN`.
- Permissions: none added. No camera, microphone, storage or media-library permission; the system picker returns the chosen file. Camera capture, URL import, YouTube and a cloud library are out of S002.
- Consent: picking, previewing and header/metadata probing need no consent. Frame-content analysis (brightness sampling) runs only after the user grants processing consent, and is cancelled and discarded when consent is withdrawn. A reference clip needs a rights acknowledgement before its picker opens. Nothing is pre-checked. Consent in S002 covers local processing only; it grants nothing for cloud or AI providers in later SPECs.
- Body visibility (F11, S002-T03): S002 does not run pose. The user answers guided questions (one person, whole body visible and not blocked, enough light, similar angle). Answers are stored as `user_reported`, brightness as `measured`, anything else `unknown`; never shown as AI output. An answer other than "yes" to *one person* or *whole body* keeps the session from `ready` and shows what to fix. The Owner accepted this self-assessment as the acceptance route for the missing-full-body branch of S002-T03 in this PoC; the original T03 text is unchanged. Landmark-based detection belongs to S003.
- Manifest: `schema_version` 1, milliseconds/bytes/degrees, UTC ISO-8601, opaque ids, no file name, path, URI or media content. Local file handles stay in a runtime-only resolver so S003 can open the clip in the same session. No persistence beyond the session (drafts need their own decision).
- Not changed: ADR-010 (pose pipeline choice) stays Proposed and belongs to S003.

**Consequences.** Offline, private by default and fast to test, at the price of two probe implementations (native Android, fallback elsewhere) whose fields differ; the manifest records the source of each metadata set. Decode support on the emulator does not predict a phone: the codec matrix names the platform for every result. A clip that decodes on the device may still be rejected by a stricter worker probe at S008.

**Validation / rollback.** Boundary tests at 0, 60 000/60 001 ms and 99 999 999/100 000 000/100 000 001 bytes, the fixture matrix, the Android emulator run and the release smoke are in [the S002 report](../tests/evidence/SPEC-002/README.md). Rollback: remove `lib/features/video_input/`, `lib/platform/`, the three runtime dependencies and `pigeon`; nothing else depends on them.

**Trigger to revisit.** Real-device results show the Android probe disagrees with the worker probe, S003 needs frames in Dart (it must not), or the Owner changes the limits.

**Supersedes.** Nothing; narrows ADR-011 for S002 only.

## ADR-024

**Accepted (product scope and direction only) · 18/12/2026 · Owner approval: Prompt 5 (change request in Phase B). Related SPEC: S027, S028 (new), S002–S015, S017–S019, S021, S022, S024–S026 (touched).** Extends ADR-002. The technical detail below is a **proposal** until each SPEC is accepted; no part of it is implemented.

**Context.** The baseline roadmap (50 F + 6 B, S001–S026, five phases) ends the MVP at "report plus history". The Owner's reference screens and product direction make the loop the product: **Analyze → Compare → Understand → Train → Retry → Improve**. A user compares a personal clip with a reference clip they may use, understands strengths and weaknesses with evidence, then performs a concrete practice session, submits a clip per drill, gets an assessment and retries.

**Problem with the old roadmap.** Training exists only as S021 (Phase 4, long-term personal plan) and S024 (Phase 5, challenges). Between "usable report" (S005/S011) and "adaptive plan" (S021) there is no owner for one concrete session, for submitting an attempt, for retrying, or for the final before/after check. Putting them inside S021 would make the MVP depend on S019/S020 (player insights, skill classification), which are Phase 3–4 and need data and rubrics that do not exist yet. Without an owner the loop would either be missing from the MVP or be built twice.

**Options considered.** (1) Leave training in S021 only: MVP has no loop; rejected by the Owner. (2) Move S021 into Phase 2: drags S019/S020 and unvalidated rubrics into the MVP; rejected. (3) Fold sessions and attempts into S011/S012: those SPEC own scoring and history, not a stateful session, and would lose a clear owner for idempotency and deletion; rejected. (4) **Two new SPEC in Phase 2, S027 (one concrete session) and S028 (attempt assessment, retry, final challenge), leaving S021 as the long-term plan.** Chosen.

**Decision (Owner approved).**
- 26 → **28 SPEC**. The five phases and every code S001–S026 are unchanged. S027 and S028 join **Phase 2 (MVP)** and are implemented in the order S012 → S027 → S028 → S013.
- Training becomes a main function; Compare is part of the Analyze flow; S021 keeps the long-term plan (weekly goals, plan adjustment across sessions) in Phase 4 and inherits session and attempt data.
- Three analysis modes are the product direction: **Compare with Idol** (the S002–S006 proof of concept), **Analyze My Technique** (single clip against a coach-validated rubric; off until data, rules and acceptance exist; after the PoC) and **Compare with Myself** (earlier clips and sessions, compatible metrics only; S012, later S019). S002 stays the two-clip PoC.
- Four kinds of number are kept apart (see the table below). The similarity to a famous player is never a skill level. An LLM never creates a number. No fixed 80/100 or 85/100 threshold is adopted; those figures in the Owner's reference images are illustrations.
- UI direction follows the Owner's reference screens (dark-first with light, lime accent, five tabs Home / Analyze / Training / Progress / Profile) as recorded in [DESIGN](DESIGN.md).

**Extension codes (mapping table).** The 50 F + 6 B of the original PDF are unchanged. Four new function codes take the next free numbers; they are an extension, not a rewrite of the baseline:

| Code | Function | Owner SPEC | Phase | Note |
|---|---|---|---:|---|
| F51 | Training session from an analysis (propose, order, start, pause, resume, summarise) | S027 | 2 | Distinct from F36–F38 (long-term plan, S021) |
| F52 | Submit and assess a drill attempt | S028 | 2 | Rubric per drill; null and reason when evidence is missing |
| F53 | Retry and compatible comparison with the previous attempt | S028 | 2 | Only compatible versions are compared |
| F54 | Final Challenge (before/after on the full movement) | S028 | 2 | No invented progress when data is missing |

The modes above add no code: Compare with Idol is F27/F28/F31 (S004, S006), Analyze My Technique is F21 (S011) behind its release gate, and Compare with Myself is F42/F43 (S012). Total after this change: **54 F + 6 B = 60 codes** (50 + 4 F; 6 B unchanged); Phase 2 goes from 15 F + 3 B to 19 F + 3 B. Enablers (S001, S008, S009, S015, S026) are still not counted.

**Four kinds of number (all `null` + a reason when their conditions are not met).**

| | Skill Score | Similarity Score | Progress | Drill Score |
|---|---|---|---|---|
| Meaning | Technique quality against a coach rubric | How close to a reference, per comparable criterion | Change of the user's own values over time | Result of one drill against that drill's rubric |
| Source | Metrics and findings from S003–S005 | Aligned metrics of two clips (S004, later S017) | Compatible metric series (S012) | The attempt's measured metrics (S028) |
| Method | Rubric approved by a coach (S011) | Versioned per-criterion formula | Difference of compatible values or scores | Drill rubric version |
| Unit | Rubric unit; not necessarily 0–100 | Per criterion, bounded only when the formula is validated | Metric unit, or points when scores are comparable | Rubric unit; `insufficient_data` is a valid result |
| Version | Rubric version | Formula version | Both source versions | Drill rubric version |
| Coverage / limit | Pose and phase coverage | Same, plus angle and skill match | Sample count and gaps | Same as Skill Score for the drill |
| Cannot assess when | Rubric not approved or coverage too low | Different angle, skill or version | Fewer than two compatible points | Rubric not approved, clip rejected, coverage too low |
| Verified by | Coach-labelled holdout | Synthetic and consented fixtures | Golden series with known differences | Per-drill fixtures and coach review |

**Dependencies (direct, acyclic).** S027 depends on S005, S007, S009, S011, S012 and must not depend on S019–S022. S028 depends on S002, S004, S005, S008, S009, S010, S011, S012, S027. S012 gains no dependency: it defines the history contract that S027/S028 write into. S013 now also depends on S027 and S028 (deletion and retention of the new data); S014 also depends on S028 (it distinguishes a new attempt from a technical retry); S015 also depends on S027 and S028 (training release gate); S021 also depends on S027 and S028 (it grows the long-term plan from their data). The full table is in [INDEX](specs/INDEX.md).

**Impact.**
- Data: new entities `training_sessions`, `session_drills`, `drill_attempts` and a drill catalog reference; no raw video in the database; objects follow [S008](specs/SPEC-008-DIRECT-UPLOAD.md) and [S013](specs/SPEC-013-PRIVACY-DELETION.md).
- Privacy: an attempt clip is the user's own video, private by default; a reference is reused by ID, not re-uploaded; the reference stays subject to its licence and consent (S018). Deletion must cover sessions, attempts, derived results and cached shares.
- Cost: every attempt is an analysis job. **No quota, price or free-attempt count is approved here**; S014 decides. A technical retry of the same attempt must not bill twice.
- Compatibility: additive only. No existing endpoint, schema or SPEC code changes. S002's manifest v1 is unchanged.

**Consequences.** Phase 2 grows by two SPEC and the MVP gate (S015) must pass training and drill assessment. The drill catalog and every drill rubric need a coach before any drill ships; until then S027 offers no drill and S028 returns `insufficient_data`. Training content is never a medical recommendation.

**Not approved by this ADR (stays Proposed or open).** Coach-validated thresholds and rubrics; the drill catalog and its sources; quotas, pricing, trial and refund for attempts; retention periods for sessions and attempts; the pose-pipeline choice (ADR-010); any model change. ADR-010 to ADR-018 keep their status.

**Release gate.** S015 must show, with evidence: a session built from a real analysis, a drill attempt assessed or honestly `insufficient_data`, a technical retry that is not billed twice, deletion that removes sessions, attempts and derived data, and a Final Challenge that does not invent progress.

**Trigger to revisit.** No coach is available to approve a drill rubric; attempt cost per user breaks the budget; users abandon the loop at the attempt step; or Owner direction changes.

**Rollback.** S027 and S028 are PLANNED and unimplemented: revert the documents (this ADR, the two SPEC files, the INDEX/STATUS/PRD rows and the dependency additions listed in the handoff row). If implemented later: feature-flag both off, keep stored data readable, remove the Training and Drill UI, and leave S021 untouched.

**Relation to existing ADRs.** Extends ADR-002 (scope and phases) with two SPEC and four codes; relies on ADR-007/ADR-009 (measure, then explain; unknown is not zero), ADR-021 (auth and owner IDs; no Firebase), ADR-017 (visual direction) and ADR-023 (S002 limits). Does not supersede anything.

## ADR-025

**Accepted · 21/12/2026 · Owner authorisation: Prompt 08 (SPEC-002 final hardening). Related SPEC: S002 (consumed by S003).** The Owner approved the behaviour below; the enum and field names are implementation choices inside it. SPEC-002 stays `IN_REVIEW`.

**Context.** The Codex audit of commit `5514204` found that a replacement that could not be read removed the usable clip, that processing consent survived a change of clips and measured the new video without being asked, that the manifest reader trusted derived fields (flags, brightness, display size, ids) and that "Not sure" about lighting was written as "not enough light". The findings were reproduced by tests that fail on that commit ([log](../tests/evidence/SPEC-002/logs/prompt08-red-domain-controller.txt)).

**Options considered.** For consent: (1) keep one consent for the session and show a notice; (2) withdraw it whenever either clip changes. (1) processes a video the user was never asked about. For a failed replacement: (1) drop the old clip; (2) keep it and continue silently; (3) keep it, say so, and prepare nothing until the user retries or keeps it. For the manifest: (1) a new `schema_version`; (2) stricter reading of v1. No v1 manifest has ever been persisted or uploaded, so there is nothing to migrate.

**Decision.**
- Processing consent belongs to the two clips on screen. Adding, removing or replacing a clip withdraws it, cancels and erases brightness values and withdraws the manifest. A cancelled or failed pick changes neither the pair nor the consent. Nothing is measured before both the rights of the clip and the consent are given.
- Option (3) for a failed replacement. A new file that is read and breaks a limit does replace the old clip and is shown as rejected.
- A pick recovered after Android killed the app has no assumed role and no assumed rights; no manifest exists until the user says which video it is and confirms the rights.
- One domain function derives quality flags from the facts; the writer and the reader use it with the same limits. The reader refuses ids that are not opaque or not distinct, flags that the facts do not give (code, severity or source), brightness without a method, out of range, without consent or on a rejected clip, and a display size that does not follow from size and rotation.
- Verdicts are recomputed from metadata with the limits in use; the verdict stored at admission is not reused.
- `low_light_unsure_reported` is a new flag code for "Not sure" about lighting. It is advice only and never blocks. Manifest `schema_version` stays 1.

**Consequences.** The user gives consent again after any change of video. A v1 reader older than this change does not know the new code; none exists outside the app itself. The camera-angle answer is still not stored, so a reader can check the shape of the angle flag but not that the answer was given. Looser limits do not restore the file of a clip rejected at admission.

**Validation / rollback.** `frontend/test/video_input/prompt08_*_test.dart` and [the S002 report](../tests/evidence/SPEC-002/README.md). Rollback: revert the Prompt 08 commits; no stored data depends on them.

**Trigger to revisit.** S003 persists or uploads a manifest (then a version bump and an explicit compatibility rule are required), or cloud consent is introduced (a separate consent, not this one).

**Supersedes.** Nothing; narrows the consent and manifest clauses of ADR-023.

## ADR-026

**Accepted · 22/12/2026 · Owner authorisation: Prompt 09 (navigation architecture and the five main screens). Related: S001 (app shell), S002 (entry and Back), later S007, S012, S027, S028.** The Owner approved the behaviour below. Widget, provider and file names are implementation choices. No SPEC changes status.

**Context.** Home was the only screen with a bottom bar: Training and Profile opened "not available" sheets, Analyze pushed the two-clip flow directly, and there was no place for further destinations without copying the bar. The status bar icons followed the phone theme, so they were black over the dark Home of a phone in Light mode.

**Options considered.** (1) Copy the bar into each screen with a global selected index: two sources of truth for the current tab. (2) One Scaffold with an `IndexedStack` beside the router: addresses, deep links and browser history would not describe the tab. (3) A new navigation package: a dependency for something go_router already does. (4) go_router `StatefulShellRoute.indexedStack`, with feature screens as routes on the root navigator.

**Decision.** Option (4).
- Five branches: `/`, `/analyze`, `/training`, `/progress`, `/profile`. The router alone decides which tab is current; tapping the active tab only sends a "scroll to top" event.
- Feature screens cover the shell and its bar. `/analysis/new` keeps its address and is opened from the `Compare with Idol` card of the Analyze tab. Back from its first step returns to the screen that opened it, or to Analyze when the address was opened directly. Android Back at a tab root other than Home goes to Home; at Home the system leaves the app.
- While a sheet or a feature screen is on top, the tabs do not animate.
- Training, Progress and Profile are foundation screens: production shows an honest empty or guest state; sample data exists only when the debug preview is enabled.
- The status and navigation bar icons are set per screen from the background actually behind them.

**Consequences.** Each tab keeps its screen and scroll position while the app runs; no tab keeps a video, a player or a session: those live inside the flow route and are released when it is popped. Deep links now include the four new paths. No new dependency, no backend or stored-data change. Home looks the same apart from its bar now belonging to the shell.

**Validation / rollback.** `frontend/test/navigation_test.dart`, `responsive_tabs_test.dart`, `system_overlay_test.dart`, `analyze_card_test.dart`, browser and emulator runs in [the S002 report](../tests/evidence/SPEC-002/README.md#prompt-09--core-fixes--navigation-foundation). Rollback: revert the Prompt 09 shell commits; nothing stored depends on them.

**Trigger to revisit.** A detail screen that must live inside a tab (a nested stack), or deep links to single results (S012, S027).

**Supersedes.** Nothing; ADR-023, ADR-024 and ADR-025 stand.

## ADR-027

**Accepted · 23/12/2026 · Owner approval: Prompt 11 ("Browser Back như em đề xuất"), of the proposal made after the Codex Astra audit. Related: S002; clarifies the Back clause of [ADR-026](#adr-026), which is not rewritten.**

**Context.** ADR-026 says Back from the flow's first step returns to the screen that opened it, or to Analyze when `/analysis/new` was opened directly. A web page has two Backs: the app's own arrow and the browser's button, which follows the browser history. A directly opened URL has no earlier app entry there. Prompt 10 asked the Owner which behaviour is wanted.

**Options considered.** (1) The browser's Back follows the real history. (2) The app pushes a synthetic history entry so that the browser's Back also lands on Analyze: it traps the user, changes what Back means on the web and complicates Forward and reload.

**Decision.** Option (1):
1. From Analyze → `Compare with Idol`, leaving the flow returns to Analyze.
2. Back steps Confirm → Review → Add videos → Analyze.
3. Opened directly (`/analysis/new` or `/#/analysis/new`), the app bar arrow always has a safe way to Analyze.
4. Android System Back on a direct entry returns to Analyze (as ADR-026 says).
5. The browser's Back on a directly opened URL follows the browser's real history.
6. If there is an earlier page, the user may go back to it.
7. If there is no earlier entry, the browser's Back doing nothing is acceptable.
8. The app never adds a fake history entry to keep the user.
9. The browser's Forward does not revive a closed video session.
10. A reload does not restore lost videos or consent.

**Consequences.** The app's arrow and the browser's button differ only on a direct entry. No code change: this is the behaviour Prompt 10 shipped.

**Validation / rollback.** The `history` part of `tests/e2e/prompt09_capture.js`, run by `tests/e2e/prompt09_run.py` (cases CASE01–CASE12 with CASE03b for the direct entry without an earlier page); results in [the S002 report](../tests/evidence/SPEC-002/README.md#prompt-11). Rollback: none needed.

**Trigger to revisit.** ARTY becomes an installed web app (PWA) without browser controls, or a detail screen needs a nested web history.

**Supersedes.** Nothing.

## ADR-010

**Accepted: phương án C (kiến trúc) · 24/12/2026 · Owner chọn tại Prompt 12; điều kiện phát hành còn mở. Đề xuất ngày 23/12/2026 bên dưới giữ nguyên làm lịch sử; [quyết định](#quyết-định-của-owner-24122026-prompt-12) ở cuối mục. Related: S003, S006, S027, S028.**

**Context.** Baseline: Python reference trước, spike native parity trong phase 1; pose trên máy chỉ thành mặc định sau benchmark, server fallback phải có consent. S003 đã dựng cả hai với cùng model MediaPipe Pose Landmarker 1.4.0 (Lite, Full). Phần góc và giai đoạn đều do engine Python của ARTY tính.

**Đã đo** ([báo cáo S003](../tests/evidence/SPEC-003/README.md), laptop và emulator, không phải điện thoại):
- Cả hai chạy inference thật. PTS và kích thước dựng thẳng trùng ở mọi cặp clip×model; lệch khớp trung vị khoảng 1% chiều dài thân; lệch góc trung vị 0,2–2,0° trên clip một người thấy toàn thân.
- ms/frame khi đã nóng (`num_poses=2`): emulator Lite 31–38, Full 35–41; Python trong Docker Lite khoảng 27, Full khoảng 33. Clip 60 s: emulator khoảng 116–120 s, Python khoảng 56–67 s. Ở spike Android, giải mã và chuyển màu tự viết chiếm gần một nửa thời gian và chưa tối ưu.
- Spike Android không giải mã được HEVC 10-bit trên emulator (trả `decode_failed`); Python/FFmpeg đọc được. iPhone quay HDR tạo HEVC 10-bit.
- MediaPipe có bộ ghi số liệu sử dụng gửi về Google. Trên Android không bỏ được thư viện gửi: bỏ thì inference lỗi.
- Chưa đo thiết bị thật, nhiệt, pin, iOS.

**Options.**

| Tiêu chí | A. Python trên server trước | B. Android native-first | C. Hybrid, ưu tiên trên máy |
|---|---|---|---|
| Video rời máy | Có (cần upload S008, consent) | Không | Không mặc định; server chỉ khi người dùng đồng ý |
| Offline | Không | Có | Có |
| Định dạng video | Rộng (FFmpeg) | Theo codec của máy | Rộng nếu thêm fallback |
| Bảo trì | Một pipeline | Engine chuyển động phải viết cho client | Engine Dart cho app, kiểm bằng kết quả chuẩn của Python |
| Chi phí | Compute server | Không | Thấp, chỉ khi dùng fallback |
| Telemetry MediaPipe | Worker chặn mạng được (đã chạy với `--network none`) | Phải xử lý trước phát hành | Như B |

**Khuyến nghị: C.** Pose chạy trên máy bằng MediaPipe Tasks (Android trước, iOS sau). Engine chuyển động viết bằng Dart trong app và kiểm parity với bản Python qua hợp đồng `arty.pose_motion` v1. Python giữ làm bản tham chiếu, dùng đánh giá và làm fallback server về sau khi có consent. Lý do: video không rời máy (đúng AGENTS §4), chưa cần hạ tầng upload để có giá trị, và parity đã đo gần trùng.

**Điều kiện trước khi chấp nhận.** (1) Benchmark trên điện thoại Android thật tầm trung với clip 60 s và hai clip, gồm nhiệt và pin. (2) Chọn cách xử lý telemetry: công bố trong chính sách quyền riêng tư; hoặc chặn tên miền gửi bằng Android Network Security Config (chưa kiểm chứng); hoặc chạy LiteRT trực tiếp thay MediaPipe Tasks (tốn công hơn). (3) Đọc được HEVC 10-bit hoặc báo rõ cho người dùng. (4) Có video được cấp phép kèm nhãn để đo độ chính xác.

**Owner cần quyết.** Chọn A, B hoặc C; chấp nhận hay giảm thiểu telemetry; thời điểm đo trên thiết bị thật.

**Validation / rollback.** Parity đo bằng `app.tools.pose_parity`. Đổi phương án trước khi tích hợp không tốn chi phí chuyển đổi vì app chưa dùng pipeline nào.

**Trigger to revisit.** Thiết bị thật không đạt ngưỡng Owner chọn; MediaPipe đổi cách thu số liệu; có tính năng không chạy được trên máy.

**Supersedes.** Nothing.

### Quyết định của Owner (24/12/2026, Prompt 12)

Owner chọn **C: hybrid, ưu tiên trên máy**. Được duyệt: giao diện Flutter/Dart; Kotlin native cho media Android (Swift sau cho iOS); MediaPipe Pose Landmarker; thư viện native có sẵn (libyuv thử trong spike, [ADR-028](#adr-028)); engine chuyển động Dart khi phù hợp, kiểm parity với Python; Python/PyAV/NumPy làm bản tham chiếu; FastAPI/PostgreSQL/Redis/Celery giữ nguyên. Video người dùng mặc định xử lý trên máy, không tự tải lên. Xử lý trên server chỉ là fallback tương lai, cần consent, quota và SPEC riêng; Prompt 12 không triển khai. Không Rust trong Prompt 12; [ADR-022](#adr-022) giữ nguyên.

**Chưa duyệt:** sẵn sàng production, gửi telemetry, model mặc định (Lite hay Full), độ chính xác AI.

**Điều kiện phát hành còn mở:** (1) đo trên điện thoại Android thật; (2) cách xử lý telemetry MediaPipe đã kiểm chứng ([báo cáo Prompt 12](../tests/evidence/SPEC-003/prompt12-report.md), mục E: bỏ đăng ký backend `CctBackendFactory` làm sự kiện bị từ chối trước khi lưu trên emulator; là phương án ứng viên, chưa áp vào app, chưa kiểm trên bản release có `INTERNET`; câu hỏi đồng ý của người dùng còn mở); (3) HEVC 10-bit đọc được hoặc báo rõ cho người dùng; (4) video được cấp phép kèm nhãn để đo độ chính xác; (5) **pose từng khung không ổn định**: cùng clip, cùng model, đầu vào chỉ lệch ±1 mức màu (Kotlin so libyuv) làm góc từng khung lệch tới hàng chục độ và có mốc giai đoạn đổi; trước khi hiện số cho người dùng cần quy tắc số mẫu tối thiểu hoặc độ bất định, do HLV/Owner duyệt.

**Validation.** Như trên, thêm parity Python/Kotlin/libyuv trong [prompt12-pose-parity.json](../tests/evidence/SPEC-003/benchmarks/prompt12-pose-parity.json).

### Cập nhật tại Prompt 13 (24/12/2026)

Quyết định không đổi; các điều kiện phát hành vẫn mở. Tiến thêm trong phạm vi spike ([báo cáo Prompt 13](../tests/evidence/SPEC-003/prompt13-report.md)):
- (2) Spike mặc định bỏ backend gửi số liệu (`-Party.spikeBackend=true` mới giữ): sự kiện mới bị từ chối trước khi lưu, không có job gửi; sự kiện lưu trước khi cài đè vẫn nằm lại. Chưa áp vào app, chưa bắt gói tin, chưa thử bản có `INTERNET`.
- (3) Spike từ chối luồng 10-bit bằng `decode_unsupported` và HDR bằng `unsupported_pixel_format` trước khi tạo bộ giải mã và model; HEVC 8-bit vẫn đọc. App chưa có đường này nên chưa có thông báo cho người dùng.
- (5) Đề xuất quy tắc bằng chứng ở [ADR-030](#adr-030); engine Dart theo [ADR-029](#adr-029).

### Cập nhật tại Prompt 17 (30/12/2026): bản được phép dùng mạng

- Đo trên emulator, APK có quyền `INTERNET`, mọi tên miền được trả về laptop ([bài thử](../tests/e2e/s003_usage_reports.py), [kết quả](../tests/evidence/SPEC-003/privacy/prompt17-usage-reports.json)).
- **Đối chứng, giữ backend như MediaPipe phát hành:** lưu 6 sự kiện, rồi gọi máy chủ nhận số liệu của Google (tên trong kết quả). Vậy app dùng MediaPipe nguyên bản **sẽ** gửi.
- **Bỏ đăng ký `CctBackendFactory`:** 0 byte mạng của gói, không yêu cầu nào, sự kiện mới bị từ chối (debug và release). Cài đè lên bản còn sự kiện chờ: chúng bị xóa, không gửi (`Unknown backend`).
- **Phép thử không cho biết:** iOS, điện thoại thật và bản Android khác; các tính năng MediaPipe khác; manifest đã trộn của app; nội dung một báo cáo; bản release cài đè lên sự kiện đang chờ.
- **Nghĩa vụ ngoài kỹ thuật:** [điều khoản của MediaPipe](https://developers.google.com/edge/mediapipe/legal/tos) giao cho người làm app việc thông báo và xin đồng ý về số liệu sử dụng khi luật yêu cầu. Điều khoản cũng nói thư viện có thể gọi Google để lấy bản sửa lỗi, model mới và thông tin tương thích. Owner cần đọc trang này trước khi phát hành.
- **Đề xuất cho app, chờ Owner cùng phần nối vào app:** (1) bỏ đăng ký backend trong manifest của app; (2) cổng release đọc manifest đã trộn, dừng khi còn mục của `CctBackendFactory` và liệt kê quyền `INTERNET`; (3) chạy lại phép thử trên bản release của app, trên điện thoại thật và mỗi lần nâng MediaPipe; (4) iOS có phép đo và quyết định riêng; (5) Owner quyết phần thông báo và đồng ý.

## ADR-028

**Accepted cho thử nghiệm · 24/12/2026 · Owner cho tích hợp libyuv thử nghiệm (Prompt 12). Chưa duyệt đưa vào app. Related: S003.**

**Context.** Spike Android đổi YUV 4:2:0 của bộ giải mã thành ARGB bằng vòng lặp Kotlin viết tay, chiếm khoảng 30% thời gian ở Prompt 11 (clip 12 s: 7,2 / 23,1 s). MediaPipe Tasks trên Android chỉ nhận Bitmap `ARGB_8888`, `android.media.Image` RGBA hoặc `ByteBuffer` ([tài liệu](https://developers.google.com/edge/mediapipe/solutions/prepare_data)), nên không bỏ được bước đổi màu.

**Options.** (1) Tối ưu vòng Kotlin (vẫn CPU, không SIMD). (2) libyuv: thư viện C++ có SIMD của dự án Chromium, AOSP dùng. (3) Đổi màu trên GPU (giải mã ra Surface → OpenGL → `ImageReader` RGBA): có thể nhanh hơn nhưng phức tạp hơn, chưa thử. (4) Rust: không (ADR-022, Prompt 12).

**Decision and scope.** Chọn (2), chỉ trong `frontend/android/pose_spike`:
- Nguồn `https://chromium.googlesource.com/libyuv/libyuv`, commit `1e2e3a35993609da1d89ac170b907719d555f4b3` (Chromium 158.0.8127.138 ghim trong DEPS; `LIBYUV_VERSION` 1974).
- `scripts/prepare_libyuv.py` lấy vào `third_party/libyuv/` (git-ignore) và kiểm commit, cây sạch, phiên bản, SHA-256 `d19aa17e5822261224eff264979d4e4558658fcb0b0139fb26bab1e2cb366f38` trên các file build đọc. Không commit mã bên thứ ba hay binary.
- Build bằng NDK 28.2, CMake 3.22.1, `-O3`, `LIBYUV_UNLIMITED_DATA` (như Android.bp của AOSP, để hệ số U→B của BT.601/709 không bị chặn ở 2,0), tắt JPEG; liên kết tĩnh vào `arty_yuv.so` (cầu JNI tối thiểu).
- `FrameConverter` chung cho bản Kotlin tham chiếu và libyuv. Trường hợp libyuv không làm được (crop lẻ, ảnh lẻ cỡ có xoay, bố cục chroma tổng quát khi xoay) quay về Kotlin, có đếm và ghi `converter_used`, không âm thầm.
- Phụ thuộc kèm (chỉ androidTest của spike): `androidx.media3:media3-container:1.9.2` (Apache-2.0, đúng bản `video_player` đang dùng) để đọc pixel aspect trong SPS; `MediaExtractor` chỉ báo hộp `pasp`.

**License.** BSD-3-Clause (`LICENSE`) và cấp quyền sáng chế (`PATENTS`). Nếu đưa vào app phải có trong thông báo giấy phép.

**Consequences.** Build spike cần NDK và một lần tải nguồn; build app và CI không đổi. Hai bộ đổi màu lệch nhau tối đa 1 mức, nhưng chênh đó đủ làm pose từng khung đổi (ADR-010): thay bộ đổi màu là thay đầu vào model, phải đo lại parity.

**Validation / rollback.** `PixelConversionTest`, `app.tools.frame_parity`, `scripts/spike_bench.py`, kiểm release APK không có thư viện; số đo trong [báo cáo Prompt 12](../tests/evidence/SPEC-003/prompt12-report.md). Rollback: xóa `src/main/cpp`, khối cmake trong `build.gradle.kts` và `prepare_libyuv.py`; bản Kotlin vẫn còn.

**Trigger to revisit.** Quyết định đưa pipeline vào app; đo trên điện thoại thật (đường NEON khác SIMD x86); libyuv có lỗ hổng hoặc cần bản mới.

**Supersedes.** Nothing.

## Superseded options
- V1 TypeScript-first Svelte/Hono/Bun web-first → mobile Flutter, FastAPI V3.
- V2 Go/Chi backend and intermediate Bun + Python split → single Python backend/worker codebase.
- Full microservices, Kubernetes, Kafka, paid GPU, sports data API, custom AI training not in MVP.

## Open decisions before launch
Exact versions/model IDs, email delivery and session lifetimes, dataset and coach availability, supported devices, store accounts/fees and release country, license/privacy/retention/minor policy, trial/price/refund, provider consent and commercial terms, SLO and spend budget. No external purchase or production deploy authorized by this file.

## ADR template
```md
# ADR-NNN — Title
Status: Proposed / Accepted / Rejected / Superseded
Date / Owner approval / Related SPEC:
Context and measured evidence:
Options considered:
Decision and scope:
Consequences, cost, security, compatibility:
Validation / rollback:
Trigger to revisit:
Supersedes:
```

## ADR-029

**Accepted (chỉ cho phát triển) · 24/12/2026 · Owner duyệt tại Prompt 13. Related: S003, S028, [ADR-010](#adr-010).**

**Context.** ADR-010 (phương án C) dự kiến engine chuyển động Dart khi phù hợp. Các điều kiện phát hành (điện thoại thật, telemetry, HEVC, video có nhãn, pose ổn định) chưa đạt và phép đo trên thiết bị thật đang hoãn.

**Decision and scope.** Xây engine Dart độc lập ngay (`frontend/lib/features/motion`), chỉ để phát triển và kiểm thử trên dữ liệu kiểm soát (tổng hợp, `PoseSequence` từ video có giấy phép). Không nối vào giao diện, pipeline hay bản phát hành; không điểm số; hợp đồng `arty.pose_motion` v1 giữ nguyên. Python là bản tham chiếu; parity theo `tests/contract/motion_cases.v1.json.gz` (S003-T01: góc lệch ≤ 0,1°, mọi trường khác trùng).

**Not approved.** Dùng trong production, hiện số cho người dùng, ngưỡng thể thao, model mặc định, bỏ điều kiện của ADR-010, Rust.

**Consequences.** Hai engine phải đổi cùng nhau: đổi phép đo ở Python thì tạo lại ca dùng chung và sửa Dart; CI chạy parity cả hai phía.

**Validation / rollback.** Test parity, hủy và kiến trúc (domain chỉ dùng `dart:math`, `dart:typed_data`; app không import engine); xóa `features/motion` là rollback, không có dữ liệu cần chuyển.

**Trigger to revisit.** Đo trên điện thoại thật; quyết định đưa pose vào app; đổi hợp đồng.

**Supersedes.** Nothing.

## ADR-030

**Proposed · 24/12/2026 · Prompt 13. Related: S003, S006, ADR-009, [ADR-010](#adr-010). Chờ HLV/Owner.**

**Context.** Cùng clip, cùng model, đầu vào lệch ±1 mức màu làm một giá trị theo pha lệch tới 53°; giữa các pipeline tới 77°. Coverage 2/2 không có nghĩa là đáng tin (gối phải Lite 107,7° so với Full 130,7°).

**Options.** (1) Hiện mọi giá trị đo được (engine hiện nay). (2) Quy tắc bằng chứng `arty.reliability` v0: ít nhất 3 khung, khoảng trống, gai một khung, rung, nhiều người, thời điểm lỗi, và đo lại khi xê dịch landmark 2% chiều dài thân; không đạt thì `unknown` kèm lý do. (3) Làm mượt landmark: đã thử bốn bộ lọc, giá trị giữa pipeline lệch hơn hoặc mất pha, đỉnh và pha bị trễ.

**Đề xuất.** (2) trước khi hiện số cho người dùng, ngưỡng do HLV/Owner duyệt trên video có nhãn. Chưa áp vào pipeline mặc định; hợp đồng v1 không đổi.

**Bản thử (Owner, 31/12/2026).** Màn hình kết quả của [ADR-033](#adr-033) dùng `arty.reliability` v0 với ngưỡng thử nghiệm: số không đạt thì ghi lý do thay cho số. Đây chưa phải ngưỡng HLV đã duyệt, nên ADR này vẫn Proposed.

**Consequences.** Trên pose thật đã lưu, khoảng một nửa giá trị thành `unknown`, chênh lệch lớn nhất giữa pipeline giảm từ 77° còn 11°. Giá trị giữ lại chưa chắc đúng.

**Trigger to revisit.** Có video có nhãn; đổi model hay bộ đổi màu; HLV đặt ngưỡng.

**Supersedes.** Nothing.

## ADR-031

**Proposed, được duyệt từng phần · 27/12/2026, cập nhật 29/12/2026 · Prompt 15C (P14-22) và Prompt 16. Related: S003, S004, S010, [ADR-010](#adr-010), [ADR-030](#adr-030), [ADR-032](#adr-032).**

**Owner duyệt ngày 28/12/2026 (Prompt 16, mục 0.2).** Đồng ý với định hướng phương án 3. ADR này **chưa** thành Accepted vì bước (c) chưa được duyệt.

| Phần | Trạng thái |
|---|---|
| (a) Nhãn người thực hiện và bộ đánh giá | **Được duyệt** |
| (b) Công cụ đo, quy trình, thử nghiệm độc lập | **Được duyệt** với dữ liệu tổng hợp hoặc dữ liệu có quyền mà dự án đã cho phép |
| (b) trên video người thật | Chưa: cần dữ liệu hợp lệ, sự đồng ý phù hợp và [quy trình bảo vệ dữ liệu](agents/data-privacy.md) được xác nhận |
| Prototype phương án 3, đứng riêng, ngoài app và pipeline | **Được duyệt** |
| Phương án 2 làm lớp kiểm tra hỗ trợ; hướng dẫn quay theo phương án 1 | **Được duyệt** |
| (c) Giao diện chọn người trong app và hợp đồng của app | **Được làm trong bản thử của SPEC-003**, sau cờ tắt sẵn (Owner, 31/12/2026, Prompt 18; cách nối: [ADR-033](#adr-033)). Chưa duyệt cho bản phát hành: còn cần đo trên video người thật có nhãn và có sự đồng ý, và Owner xem giao diện chạy thật |

**Context.** Khi có người khác to hơn trong hình, MediaPipe thường chỉ trả về một người, và đó có thể không phải người sút. Engine hiện chỉ biết "một người" hay "nhiều người", nên vẫn đưa ra số đo của người kia. Trên clip ghép (dữ liệu mô phỏng, từ ba cảnh có giấy phép), Lite bám người khác gần như suốt clip ở 11/56 clip; engine đưa ra số đo ở cả 11. Bản kiểm tra thử nghiệm `arty.subject_check` v0 chỉ chặn được 1: một dãy tư thế liền mạch không cho biết đó là ai ([số liệu](../tests/evidence/SPEC-003/subject/prompt15-subject.md)). Bộ dữ liệu cũng chưa có nhãn nào nói ai là người sút, nên chưa đo được tỷ lệ bám nhầm trên video thật.

**Options.**

1. Giữ như hiện nay và chỉ hướng dẫn cách quay. Rẻ nhất; người dùng không biết khi kết quả là của người khác.
2. Tự chặn bằng luật trên dãy tư thế (`arty.subject_check`). Bắt được đổi người, nhiều người, người quá nhỏ. Không bắt được trường hợp chính; ngưỡng chưa ai duyệt.
3. Người dùng chỉ ra người thực hiện: chạm vào người đó, hoặc xác nhận khung bao quanh, ở một khung hình. Engine bám theo và trả `unknown` khi mất dấu. Cần thêm một bước trong giao diện, thêm trường tùy chọn vào hợp đồng, và chạy nhận dạng trên vùng cắt quanh người đó.
4. Tự chọn người theo bóng hoặc theo chuyển động. Cần model phát hiện bóng và người, thêm giấy phép, dung lượng và số đo riêng; vẫn có thể đoán sai mà không biết.

Không phương án nào dùng nhận dạng khuôn mặt hay xác định danh tính.

**Đề xuất.** (3) cho sản phẩm, kèm phần đã chạy được của (2) để cảnh báo sớm và (1) làm lời nhắc khi quay ([nội dung đề xuất](../tests/evidence/SPEC-003/subject/recording-guidance.md)). Làm theo thứ tự, mỗi bước cần Owner duyệt riêng:

- **a. Nhãn.** Bộ dữ liệu thêm trường tùy chọn cho mỗi clip: vùng của người thực hiện ở vài khung có thời điểm, do người gán đánh dấu, kèm độ bất định. `evaluate` khi đó đo được tỷ lệ bám đúng người, bám nhầm nhưng vẫn nhận, và số lần đổi người.
- **b. Đo.** Dùng nhãn (a) trên video thật quay xa, có người khác, để biết (2) và (3) giảm được bao nhiêu. Tiêu chí viết trước.
- **c. Giao diện và hợp đồng.** Chỉ làm khi (b) cho thấy đáng làm. Bước chọn người là thay đổi giao diện, cần SPEC và duyệt UI.

**Consequences.** (a) là thay đổi hợp đồng `arty.evaluation_dataset`: lên phiên bản 3 hoặc thêm trường tùy chọn, các file cũ vẫn đọc được. Người gán nhãn thêm một việc cho mỗi clip. Trước khi có (c), sản phẩm không được nói đã chọn đúng người. App và pipeline mặc định chưa dùng gì của ADR này.

**Cập nhật 28/12/2026, Prompt 16B (phần a).** ADR vẫn là `Proposed`: phần (c) và phần (b) trên người thật chưa được duyệt.

- **Hợp đồng lên phiên bản 3**, không phải thêm trường vào phiên bản 2. Hợp đồng từ chối mọi trường lạ, nên thêm trường vào phiên bản 2 sẽ làm bản đọc cũ báo lỗi ở một file vẫn tự nhận là phiên bản 2. Công cụ ghi 3, đọc 2 và 3; file cũ không bị sửa hay thêm nhãn; phiên bản 1 vẫn bị từ chối.
- Người thực hiện trong mã là `performer`, vì `annotation.subject` đã có nghĩa khác. Không lưu tên hay danh tính.
- Phép so tư thế với khung người (`arty.performer_match` v1) là **thử nghiệm**; các giới hạn của nó chọn trên hình vẽ, không phải ngưỡng sản phẩm.
- [Hợp đồng và định nghĩa chỉ số](../tests/evidence/SPEC-003/subject/prompt16-performer-contract.md), viết trước khi có mã. Chưa có nhãn nào trên người thật: bám đúng người vẫn `NOT EVALUATED`.
- **Ghi chú cho Context ở trên:** số liệu viết lúc `arty.subject_check` còn v0. Bản hiện hành là v1; đếm lại trên cùng các tư thế đã lưu thì các tỷ lệ và kết luận giữ nguyên ([đếm lại](../tests/evidence/SPEC-003/subject/prompt16-baseline.md)).

**Cập nhật 29/12/2026, Prompt 16C (prototype của phần b).** ADR vẫn là `Proposed`; phần (c) chưa được duyệt.

- **Prototype phương án 3** (`backend/app/tools/subject_select.py`) là thư viện đứng riêng, không có dòng lệnh, không gắn vào app hay pipeline mặc định. Người dùng chỉ một điểm hoặc một khung; vẫn dùng model MediaPipe hiện có.
- **Kết quả trên clip vẽ và clip ghép từ ba cảnh có giấy phép:** nhầm người mà vẫn đưa số giảm từ 49 xuống 0 trên 152 clip Prompt 15, và từ 23 xuống 0 trên 64 clip mới; clip đúng người được đưa số tăng từ 4 lên 129 và từ 9 lên 43. Bản đầu tiên ra `INCONCLUSIVE` theo tiêu chí viết trước; bản thứ hai, sửa một luật sau khi thấy kết quả đó, ra **PROMISING — NEEDS REAL-WORLD VALIDATION** ([số liệu và giới hạn](../tests/evidence/SPEC-003/subject/prompt16c-selection.md)).
- **Con số 0 đó dựa vào màu áo.** Mọi clip đều có hai người mặc áo khác nhau. Bỏ phép so áo thì nhầm người trở lại 26/152 và 19/64, theo cùng luật sẽ bị loại. Đồng đội mặc cùng màu là trường hợp thường gặp và chưa được thử.
- **Chưa sửa P14-22 trong sản phẩm.** Trên người thật vẫn `NOT EVALUATED`. Người dùng chỉ nhầm người thì prototype bám đúng người bị chỉ nhầm và không thể biết.
- **Trước khi xét phần (c):** đo trên video người thật có nhãn và có sự đồng ý; sửa P16-23 (áo trơn trắng, xám, đen) và P16-24 (chỉ thấy phần thân); thử được trường hợp hai người mặc áo giống nhau; đo trên điện thoại. Phép so màu áo chỉ được dùng trong giới hạn của [data-privacy](agents/data-privacy.md), giữ lâu hơn hoặc so giữa các clip cần Owner quyết.
- **Rust:** không có lý do theo [ADR-022](#adr-022). Phần tự viết tốn khoảng 2 ms trong 28 ms mỗi khung trên laptop.

**Cập nhật 30/12/2026, Prompt 17 (phiên bản 3 của prototype).** ADR vẫn là `Proposed`; phần (c) chờ Owner duyệt cùng giao diện.

- **Hai người mặc giống nhau:** phiên bản 2 bám nhầm 6 trên 12 clip loại này. Phiên bản 3 không dựa vào áo để phân biệt nữa: nó nhớ mọi người khác vừa thấy, và khi không loại trừ được họ thì dừng rồi hỏi lại người dùng. P16-23 (áo trơn) và P16-24 (chỉ thấy thân trên) đã sửa.
- **Đo một lần trên 104 clip mới, rút sau khi khóa mã:** app hôm nay bám nhầm người mà vẫn đưa số ở 20 clip, phiên bản 3 ở 0. Trên hai bộ cũ: 75 xuống 0. Tám tiêu chí viết trước đều đạt ([số liệu và giới hạn](../tests/evidence/SPEC-003/subject/prompt17-selection.md#5-kết-quả-lite-chấm-một-lần-sau-khi-khóa-mã)).
- **Chọn lại** (nhiều nhất ba lần) nâng phần khung hình đúng người từ 25–92 % lên 78–99 % tùy nhóm, không thêm lần nhầm nào. Vì vậy giao diện cần có bước "mất dấu, chọn lại".
- **Chọn nhầm ngay từ đầu thì không phát hiện được.** Giao diện phải cho thấy rõ đang chọn ai và cho sửa.
- Vẫn là clip ghép từ vài người biểu diễn, chạy trên laptop. Trên điện thoại và trên video thật nhiều người: `NOT EVALUATED`.

**Cập nhật 31/12/2026, Prompt 17 (phiên bản 3 giữ nguyên; 4, 5 và 6 đã thử và bỏ).** ADR vẫn là `Proposed`.

- **Thử trên 17 người thật trong bộ nghiên cứu công khai COMFI, mỗi video gần như một người:** phiên bản 3 không bám nhầm ai nhưng hay tự dừng: chỉ đúng người ở 63 % số hình khi chỉ được chọn một lần (mức đề ra 80 %). Lý do chính: model đặt sai điểm mũi trong một hình, và nó coi đó là người khác. Bảng trên ghi phần (b) trên người thật là chưa duyệt. Bộ này có giấy phép CC BY 4.0 nhưng không nêu sự đồng ý của người tham gia; **ngày 31/12/2026 bộ này bị loại khỏi nghiệm thu** ([Prompt 18](../tests/evidence/SPEC-003/prompt18-report.md)); số ở đoạn này chỉ để đọc lại.
- **Ba lần sửa bằng cách "bỏ qua một khuôn mặt sai trong chốc lát" đều bị phá.** Phiên bản 4 đạt 88 % trên 8 người để dành, nhưng người kiểm độc lập cho thấy cả 4 và 6 có thể theo người mặc giống đang đứng đúng chỗ đó; 5 trượt tiêu chí viết trước. Nguyên nhân chung nằm ở giả định, nên không có phiên bản 7 theo hướng này ([chi tiết](../tests/evidence/SPEC-003/subject/prompt17-selection.md#6-bản-4-5-và-6-bớt-dừng-thì-lại-nhầm)).
- **Vì vậy phiên bản 3 được giữ:** không chắc thì dừng và hỏi lại người dùng, không đưa số của người khác. Cái giá là người dùng phải chọn lại nhiều hơn. Muốn bớt dừng cần một phép đo khuôn mặt tốt hơn một điểm mũi, và cần video người thật được phép dùng để kiểm.
- **Màn hình đề xuất** đã dựng trong preview, chỉ ở bản debug, chờ Owner duyệt ([đề xuất](../tests/evidence/SPEC-003/ui/prompt17-person-screens.md)).

**Trigger to revisit.** Có video thật được gán nhãn người thực hiện; đổi model tư thế; thêm nhận dạng bóng (S020); mở S004 hoặc S010.

**Supersedes.** Nothing.

## ADR-032

**Owner chọn phương án B · chưa triển khai · chưa kiểm chứng · 28/12/2026 · Prompt 16A, 16B. Related: S003, [ADR-010](#adr-010), [ADR-031](#adr-031), [data-privacy](agents/data-privacy.md).**

**Owner quyết định ngày 28/12/2026 (sau báo cáo 16A).**

- Đồng ý định hướng phương án B: dùng một tài khoản Windows riêng cho dữ liệu người thật **khi bắt đầu pilot**.
- Hiện tại chưa tạo tài khoản và chưa đổi quyền nào của Windows. Việc B có chặn được agent và có chạy được Docker trên máy này hay không **chưa được thử**, nên chưa được tính là một lớp bảo vệ.
- Không đổi cấu hình Claude Code ở mức máy (`~/.claude/settings.json`). Các biện pháp giữ trong phạm vi dự án ARTY; khoảng hở của phiên mở ở thư mục khác vì vậy còn nguyên và được ghi trong [data-privacy](agents/data-privacy.md#đường-còn-hở).
- Hoãn toàn bộ pilot với người thật và các việc cần Owner chuẩn bị dữ liệu. SPEC-003 tiếp tục bằng dữ liệu tổng hợp và fixture có quyền đã duyệt.

**Context.** Owner quyết định không agent AI nào đọc dữ liệu người thật, và mẫu đồng ý hứa video không rời máy của người giữ. Prompt 16A chặn được trong phạm vi repo: quy tắc quyền, hook, công cụ tự từ chối, dữ liệu nằm ngoài repo. Đo bằng phiên thật với dữ liệu giả thì một lệnh không nhắc tên thư mục (quét đệ quy từ thư mục cha, script tự ghép tên) vẫn đọc được, vì agent chạy bằng chính tài khoản Windows của Owner. Claude Code chưa có sandbox cho Windows. Chỉ hệ điều hành mới chặn được phần này.

**Options.**

- **A. File ổ ảo mã hóa bằng BitLocker**, chỉ mở khi mọi công cụ AI đã đóng. Một file, dễ xóa trọn. Khi ổ đang mở thì mọi tiến trình của Owner đọc được, nên vẫn dựa vào việc nhớ đóng agent. Bản sao tạm ở `%TEMP%`, ảnh thu nhỏ và lịch sử nằm ngoài ổ.
- **B. Tài khoản Windows thứ hai**, không có công cụ AI và không đồng bộ đám mây. Video, bản sao tạm, lịch sử và trình duyệt đều nằm trong hồ sơ mà agent ở tài khoản chính không mở được, kể cả khi quên đóng. Không chặn agent chạy bằng quyền quản trị. Cần bản sao repo và Docker dùng được ở tài khoản đó.
- **C. Máy khác không cài AI**, không nối mạng khi làm việc. Mạnh nhất, thêm một máy phải giữ.
- **D. Giữ như Prompt 16A.** Đủ cho dữ liệu tổng hợp và clip có giấy phép, không đủ cho lời hứa trong mẫu đồng ý.

**Đề xuất.** B, tập trước bằng một clip có giấy phép, gồm cả Docker và một lần chạy bị tắt ngang. Docker không chạy được ở tài khoản thứ hai thì dùng C, rồi mới tới A. Điểm về Windows và Docker là hiểu biết chung, chưa thử trên máy này.

**Consequences.** Có một trong ba cách và [các điều kiện còn lại](agents/data-privacy.md#trước-clip-người-thật-đầu-tiên) thì mới chạy pilot với người thật. Trước đó SPEC-003 tiếp tục bằng dữ liệu tổng hợp và clip có giấy phép. Agent không tự tạo tài khoản, đổi quyền file hay tạo ổ mã hóa.

**Trigger to revisit.** Claude Code có sandbox cho Windows; chuyển sang WSL2 hoặc Linux; pilot có người gán nhãn làm trên máy riêng.

**Supersedes.** Nothing.

## ADR-033

**Áp dụng cho bản thử · 31/12/2026 · Owner cho nối vào app sau cờ tắt sẵn và giao quyết định kỹ thuật cho `arty-orchestrator` (Prompt 18). Chưa duyệt cho bản phát hành. Related: S003, [ADR-010](#adr-010), [ADR-028](#adr-028), [ADR-029](#adr-029), [ADR-031](#adr-031).**

**Context.** App có màn hình chọn người và engine Dart nhưng chưa có đường nào từ video tới tư thế. Bộ trích Android nằm trong module thử nghiệm `pose_spike`; phép theo người chỉ có bản Python. Phép theo người quyết định vùng nhìn của khung sau dựa trên tư thế vừa thấy, nên mỗi khung có một hoặc vài lượt hỏi model.

**Options.**

1. Viết phép theo người bằng Kotlin, cạnh bộ giải mã. Ít lượt qua kênh nhất; iOS phải viết lại bằng Swift, thành ba bản phải khớp nhau với Python.
2. **Viết phép theo người bằng Dart; native chỉ giải mã, chạy model trên vùng được yêu cầu và trả số.** Một bản dùng cho cả Android và iOS, thử được bằng `flutter test`, khớp với Python qua ca dùng chung như ADR-029. Thêm vài lượt gọi kênh mỗi khung.
3. Gửi khung hình sang Dart. Vi phạm AGENTS mục 2.

**Decision.** Phương án 2.

- **Kênh** (Pigeon, có kiểu): mở clip, danh sách thời điểm thật của từng khung, lấy khung kế tiếp, nhìn một vùng (trả landmark), lấy lưới màu nhỏ của phần thân (vài trăm số, chỉ trong bộ nhớ, theo [giới hạn](agents/data-privacy.md)), ảnh xem trước đã nén của **một** khung cho màn hình chọn, hủy, đóng. Không gửi khung thô hay Base64.
- **Cùng một khung:** ảnh, thời điểm và người trong một câu trả lời; danh sách thời điểm lấy theo đúng quy tắc của bộ trích.
- **Cờ:** hai lớp, đều tắt sẵn. Gradle `-Party.poseTrial=true` mới đưa module native, model và libyuv vào bản dựng; Dart `ARTY_POSE_TRIAL` mới mở đường vào màn hình. Bản phát hành dựng với cờ này thì dừng với lỗi. CI và người không có model vẫn dựng app như cũ.
- **MediaPipe:** module thử bỏ đăng ký `CctBackendFactory` ngay từ đầu (ADR-010).
- **Kết quả:** `arty.pose_motion` v1, không đổi hợp đồng. Màn hình kết quả chỉ dành cho bản thử, ghi rõ là số thử nghiệm.

**Consequences.** Hai bản của phép theo người (Python, Dart) phải đổi cùng nhau. Độ trễ của kênh phải được đo; nếu trên 5 % tổng thời gian thì xem lại phương án 1. iOS chưa có native, nên cờ không có tác dụng ở đó.

**Đo ngày 31/12/2026, emulator.** Kênh chiếm khoảng 4 %, cận trên 7 %; mô hình pose 73 % ([số đo](../tests/evidence/SPEC-003/benchmarks/prompt18-trial.md)). Đã xem lại phương án 1: lợi nhiều nhất 7 %, đổi lấy bản thứ ba phải khớp. Giữ phương án 2; đo lại trên điện thoại thật.

**Validation / rollback.** Ca dùng chung cho phép theo người, test hủy và vòng đời trên emulator, kiểm bản release không chứa module. Rollback: bỏ module và hai cờ; app không có dữ liệu cần chuyển.

**Trigger to revisit.** Đo trên điện thoại thật; làm iOS; quyết định đưa vào bản phát hành.

**Supersedes.** Nothing. ADR-029 vẫn đúng cho bản phát hành: engine chưa nối vào pipeline mặc định.

## ADR-034

**Proposed, áp dụng cho bản thử · 01/01/2027 · Owner giao sửa W36 và W37 (Prompt 19), quyết định kỹ thuật của `arty-orchestrator`. Chưa duyệt cho bản phát hành. Related: S003, S002, [ADR-029](#adr-029), [ADR-030](#adr-030), [ADR-033](#adr-033).**

**Context.** Hợp đồng v1 buộc chân được đo bằng đúng chân thuận khi người dùng đã trả lời câu hỏi đó. Người thuận chân trái mà sút bằng chân phải thì app ghi góc của chân trụ dưới tên "chân đá" (176° thay cho 145° trên clip tổng hợp), dù engine đã thấy chân kia nhanh hơn. Tương tự, đánh dấu vào một đoạn đi bộ thì engine nói không có cú đá mà vẫn đưa góc "lúc chạm bóng".

**Options.**

1. Chỉ đổi lời trên màn hình. Số sai vẫn nằm trong kết quả và các SPEC sau sẽ đọc nó.
2. Giữ chân thuận làm mặc định, chỉ ẩn số khi có mâu thuẫn. Khi chuyển động không rõ thì vẫn đoán theo chân thuận.
3. **Chân đá lấy từ chuyển động quanh mốc. Chân thuận chỉ được ghi lại. Không đủ bằng chứng thì không có chân đá.** Mỗi mốc có thêm câu trả lời "chuyển động có ủng hộ mốc này không".
4. Như 3, và hỏi người dùng chân nào đá khi không rõ.

**Decision.** Phương án 3.

- **`kicking_side` (v2).** `side` là chân mà chuyển động quanh mốc cho thấy đã đá, `source` là `motion_inference`; không rõ thì cả hai là `null` và có `reason`. `dominant_foot` giữ nguyên nghĩa của SPEC-002 và không quyết định gì. `image_side` vẫn là vị trí trong ảnh. Nguồn `user_dominant_foot` chỉ còn trong tài liệu v1.
- **`contact` (v2).** Thêm `motion_check`: `supported` khi tìm được pha vung chân hoặc pha theo đà của chính cú đá tại mốc, `not_supported` khi không, kèm `motion_reason`; `null` khi không có mốc. `supported` nghĩa là "chuyển động quanh mốc giống một cú đá", **không** phải "đã thấy bóng được chạm".
- **Góc tại mốc.** `at_mark` vẫn là góc hình học đọc ở khung người dùng chọn. `arty.reliability/1` bỏ giá trị đó khi `motion_check` không phải `supported`. Mọi nơi dùng số (màn hình, và sau này là so sánh, chấm điểm, nhận xét) chỉ đọc kết quả đã qua bước này.
- **Phiên bản.** Engine ghi `schema_version` 2 và `kick_leg_speed` 3. Tài liệu v1 vẫn đọc được theo đúng luật cũ; file schema v1 không đổi.
- **Không hỏi thêm người dùng.** Trên marker của 11 người, quay từ bên cạnh và chéo thì chuyển động luôn cho biết chân đá, không lần nào sai; từ phía trước còn khoảng 7 % không rõ, và ở góc đó góc khớp vốn không đọc được. Một câu hỏi thêm không đổi được gì đáng kể.

**Consequences.** Nhiều clip hơn nhận câu trả lời "không rõ" thay cho một con số. Bản đọc v1 cũ từ chối tài liệu v2; chưa có bản nào đã phát hành. Python và Dart phải đổi cùng nhau, ca dùng chung ghi lại.

**Validation / rollback.** Tiêu chí viết trước ở [prompt19-criteria.json](../tests/evidence/SPEC-003/phases/prompt19-criteria.json). Rollback: trả `kick_leg_speed` về 2 và ghi lại ca dùng chung; không có dữ liệu cần chuyển.

**Trigger to revisit.** Có cú sút thật kèm thời điểm chạm bóng; có theo bóng (S020); người dùng thật hay gặp "không rõ chân".

**Supersedes.** Phần v1 của hợp đồng nói chân được đo là chân thuận.
