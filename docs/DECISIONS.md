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
| ADR-010 | Proposed | PoC reference pipeline Python first, native parity spike in phase 1 | Avoid developing two full pipelines before proving value. Device pose default only after benchmark; server fallback consented. Owner can choose native-first PoC. |
| ADR-011 | Proposed | Limits: 60s/100MB each, recommended 10–30s, 1 slot initially | Bound cost/RAM; tune by benchmarks, never imply 90-min support. Manual contact marker until ball tracking. |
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
