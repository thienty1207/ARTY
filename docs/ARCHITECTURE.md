# ARTY — Architecture & Engineering Baseline V3

**15/12/2026 · Stack MVP V3, chưa triển khai/benchmark.**<br>
Product scope: [PRD](PRD.md). Decisions: [DECISIONS](DECISIONS.md). Quy ước MUST trong AGENTS.

## 1. Mục tiêu và constraints
Fast MVP, mobile-first (iOS/Android), mượt và nhẹ, local-first khi thiết bị phù hợp; ngân sách khởi đầu tối thiểu, 100 người đồng thời upload/submit là kịch bản kiểm thử. Mục tiêu dài hạn scale độc lập API và AI workers; không lấy số tài khoản 20.000 làm ngưỡng rewrite. Độ chính xác, evidence, quyền riêng tư là release gates, không hy sinh để tăng tốc.

## 2. Stack V3
| Layer | Baseline | Khi cần / notes |
|---|---|---|
| Mobile | Flutter stable, Dart, Impeller trên thiết bị hỗ trợ | Android trước, iOS cùng contracts; không cam kết renderer mọi máy |
| UI | Custom Widgets, CustomPainter, fl_chart, Riverpod, go_router, dio | `device_preview` cho debug UI Preview; intl, flutter_svg, lucide icons nếu cần; json_serializable |
| Device storage | SQLite + Drift, flutter_secure_storage | path_provider, permission_handler, share_plus, gal |
| Media | camera, image_picker, video_player | AVFoundation/VideoToolbox (Swift), Media3/MediaCodec/MediaExtractor (Kotlin), Pigeon |
| Môi trường Python | uv, pyproject.toml, uv.lock | **CPython 3.14.11** (owner chốt 16/12/2026; `.python-version` và `ARG PYTHON_VERSION` của Dockerfile đều là `3.14.11`, `requires-python = ">=3.14,<3.15"` là dải tương thích). Đã bỏ 3.12 theo quyết định của owner. CI dùng đúng 3.14.11 và dừng nếu interpreter khác. |
| API | FastAPI + Uvicorn | Pydantic, pydantic-settings, HTTPX, Structlog |
| Data | PostgreSQL + SQLAlchemy 2 + asyncpg + Alembic | Worker sync session dùng psycopg nếu cần; pool riêng, không chia session qua process |
| Auth | ARTY tự quản lý trong FastAPI + PostgreSQL theo [ADR-021](DECISIONS.md#adr-021) | Email và mật khẩu, xác minh, khôi phục, phiên có thể thu hồi. S001 dùng fake adapter, S007 triển khai thật. Không dùng Firebase. |
| Jobs | Celery + Redis broker; PostgreSQL job/outbox/ledger | Redis cache/quota khi cần; tách broker khỏi evictable cache hoặc policy noeviction |
| Video | PyAV, FFmpeg, FFprobe, opencv-python-headless | Streaming decode, native device fallback; sandbox resource caps |
| CV / math | MediaPipe Pose Landmarker Lite/Full (Python và native), NumPy, SciPy, dtaidistance | scikit-learn khi cần; ONNX Runtime / ball model / PyTorch là R&D có license gate |
| AI | google-genai, Gemini Flash-Lite provider adapter | Model ID qua config sau verify availability, terms, pricing, quality; không hard-code model cũ |
| Storage | local adapter PoC; private Cloudflare R2 + Boto3 production | Direct signed PUT, multipart resume; TTL policy |
| Ops | Ubuntu, Docker Compose, Caddy, Cloudflare DNS, GitHub Actions | Sentry/OpenTelemetry, Prometheus/Grafana khi cần; macOS/Xcode hoặc Codemagic cho iOS |
| Payment | RevenueCat + Apple/Google store billing | Phase 2 sau duyệt pricing và policy |
| QA | pytest, pytest-asyncio, Hypothesis, Ruff, Pyright strict, HTTPX, Locust, Flutter test/analyze/integration_test, CVAT | Golden dataset + coach review |

S001 ghi `uv.lock`, Flutter lockfile, phiên bản SDK và danh sách license cho thành phần thực sự sử dụng. Ghi nguồn, license và checksum của model khi SPEC liên quan chọn model. MVP dùng Flutter và Python với thư viện có sẵn theo [ADR-022](DECISIONS.md#adr-022). Không thêm mã ứng dụng Go/Rust/Bun, Redis cluster, Kubernetes, Kafka, vector DB hay hệ thống microservices trong MVP. Công cụ và thư viện đóng gói sẵn có thể dùng Rust bên trong.

S001 đối chiếu [vòng đời CPython](https://devguide.python.org/versions/) với [hỗ trợ Python của MediaPipe](https://developers.google.com/edge/mediapipe/solutions/setup_python). Tại thời điểm rà soát 15/12/2026, 3.12 chỉ nhận bản vá bảo mật, 3.14 còn nhận bản sửa lỗi và nằm trong dải MediaPipe công bố. Kết quả: owner chọn CPython 3.14.11 và bỏ 3.12 ngày 16/12/2026. Bằng chứng so sánh nằm trong [`python-compat/`](../tests/evidence/SPEC-001/python-compat/) và [báo cáo S001](../tests/evidence/SPEC-001/README.md). **3.12.16 đã được thử, nhưng chỉ ở mức phân giải, cài đặt và import**: vòng 2 (có loại `opencv-contrib-python`) giải 73 gói, cài được và import đủ thư viện video trên cả 3.12.16 lẫn 3.14.11. Chạy thật native, chạy chức năng video, bộ test đầy đủ, inference và benchmark chỉ được thực hiện trên 3.14.11 (sau khi chọn); không có số đo nào đó trên 3.12. Một lần import thành công không chứng minh runtime native chạy được: mục "Khắc phục MediaPipe" trong báo cáo S001 ghi lỗi `libEGL.so.1` mà import-only đã bỏ sót.

## 3. System context / deployment
```mermaid
flowchart LR
  M[Flutter mobile] -->|HTTPS metadata/token| C[Caddy]
  C --> A[FastAPI instances]
  M -->|presigned PUT / multipart| O[Private R2]
  M --> L[Native video and pose / SQLite]
  A --> P[(PostgreSQL)]
  A --> O
  D[Outbox dispatcher + reconciler] --> P
  D --> Q[Redis broker]
  Q --> W[Celery bounded worker slots]
  W --> O
  W --> P
  W --> G[Gemini provider]
  A --> I[ARTY auth module inside FastAPI]
  I --> P
  I --> E[Email delivery adapter]
```
- Sơ đồ mô tả kiến trúc đích. S001 chạy API, worker, PostgreSQL và Redis qua Compose, với một tác vụ mẫu. Dùng storage local cho PoC. S008 phụ trách upload R2 thật. Dispatcher và reconciler cho job phân tích thuộc S009. Đối chiếu các chi tiết còn đề xuất trong ADR-014 khi triển khai. Caddy dùng ở môi trường cần thiết.
- Trên Windows, chạy các tiến trình backend trong container Linux bằng Docker Compose. [Celery không hỗ trợ Windows native](https://docs.celeryq.dev/en/stable/faq.html#does-celery-support-windows). Flutter và Brave chạy trên máy phát triển.
- PoC ưu tiên Python reference pipeline chạy trên laptop + Flutter review UI để chứng minh thuật toán trước khi hoàn thiện native. Native MediaPipe thử nghiệm từ phase 1, local-first mặc định khi parity/thermal/performance đạt; fallback server chỉ với consent và quota. Ngày 24/12/2026 Owner chọn hướng này ([ADR-010](DECISIONS.md#adr-010), phương án C): video được xử lý trên máy theo mặc định, không tự tải lên; server chỉ là phương án dự phòng về sau, cần consent, quota và SPEC riêng. Đây không phải yêu cầu upload mọi clip.
- `backend/app/modules/{auth,users,media,analysis,pose,motion,comparison,scoring,coaching,progress,billing,usage,notifications,admin}`; `domain` không import web/queue; adapters giao tiếp provider/storage; `workers` gọi application services. `frontend/lib/features/...`, `core`, `shared`, `platform` (Pigeon); `tests` chứa contract/golden/load/evidence. Thư mục chỉ tạo khi cần.

### Phát hiện và truy lỗi

- Từ S001, API và worker dùng chung một dự án Python và `uv.lock`. CI chạy [Pyright strict](https://github.com/microsoft/pyright/blob/main/docs/configuration.md) trên mã ứng dụng và worker, Ruff và pytest. Giới hạn mã thiếu thông tin kiểu của thư viện ngoài trong adapter có kiểu trả về rõ ràng.
- Dùng Pydantic cho dữ liệu ở ranh giới hệ thống. Áp dụng [strict mode](https://docs.pydantic.dev/latest/concepts/strict_mode/) cho trường JSON cần đúng kiểu, ví dụ thời lượng dạng số nguyên. Kiểm tra riêng đơn vị, khoảng giá trị và quan hệ giữa các mốc thời gian. Dùng OpenAPI làm hợp đồng giữa FastAPI và Flutter.
- API gán `request_id` cho từng yêu cầu và trả trong header `X-Request-ID`. Khi lỗi, dùng cùng ID trong response theo mục 6 và log Structlog. Log nội bộ ghi mã lỗi, module, loại ngoại lệ và vị trí mã gây lỗi khi có. Loại dữ liệu nhạy cảm trước khi ghi, không trả stack trace cho app.
- Từ S009, lưu ID của yêu cầu tạo job cùng `job_id` trong PostgreSQL. Worker ghi thêm `stage` và `attempt` để phân biệt lỗi giải mã, pose và gọi AI. Mỗi lần poll có `request_id` riêng và tra theo cùng `job_id`. Queue chỉ chuyển ID.

### Development UI Preview
SPEC-001 tạo Flutter Web debug runner để xem app trong Brave và qua LAN. Dùng `device_preview` làm lõi mô phỏng kích thước/safe area/orientation, brightness, locale, platform và text scale. Một dev-only preview toolbar riêng trong app cung cấp chọn preset iPhone/Android/tablet, theme, locale và text scale, cùng screen gallery, synthetic scenarios và QR. Toolbar riêng cho phép điều khiển preview trong Brave và từ iPhone, kể cả khi package điều khiển chính nằm trong DevTools.

Runner mặc định dùng `web-server` tại port cố định, bind LAN, chỉ dùng fake adapters và dữ liệu synthetic. Mở từ cùng mạng nội bộ. Không expose qua Internet, không đưa production secrets hoặc dữ liệu thật vào preview. Flutter web-server mode có giới hạn debug. SPEC-001 phải kiểm chứng lệnh và Hot Reload trên Brave với Flutter SDK đã pin. Device Preview không chứng nhận camera, native plugin, codec, hiệu năng hoặc giao diện native. Gọi Device Preview với `enabled: kDebugMode` hoặc cấu hình tương đương. Production release không đăng ký toolbar/gallery và phải chứng minh simulation tắt bằng release smoke evidence.

### App shell, điều hướng và vòng đời trạng thái (Prompt 09, [ADR-026](DECISIONS.md#adr-026))
- **Định tuyến.** `go_router` `StatefulShellRoute.indexedStack` với năm nhánh `/`, `/analyze`, `/training`, `/progress`, `/profile`, mỗi nhánh một navigator. Thanh tab là một widget duy nhất của shell. Màn tính năng (`/analysis/new`) là route trên root navigator nên che cả shell. Router là nguồn duy nhất của "tab đang chọn"; không có `selectedIndex` thứ hai.
- **Vòng đời.** Trạng thái tab (dữ liệu xem, vị trí cuộn) sống cùng shell. Trạng thái của một lượt việc (phiên Video Input, clip, consent, player, file tạm) sống trong route của luồng và được giải phóng khi route bị đóng; không tab nào giữ video. Khi sheet hoặc màn tính năng nằm trên, `TickerMode` của shell tắt.
- **Lịch sử trình duyệt.** Địa chỉ do router quản lý; trong luồng video, mỗi bước là một mục lịch sử riêng để Back/Forward lùi đúng bước, không tạo lịch sử vô hạn. Forward không khôi phục phiên đã đóng.
- **Dữ liệu mẫu.** Nhà cung cấp dữ liệu của Home, Training, Progress, Profile chỉ trả dữ liệu mẫu khi `kPreviewEnabled` (bản debug). Bản release hiển thị trạng thái rỗng/khách và `scripts/check_release_build.py` kiểm tra chuỗi mẫu không có trong bundle.
- **Backend** không đổi.

## 4. Media flow — 100 user upload
1. App tạo local manifest, preview, consent; PoC có thể hoàn toàn local. Cloud flow: auth → POST uploads với metadata/size/content type, quota reservation.
2. Server tạo object key không đoán được, scoped owner; trả presigned PUT hoặc multipart URLs. App stream file tới R2, không qua API, lưu upload ID/parts/ETags vào Drift, retry/resume part còn thiếu. Không gửi raw frame/Base64 qua bridge; không public bucket.
3. Client complete; backend kiểm tra owner + HEAD size/object/version, finalize multipart, quarantine. Worker dùng FFprobe, kiểm tra magic/codec/duration/rotation/dimensions; không tải URL tùy ý; invalid => reject/cleanup. Expired multipart abort theo lifecycle/reconciler.
4. Video ready rồi POST analysis-jobs (nếu chỉ local pose, gửi versioned metrics/evidence và optional consented clip subset; không ép cloud). 202 + job_id sau durable commit, UI poll 2–5 giây có jitter/backoff; dừng poll terminal/background, refresh khi mở lại. SSE sau nếu telemetry chứng minh polling quá tải.
5. Worker xử lý theo slot, cập nhật stages; app xem result, signed GET khi authorized. Không giữ HTTP request chờ AI. Video 100 MB × 100 = 10 GB; nếu 30 s tổng băng thông 2,67 Gbps chưa overhead — direct upload giúp API không chịu tải đó, không bảo đảm mạng client nhanh.

## 5. Durable jobs / state machine
```mermaid
stateDiagram-v2
  [*] --> QUEUED
  QUEUED --> RUNNING
  RUNNING --> RETRY_WAIT
  RETRY_WAIT --> QUEUED
  RUNNING --> SUCCEEDED
  RUNNING --> PARTIAL
  RUNNING --> FAILED
  QUEUED --> CANCEL_REQUESTED
  RUNNING --> CANCEL_REQUESTED
  RETRY_WAIT --> CANCEL_REQUESTED
  CANCEL_REQUESTED --> CANCELED
```
SUCCEEDED/PARTIAL/FAILED/CANCELED terminal. PARTIAL chỉ khi có kết quả hữu ích đã validate; user được báo phần thiếu; quota settlement theo policy. Upload state độc lập: INITIATED/UPLOADING/VERIFYING/READY/REJECTED/ABORTED/EXPIRED. Progress stage-based (không phần trăm giả); status authoritative ở DB.

**Atomicity & recovery:** transaction tạo job, idempotency hash (owner + key, conflict nếu payload khác), reserve quota, outbox. Dispatcher lấy outbox theo lease/`FOR UPDATE SKIP LOCKED`, publish rồi mark; crash giữa publish/mark có thể duplicate. Worker claim với lease + fencing attempt token, heartbeat, commit result + terminal state + ledger một transaction rồi ack; retry idempotent. Reconciler scan queued chưa publish/stale running/retry due và tombstone; DB outbox không tự bảo đảm broker nhận đúng một lần. Dùng unique constraints, CAS trạng thái và ledger. External AI call có thể tính phí lặp nếu timeout sau khi provider đã xử lý; ghi attempt, bounded retry, không hứa exactly-once cost. Redis durability (AOF/persistence + noeviction, recovery drill), không coi Redis result là nguồn sự thật.

**Limits đề xuất:** worker concurrency bắt đầu 1, đo RAM/CPU trước tăng; prefetch 1 với job dài, soft/hard timeout cấu hình (ví dụ 120/180 s cho clip ngắn), visibility timeout lớn hơn hard timeout + margin; retry transient max 3, exponential jitter, honor Retry-After; lỗi invalid/auth/license không retry. Per-user/global admission caps, Redis atomic limiter cho Gemini RPM/TPM + DB hard spend ledger; bảo toàn quota khi cancellation. Không cancel cưỡng bức rồi để process tiếp tục ghi kết quả; kiểm tra fence/tombstone trước publish, cleanup temp theo finally. Queue đầy => 429 hoặc 503 và Retry-After. Dùng reconciler cho failed-job inspection, có audit; manual retry tạo attempt hợp lệ.

## 6. API contract
Base `/v1`. API dành cho người dùng đã đăng nhập nhận bearer token do ARTY cấp qua HTTPS. Module auth kiểm tra phiên và xác định user ID nội bộ. Webhook có cơ chế xác thực riêng. Dùng `request_id`, UUID IDs (opaque), UTC ISO-8601 cho thời gian, `timestamp_ms` tương đối clip theo PTS, duration ms integer. Idempotency-Key cho create/submit/complete/webhooks, cursor pagination. HTTP 401/403 hoặc 404 cho resource không thuộc owner, 409 conflict, 413 size, 422 invalid, 429 quota, 503 unavailable. Không expose provider secrets/errors.

```json
{"error":{"code":"video_quality_low","message":"Không đủ góc nhìn","retryable":false,"request_id":"example"}}
```

| Endpoint | Purpose | SPEC |
|---|---|---|
| GET /healthz, /readyz | Process health vs dependency readiness | 001 |
| POST /v1/auth/{register,verify-email,login,renew,logout,forgot-password,reset-password} | Email, recovery and session lifecycle. Each name is a separate route under [S007](specs/SPEC-007-AUTH-PROFILE.md). | 007 |
| GET/PATCH /v1/me | Profile | 007 |
| POST /v1/uploads | Initiate/authorize | 008 |
| GET /v1/uploads/{id} | Resume metadata | 008 |
| POST /v1/uploads/{id}/parts | Sign/renew allowed parts | 008 |
| POST /v1/uploads/{id}/complete; DELETE /v1/uploads/{id} | Complete/abort | 008 |
| POST /v1/analysis-jobs; GET /v1/analysis-jobs/{id} | 202 + job state | 009 |
| POST /v1/analysis-jobs/{id}/cancel | Cooperative cancel | 009 |
| GET /v1/analyses/{id}; GET /v1/analyses | Result/history | 009/012 |
| GET /v1/progress | Compatible metric history | 012 |
| DELETE /v1/videos/{id}; DELETE /v1/me | Privacy/delete | 013 |
| GET /v1/entitlements; POST /v1/billing/webhooks/revenuecat | Quota/verified events | 014 |
| GET /v1/references | Licensed library | 018 |
| POST/GET /v1/training-sessions, /v1/training-sessions/{id}, .../transitions, .../summary (proposed) | One concrete training session | 027 |
| POST /v1/training-sessions/{sid}/drills/{did}/attempts; GET /v1/attempts/{id}; POST /v1/attempts/{id}/retry, /cancel; final-challenge routes (proposed) | Drill attempt, technical retry, Final Challenge | 028 |
| POST /v1/training-plans; PATCH /v1/training-plans/{id} | Adaptive plan | 021 |
| POST /v1/coach/messages | Grounded chat | 022 |
| GET /v1/challenges; POST /v1/challenges/{id}/attempts | Challenges | 024 |

Rows marked proposed come from [ADR-024](DECISIONS.md#adr-024) and are not implemented. Contracts detailed in SPEC and generated OpenAPI upon implementation. No endpoint claims implemented. Deletion/share/report endpoints not fully enumerated until SPEC; avoid breaking changes, contract tests.

## 7. Data model / ownership
| Entity | Key relationships/invariants |
|---|---|
| users, player_profiles, goals | ID nội bộ ổn định làm owner, email duy nhất cho đăng nhập, trạng thái xác minh và tài khoản, hồ sơ tùy chọn |
| password_credentials, auth_sessions, email_action_tokens | Gắn với user ID. Mật khẩu băm Argon2id. Chỉ lưu hash token, mục đích, hạn dùng và trạng thái thu hồi hoặc đã dùng. |
| videos, uploads, reference_videos | owner/authorized catalog, private object_key, sha256 when feasible, rights/consent, metadata/state, expires_at |
| analysis_jobs, job_attempts, outbox | owner, input hash, status/version, lease/fence, attempt, timestamps, unique idempotency, event publish status |
| analysis_runs, motion_sequences, motion_phases, metrics, findings, evidence | immutable run versions, clip/time intervals, confidence/coverage; object key for large pose arrays, not one SQL row per landmark/frame |
| comparisons, scores, evaluation_rules, model_versions | reference/personal run IDs, rubric/model/config/version, comparable flag, score nullable |
| training_sessions, session_drills (S027), drill_attempts, final_challenges (S028) | owner, source analysis, drill catalog and rubric version, state with optimistic `version`; attempt idempotent by key, one analysis job lineage per attempt; no raw video; deleted with the video or account ([S013](specs/SPEC-013-PRIVACY-DELETION.md)). Proposed by [ADR-024](DECISIONS.md#adr-024), not implemented |
| training_plans, exercises, sessions, progress | owner and referenced run, versioned plans/metrics |
| coach_threads/messages | owner, evidence refs, retention |
| entitlements, usage_ledger, billing_events | unique external event, reserve/commit/release per job, reconcile store state |
| consents, deletion_requests, shares, audit_events, feedback | minimal metadata, policy version, revoke/tombstone, restricted access |

SQL migrations backwards compatible (expand → migrate → contract), indexes owner_id/created_at and status/next_retry/lease, FK/unique constraints; DB backup + restore tested, object lifecycle independent. Don't cascade delete required financial records beyond legal retention; separate minimal ledger from user profile. SQLite is offline cache/local sessions with versioned sync; no raw video in DB, path references only; local drafts remain local unless explicitly synced.

## 8. AI pipeline / measurement contracts
```text
probe + orientation → stream frames with PTS → MediaPipe landmarks + validity
→ normalize and smooth (retain original) → phase segments → comparable metrics
→ bounded DTW alignment → rubric / evidence findings → Gemini explanation (optional)
→ validate schema, evidence IDs and numerical claims → result / insufficient data
```
- Inputs: one full-body person, shooting_basic, suggested 10–30s, provisional cap 60s/100 MB each; 30/60fps preferred; no forced resample without recording actual timestamp mapping. Camera angle, side, resolution, frame coverage, occlusion. Manual mark contact phase until ball tracking is verified.
- `PoseSequence`: schema_version, clip_id, model_id/version/checksum, source native/server, decoder/coordinate_space, pts_ms, 33 landmarks with visibility/presence, missing mask, orientation. Store chunked compressed numeric arrays as artifact. No silent interpolation of occluded joint into measured data; mark estimated.
- `MetricObservation`: metric_id, value|null, unit, method/version, source, phase_id, clip_id, timestamp interval, coverage/confidence, uncertainty_reason. Joint angle via vectors and clamped dot product; normalized coordinates need aspect correction; no physical speed/distance/COM without appropriate calibration. DTW monotonic within phase, bounded samples/window; mismatch => noncomparable. Avoid comparing left/right without mirror convention.
- `Finding`: finding_id, kind observation/interpretation/suggestion, rule_id/version, metric_refs/evidence_refs, severity, confidence, text, uncertainty. `Evidence`: clip_id, start/end_ms within duration, overlay geometry optional. Similarity formula versioned, separate from score. Four distinct numbers (Skill Score, Similarity Score, Progress, Drill Score, defined in [ADR-024](DECISIONS.md#adr-024)) each carry source, method, unit, version, coverage and a `null` + reason when not assessable; they are never merged or compared across versions. Rubric approved by coach, null score if insufficient coverage; Gemini cannot invent metrics or determine a rule is correct.
- Local vs server: device pose + Dart isolates when safe, Python reference implementations as golden contract. Compare both using fixtures, do not assume output parity across devices/delegates. Server verifies shape/limits/provenance of client data; client metrics not trusted for billing or public competition. Fallback on low-end/thermal state with consent, no automatic upload.
- S003 spike (23/12/2026, [báo cáo](../tests/evidence/SPEC-003/README.md)): engine `backend/app/modules/{pose,motion,analysis}` (không import FastAPI/Celery), hợp đồng `arty.pose_motion` v1 (nay v2, [ADR-034](DECISIONS.md#adr-034)) ở `tests/contract/`, spike Android ở `frontend/android/pose_spike` (chỉ include khi có `-Party.poseSpike=true`, app không dùng). MediaPipe Tasks gửi số liệu sử dụng về Google; trên Android thư viện gửi thêm quyền `INTERNET` và không bỏ được (bỏ thì inference lỗi). Python chạy không mạng; spike Android gỡ quyền và tắt mạng. Prompt 12 thử giữ thư viện nhưng bỏ đăng ký nơi gửi trên emulator (sự kiện bị từ chối trước khi lưu). Cách xử lý cho app còn mở, là một điều kiện phát hành của [ADR-010](DECISIONS.md#adr-010) (kiến trúc: Owner chọn phương án C ngày 24/12/2026). Spike Android có thêm bộ đổi màu libyuv ([ADR-028](DECISIONS.md#adr-028)), app không dùng; số đo ở [báo cáo Prompt 12](../tests/evidence/SPEC-003/prompt12-report.md).
- AI provider: schema constrained response, input metrics + selected evidence only, video context optional when permitted, cap duration/token/cost, cache keyed on consented owner+content hash+versions; no cross-user cache leak. Retry bounded, fallback deterministic reviewed templates. Check model ID, terms and paid-tier handling before live calls; no customer clips on unapproved free tier.

## 9. Accuracy validation (quality is a release gate)
- Build consented/license-cleared golden set with shooting variations, device/góc quay, lighting, clothing, occlusion, handedness. Split by person/session to avoid leakage; keep holdout locked. Start small, grow based on observed errors. Record label protocol + independent coach review, adjudicate disagreement; no fabricated data labels.
- Numerical unit tests with synthetic 90°/180° angles, timestamp alignment, nulls, normalization, VFR/rotation. Measure pose coverage/joint angle MAE vs reference annotation (only where reliable), phase timing error in ms, DTW error, precision/recall by error rule, abstention rate, disagreement, confidence calibration. Ball/skill precision/recall/confusion matrix in phase 4. Report sample sizes and uncertainty, device/cohort splits.
- Release thresholds proposed at S001/S003 and approved before scoring: initial investigation targets angle MAE ≤10° on reliable comparable 2D views, phase error ≤100ms on annotated clips, rule precision ≥0.85 for enabled findings, evidence timestamp correct in ≥95% audited findings; these are provisional and not claims. Report recall and coverage too, do not inflate precision by hiding all results. If insufficient labels or target fails, restrict supported conditions and disable claim/score. No general accuracy percentage or professional equivalence.

## 10. Security, privacy and reliability
ARTY kiểm tra phiên còn hiệu lực và quyền chủ sở hữu trên mỗi yêu cầu truy cập dữ liệu cá nhân. Xác thực, khôi phục và thu hồi phiên theo [S007](specs/SPEC-007-AUTH-PROFILE.md). Xóa tài khoản theo [S013](specs/SPEC-013-PRIVACY-DELETION.md).

Short-lived signed URLs (proposed 15min), private bucket, least privilege credentials, no sensitive logs, env secrets. Enforce quota before upload and actual size after, sandbox decode (no external protocols/network, resource/time cap, random temp dir), patch codec libs. Deny remote URL ingest. Protect jobs from replay/duplication. Verify webhook auth and replay IDs. Deletion tombstone prevents future access/results, revoke shares, delete artifacts/provider files, revoke sessions. Disclose backup lifecycle and legal billing retention. Consent version and rights check. Users can opt out of cloud AI and delete data. Production terms, privacy, minor policy, license and payment review gate. Draft retention values in DECISIONS/S013, not final policy.

## 11. Performance and load testing
Targets not measurements. Reference device/host to be pinned S001/S015: Android midrange 4–6 GB RAM and available iPhone, laptop/host CPU/RAM/disk/network explicitly logged; use release/profile builds. Initial targets: download <30 MB if feasible (record actual compressed split size), cold start <2s, warm <0.5s, normal RAM <150MB, analysis RAM <300MB, 60fps UI (120Hz optional), hardware decoder. No performance promise without device tests; model downloads lazy; no full video in RAM; limit native frame buffers; no per-frame Dart UI rebuild; release resources/thermal adapt. Measure peak RSS, frame timings/jank, time to report, battery/thermal, app size, background/reopen. Adjust targets via ADR if device constraints.

| Load profile | Proposed test |
|---|---|
| 100 simultaneous API users | Login/token verification mock, URL issue, job submit burst; p95 ordinary API <200ms and submit <500ms, 5xx <0.1% measured on pinned host with sample size |
| 100 direct uploads | 100 distinct consented synthetic clips up to 100MB; separately test provider network vs fake storage; resume, 413, orphan cleanup, API bytes not proxied |
| 100 analyses | 100 submits, bounded slots, no accepted job loss in scenario, no duplicate result/charge; report queue age and completion P50/P95 separately; do not promise all finish simultaneously |
| 500 history readers | Cursor pagination, pool bounded; observe p95 and error rate |
| 1000 queued jobs | Backpressure, recovery, fairness, retry; quota caps; fake provider first |
| Failure tests | Worker kill, Redis restart/loss, API restart, Gemini 429/timeout, DB pool exhaustion, cancel/delete race, disk/RAM limits, 24h soak |

Record Locust scripts, fixture distribution, provider mode, resource limits, run duration, throughput, percentile and error denominators. Cloud/provider canary with explicit spend approval; fake tests do not certify provider performance. 99.9% availability is future commercial SLO target, measure over defined window, not guaranteed single host. RPO/RTO targets after restore drill (proposal RPO 24h, RTO 4h at first beta, owner review).

## 12. Scale path / migration strategy

### Rust

Theo [ADR-022](DECISIONS.md#adr-022), chọn thư viện phù hợp trên nền tảng đang chạy. Khi thư viện thiếu một quy tắc nghiệp vụ, viết phần quy tắc đó bằng ngôn ngữ hiện có trước. Kiểm tra độ đúng, license, khả năng đóng gói và chi phí chạy. Không có mốc tự động chuyển sang Rust.

| SPEC | Cách làm trước | Dữ liệu giúp quyết định sau này |
|---|---|---|
| S003 · Tư thế | MediaPipe và phép toán theo mảng bằng [NumPy](https://numpy.org/doc/stable/user/basics.broadcasting.html) cho bản Python. Giữ lựa chọn native theo ADR-010; engine chuyển động Dart trong app (`frontend/lib/features/motion`, [ADR-029](DECISIONS.md#adr-029)) khớp bản Python trên ca dùng chung; app chỉ gọi nó trong bản thử [ADR-033](DECISIONS.md#adr-033), mặc định tắt. | Đo riêng giải mã, nhận diện và tính góc. Phân biệt thời gian chạy model với tính toán của ARTY. |
| S004 · Đồng bộ | Dùng [DTAIDistance bản C](https://dtaidistance.readthedocs.io/en/latest/) để tìm [đường căn chỉnh](https://dtaidistance.readthedocs.io/en/latest/modules/dtw.html) theo từng giai đoạn. S006 phát lại theo cặp mốc thời gian. | So sai lệch mốc, thời gian và RAM theo số mẫu và độ rộng cửa sổ. |
| S016–S017 · Chuyển động nâng cao | Tái dùng dữ liệu S003–S004, ưu tiên NumPy và [SciPy](https://docs.scipy.org/doc/scipy/reference/signal.html) cho xử lý tín hiệu. | Kiểm tra biến dạng mốc sau lọc. Chỉ xét tối ưu phép tính riêng còn tốn tài nguyên sau khi xử lý theo mảng. |
| S020 · Theo dõi bóng | Đánh giá model và thư viện có license phù hợp khi có dữ liệu. | Tách lỗi nhận diện và thời gian suy luận khỏi chi phí ghép quỹ đạo. |
| S023 · Camera trực tiếp | [MediaPipe LIVE_STREAM](https://developers.google.com/edge/mediapipe/solutions/vision/pose_landmarker?hl=en) trên điện thoại, xử lý tại máy. | Đo từ camera đến phản hồi, tách thời gian model, tính toán và hiển thị. Theo dõi mất khung hình, nhiệt và pin trên máy thật. |

**Giữ khả năng thay thuật toán.** S003 trả `PoseSequence`, `MetricObservation` và `PhaseInterval` theo mục 8. S004 nhận hai chuỗi, trả cặp `A_ms ↔ B_ms` và trạng thái có thể so sánh. Giữ phiên bản, đơn vị, mốc theo PTS, khoảng thiếu dữ liệu và độ tin cậy. API, UI và dữ liệu lưu trữ dùng các kiểu của ARTY. Giới hạn kiểu dữ liệu riêng của thư viện bên trong adapter.

**Ước tính lợi ích trước khi viết lại.** Với các bước tuần tự, nếu tổng thời gian là `T`, bước cần tối ưu mất `t` và nhanh lên `k` lần, thời gian tiết kiệm tối đa dự kiến là `t × (1 − 1/k)` trước chi phí tích hợp. Ví dụ giả định, trong 10 giây xử lý, bước 0,5 giây nhanh gấp 5 chỉ tiết kiệm 0,4 giây (4%). Khi các bước chạy song song, đo trực tiếp thời gian người dùng chờ. Không cộng các phân vị p95 của từng bước.

**Điều kiện đề xuất Rust.** Dùng số đo từ SPEC liên quan để chỉ ra mục tiêu chưa đạt, phần tính toán riêng gây ra vấn đề và giới hạn của thư viện hiện có. Nếu nguyên nhân là hàng đợi, mạng, model hoặc giải mã, xử lý đúng bước đó. Nếu đủ căn cứ sau MVP, đề xuất thử riêng hàm bị chậm qua [PyO3](https://pyo3.rs/main/) cho worker hoặc thư viện native cho thiết bị cần dùng. So cùng dữ liệu, thiết bị và phiên bản model, tính cả chi phí truyền dữ liệu, bộ nhớ, đóng gói và bảo trì. Chỉ đề xuất đưa vào sản phẩm khi kết quả đạt sai số của SPEC, giữ nguyên trạng thái thiếu dữ liệu và cải thiện mục tiêu thực tế. Giữ cách cũ để quay lại. Quyết định tách dịch vụ độc lập với lựa chọn ngôn ngữ.

### Capacity and deployment

Capacity decisions from active concurrency, request mix, upload bytes, video minutes/hour, queue age, provider quota, CPU/RAM, database pool/locks and cost/usable report; never from registered user count alone. Example 100 jobs / 5 slots / 15s each = theoretical 300s, excluding quota/overhead; profile actual processing before sizing.

| Signal (illustrative trigger, tune after baseline) | Action |
|---|---|
| API p95 misses SLO for repeated peak windows, API CPU high, DB not bottleneck | Add stateless Uvicorn instances, load balance, keep pool budget across instances |
| Queue age exceeds chosen UX target repeatedly and workers saturated | Separate CPU/video and provider queues, increase slots only within RAM/GPU/quota; scale workers horizontally |
| Provider 429 or spend near cap | Global limiter, admission control, batch/cache eligible, negotiate quota/alternative provider; not faster HTTP framework |
| DB pool/slow query saturation | Explain/analyze, indexes, pool sizing, read replicas only after measurement |
| Native battery/thermal/jank | Adaptive FPS/resolution/clip limits, background isolation, optional server fallback with consent |
| Custom computation still misses its target after library optimization | Follow the [Rust evaluation criteria](#rust) for the affected function. |
| Independent scaling/release boundaries proven | Extract module behind versioned API/event; shadow traffic or dual-read validation, migrate data with reconciliation/rollback, no big-bang rewrite |

API stateless, job/event schema versioned, domain interfaces independent. Add service only by ADR and test contracts. Production rollout: migrations expand, canary, monitor, rollback binaries/config/model, handle irreversible schema changes separately. Backup/restore and failure drills before paid launch; alert on oldest queued job, outbox lag, retry, duplicate settlement attempts, latency, storage growth, quota/cost and error rates. No Kubernetes until deployment complexity demands it.

## 13. Official technical references (verify pinned versions before coding)
- FastAPI background tasks: https://fastapi.tiangolo.com/tutorial/background-tasks/
- Celery Redis behavior: https://docs.celeryq.dev/en/stable/getting-started/backends-and-brokers/redis.html
- R2 object upload: https://developers.cloudflare.com/r2/objects/upload-objects/ and https://developers.cloudflare.com/r2/api/s3/presigned-urls/
- MediaPipe Pose: https://developers.google.com/edge/mediapipe/solutions/vision/pose_landmarker
- Flutter Pigeon: https://docs.flutter.dev/interop/pigeon
- Gemini models/video/terms/pricing (reverify at S005): https://ai.google.dev/gemini-api/docs/models ; https://ai.google.dev/gemini-api/docs/video-understanding ; https://ai.google.dev/gemini-api/terms ; https://ai.google.dev/gemini-api/docs/pricing

FastAPI/Celery separation, R2 direct upload, native pose modes and Pigeon integration checked against official docs at drafting. Exact package/model compatibility, pricing, legal policies, server capacity and device performance still unverified until spikes and release tests.
