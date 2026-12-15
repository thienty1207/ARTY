# ARTY — Status / Continuation

**15/12/2026 · Phase 1 (PoC) · Chưa có SPEC đang triển khai.**

**Bước kế tiếp** là [SPEC-001 · Foundation](specs/SPEC-001-FOUNDATION.md), không phụ thuộc SPEC khác. Khi owner giao triển khai, kiểm tra Docker Compose với container Linux, đối chiếu Python 3.12 và 3.14 cùng thư viện video và xác minh Flutter trước khi khóa phiên bản. S001 dùng adapter giả lập, chưa cần dịch vụ trả phí hoặc tài khoản store.

**Bàn giao hiện tại** · Codex đã kết thúc phần cập nhật tài liệu. Claude Code tiếp nhận để đọc và đối chiếu. Chưa giao quyền sửa checkout cho phiên tiếp theo.

**Tiến độ** 0/26 SPEC DONE, 0/50 chức năng và 0/6 nghiệp vụ đã được kiểm chứng. Repo đang ở giai đoạn tài liệu. Chưa có ứng dụng chạy được, CI, ảnh nghiệm thu, số đo hiệu năng hay kết quả kiểm chứng model.

## Resume instructions
Theo [START-HERE](../START-HERE.md) và [AGENTS](../AGENTS.md). Xem phần đầu, [bảng theo dõi](#spec-tracker), bằng chứng và [bàn giao gần nhất](#handoff-log). Tra [INDEX](specs/INDEX.md) để xác định phụ thuộc. Chỉ một SPEC đang triển khai. Các phụ thuộc phải DONE trước khi phát hành SPEC liên quan. Thử nghiệm độc lập chỉ được ghi là R&D.

[ADR-022](DECISIONS.md#adr-022) prioritizes suitable libraries. No SPEC currently requires custom Rust. S003/S004 record stage timings, S015 evaluates the complete workflow and S023 measures live feedback on the device. Follow the [decision criteria](ARCHITECTURE.md#rust) if a measured gap remains.

## Cách cập nhật

1. Khi bắt đầu làm một SPEC, ghi mã đang thực hiện ở đầu file và chuyển dòng tương ứng sang `IN_PROGRESS`. Tạo [báo cáo](../tests/EVIDENCE-TEMPLATE.md) khi có công việc thực tế. Liên kết tương đối từ đây dùng dạng `../tests/evidence/SPEC-NNN/README.md`.
2. Ghi kết quả theo từng ID trong báo cáo. Cột Tests ghi `NOT RUN` khi chưa chạy, sau đó ghi số lượng theo kết quả thực tế, ví dụ `2 PASS, 1 FAIL, 1 NOT RUN`. Thiếu môi trường thì ghi nguyên nhân và điều kiện gỡ. Không đánh dấu PASS cho phần chưa chạy.
3. Có bản chạy và bằng chứng để duyệt thì dùng `IN_REVIEW`. Dòng UI dùng bảng bên dưới. Duyệt UI và nghiệm thu toàn SPEC là hai quyết định riêng. Khi có ngoại lệ do owner duyệt, ghi ngày, phạm vi và kết quả thực tế. SPEC có UI luôn cần owner duyệt giao diện.
4. Khi kết phiên, đồng bộ phần đầu, dòng theo dõi và thêm một dòng lịch sử. Ghi ngày, SPEC, phần đã làm, file, commit hoặc thay đổi chưa commit, bằng chứng, blocker và bước tiếp theo. Khi đếm mã F/B, chỉ tính mỗi mã một lần. F28 phải có cả S004 và S006. Giữ nguyên lịch sử.
5. Khi đổi agent, ghi trong cùng dòng bàn giao tên agent phụ trách, phạm vi file, nhánh và HEAD tại thời điểm kiểm tra, thay đổi local còn lại, kết quả kiểm tra, bằng chứng, blocker và bước tiếp theo. Ghi rõ ai nhận quyền sửa checkout hoặc chỉ nhận để đọc. Agent tiếp quản đối chiếu với Git theo [CONVENTIONS](CONVENTIONS.md) trước khi sửa.

| State | Meaning |
|---|---|
| PLANNED | Not started |
| IN_PROGRESS | Work started, not yet fully verified |
| BLOCKED | External dependency or test prevents completion |
| IN_REVIEW | Implementation/test evidence available, awaits owner approval |
| DONE | Acceptance verified or explicit exception recorded, required UI approval obtained, and owner accepted the SPEC |
| DEFERRED | Owner-approved postponement; scope still traceable |


## UI review status

| State | Meaning |
|---|---|
| NOT STARTED | UI work/evidence has not started for a SPEC expected to change UI |
| PENDING OWNER REVIEW | Screenshot and preview evidence exist; waiting for owner approval |
| APPROVED | Owner approved the UI; record date/evidence in handoff before DONE |
| N/A | SPEC has no UI changes; revise if scope adds UI |

A UI SPEC may be DONE only when UI review is APPROVED and other acceptance criteria pass.

## SPEC tracker
| ID | Phase | SPEC | State | Tests | Evidence/commit | UI review |
|---|---:|---|---|---|---|---|
| S001 | 1 | <a name="s001"></a>[FOUNDATION](specs/SPEC-001-FOUNDATION.md) | PLANNED | NOT RUN | [Đã kiểm tra công cụ, chưa chạy app](#handoff-log) | NOT STARTED |
| S002 | 1 | <a name="s002"></a>[VIDEO-INPUT](specs/SPEC-002-VIDEO-INPUT.md) | PLANNED | NOT RUN | — | NOT STARTED |
| S003 | 1 | <a name="s003"></a>[POSE-MOTION](specs/SPEC-003-POSE-MOTION.md) | PLANNED | NOT RUN | — | N/A |
| S004 | 1 | <a name="s004"></a>[MOTION-COMPARISON](specs/SPEC-004-MOTION-COMPARISON.md) | PLANNED | NOT RUN | — | NOT STARTED |
| S005 | 1 | <a name="s005"></a>[EVIDENCE-FEEDBACK](specs/SPEC-005-EVIDENCE-FEEDBACK.md) | PLANNED | NOT RUN | — | NOT STARTED |
| S006 | 1 | <a name="s006"></a>[REVIEW-PLAYER](specs/SPEC-006-REVIEW-PLAYER.md) | PLANNED | NOT RUN | — | NOT STARTED |
| S007 | 2 | <a name="s007"></a>[AUTH-PROFILE](specs/SPEC-007-AUTH-PROFILE.md) | PLANNED | NOT RUN | — | NOT STARTED |
| S008 | 2 | <a name="s008"></a>[DIRECT-UPLOAD](specs/SPEC-008-DIRECT-UPLOAD.md) | PLANNED | NOT RUN | — | NOT STARTED |
| S009 | 2 | <a name="s009"></a>[ASYNC-ANALYSIS-JOBS](specs/SPEC-009-ASYNC-ANALYSIS-JOBS.md) | PLANNED | NOT RUN | — | NOT STARTED |
| S010 | 2 | <a name="s010"></a>[CAPTURE](specs/SPEC-010-CAPTURE.md) | PLANNED | NOT RUN | — | NOT STARTED |
| S011 | 2 | <a name="s011"></a>[SCORING-HIGHLIGHTS](specs/SPEC-011-SCORING-HIGHLIGHTS.md) | PLANNED | NOT RUN | — | NOT STARTED |
| S012 | 2 | <a name="s012"></a>[HISTORY-PROGRESS](specs/SPEC-012-HISTORY-PROGRESS.md) | PLANNED | NOT RUN | — | NOT STARTED |
| S013 | 2 | <a name="s013"></a>[PRIVACY-DELETION](specs/SPEC-013-PRIVACY-DELETION.md) | PLANNED | NOT RUN | — | NOT STARTED |
| S014 | 2 | <a name="s014"></a>[ENTITLEMENTS-BILLING](specs/SPEC-014-ENTITLEMENTS-BILLING.md) | PLANNED | NOT RUN | — | NOT STARTED |
| S015 | 2 | <a name="s015"></a>[MVP-RELEASE-GATE](specs/SPEC-015-MVP-RELEASE-GATE.md) | PLANNED | NOT RUN | — | N/A |
| S016 | 3 | <a name="s016"></a>[ADVANCED-MOTION](specs/SPEC-016-ADVANCED-MOTION.md) | PLANNED | NOT RUN | — | NOT STARTED |
| S017 | 3 | <a name="s017"></a>[PRO-OVERLAY-SIMILARITY](specs/SPEC-017-PRO-OVERLAY-SIMILARITY.md) | PLANNED | NOT RUN | — | NOT STARTED |
| S018 | 3 | <a name="s018"></a>[REFERENCE-LIBRARY](specs/SPEC-018-REFERENCE-LIBRARY.md) | PLANNED | NOT RUN | — | NOT STARTED |
| S019 | 3 | <a name="s019"></a>[PLAYER-INSIGHTS-REPORTS](specs/SPEC-019-PLAYER-INSIGHTS-REPORTS.md) | PLANNED | NOT RUN | — | NOT STARTED |
| S020 | 4 | <a name="s020"></a>[SKILL-CLASSIFICATION-BALL](specs/SPEC-020-SKILL-CLASSIFICATION-BALL.md) | PLANNED | NOT RUN | — | NOT STARTED |
| S021 | 4 | <a name="s021"></a>[PERSONAL-TRAINING](specs/SPEC-021-PERSONAL-TRAINING.md) | PLANNED | NOT RUN | — | NOT STARTED |
| S022 | 4 | <a name="s022"></a>[AI-COACH-CHAT](specs/SPEC-022-AI-COACH-CHAT.md) | PLANNED | NOT RUN | — | NOT STARTED |
| S023 | 5 | <a name="s023"></a>[LIVE-COACHING](specs/SPEC-023-LIVE-COACHING.md) | PLANNED | NOT RUN | — | NOT STARTED |
| S024 | 5 | <a name="s024"></a>[CHALLENGES-ACHIEVEMENTS](specs/SPEC-024-CHALLENGES-ACHIEVEMENTS.md) | PLANNED | NOT RUN | — | NOT STARTED |
| S025 | 5 | <a name="s025"></a>[SHARE-COMPARISON](specs/SPEC-025-SHARE-COMPARISON.md) | PLANNED | NOT RUN | — | NOT STARTED |
| S026 | 5 | <a name="s026"></a>[SCALE-READINESS](specs/SPEC-026-SCALE-READINESS.md) | PLANNED | NOT RUN | — | N/A |

## Known blockers / unresolved decisions
- Ngày 15/12/2026, máy Windows đã có Flutter 3.50.3, Dart 3.14.3 và Android SDK với Build Tools 36.0.0. Các giấy phép Android SDK đã được chấp nhận. Máy đã cấu hình trình giả lập API 37, nhưng ADB không thấy thiết bị kết nối lúc kiểm tra. Chưa tìm thấy Docker CLI trên PATH. Cần xác minh Docker Compose và container Linux cho backend trước khi chạy các dịch vụ của S001.
- [ADR-021](DECISIONS.md#adr-021) settles auth in FastAPI/PostgreSQL. S001 uses a fake adapter. Configure email delivery, session lifetimes and recovery limits in S007. Firebase remains excluded.
- S003 still needs a Python/native comparison and owner decision under ADR-010. Choosing FastAPI for the server does not decide where pose estimation runs on each device.
- Check macOS/Xcode signing access and whether the Google Play account is subject to closed testing early. See [S015](specs/SPEC-015-MVP-RELEASE-GATE.md).
- No approved golden dataset, HLV rubric or measured quality. SPEC-005 có thể kiểm thử logic bằng fixture tổng hợp; nghiệm thu nhận xét lỗi thực tế bị BLOCKED khi thiếu rubric, dữ liệu phù hợp hoặc đánh giá của HLV. Do not enable error claims or scored feedback before validation.
- No provider keys, storage credentials, billing setup or verified cost plan supplied. Use fake adapters; do not create paid resources.
- License/reference library, commercial privacy/retention/age policy, pricing/entitlements and app store release not approved yet. See DECISIONS.
- 100 concurrent uploads/analysis submissions, 60 FPS and other targets are not tested. No user capacity guarantees.

## Handoff log
| Date | Work | Evidence | Next |
|---|---|---|---|
| 14/12/2026 | Created documentation baseline; crosswalk 50+6 and 26 planned SPEC | Markdown files only | S001 |
| 14/12/2026 | Read all 37 Markdown files; aligned docs directory to README; clarified PoC comparison/player, overlay, single-video scope, pipeline decision gate, and HLV evidence blocker | Internal Markdown links checked; no implementation tests run (documentation-only changes); HEAD `aab3bb4880c001ff459c6d158f4ce5318fc3373f` | Resolve proposed decisions when needed; begin S001 |
| 14/12/2026 | Added approved debug-only UI Preview workflow to docs and SPEC gates | UI-REVIEW.md; screenshots, LAN, Hot Reload and owner approval acceptance defined; implementation/tests NOT RUN | Start S001 preview scaffold and verify commands on pinned SDK |
| 14/12/2026 | Removed Firebase from the selected stack after owner correction; made identity provider an open decision before S007 | ADR-020 accepted; architecture, README, S001 and S007 updated; Markdown links checked; no app tests run | Compare identity provider options before starting S007 |
| 15/12/2026 | No active SPEC. Retained Flutter/Dart and FastAPI/Python. Owner approved ARTY-managed auth in ADR-021. Updated root/backend READMEs, DECISIONS, ARCHITECTURE, DESIGN, STATUS and S001/S007/S009/S013/S015. | HEAD `aab3bb4`, docs uncommitted. App tests and builds NOT RUN because no app scaffold exists. | Start S001 compatibility and local setup. Plan for S003 pose comparison, S005 coach evidence and S015 store lead time. |
| 15/12/2026 | No active SPEC. Clarified uv, Alembic, Python candidates and when to evaluate Rust in the root/backend READMEs, ARCHITECTURE, S001 and STATUS. | HEAD `aab3bb4`, documentation only. Reviewed upstream support. Compatibility, builds and benchmarks NOT RUN. | S001 compares CPython 3.12 and 3.14 with the Linux dependencies before pinning. No Rust module scheduled. |
| 15/12/2026 | No active SPEC. Recorded owner direction in ADR-022. Updated README, DECISIONS, ARCHITECTURE, STATUS and S001/S003/S004/S015/S016/S023. | HEAD `aab3bb4`, documentation only. Application tests and benchmarks NOT RUN because no implementation exists. The timing example is illustrative. | Begin S001 with the existing Flutter and Python stack. ADR-010 remains open for the S003 pipeline choice. |
| 15/12/2026 | Documentation handoff, no active SPEC. Added START-HERE, CONVENTIONS and EVIDENCE-TEMPLATE. Aligned entry points, S001 deliverables and progress links for all SPECs. | Base `aab3bb4`. Checked the 41 Markdown files, internal links and anchors, 56 scope mappings, 26 SPEC dependencies, 73 acceptance IDs and 22 ADR entries. App builds and tests NOT RUN because no implementation exists. | S001 step 1. Git, uv and Brave were located on the development host. Flutter, adb and Docker were absent from the shell PATH. Check the SDK and container setup before locking versions. |
| 15/12/2026 | No active SPEC. Installed Flutter stable 3.50.3 with Dart 3.14.3 at `C:\src\flutter`; added `C:\src\flutter\bin` to the user PATH. | `flutter --version`, `dart --version` and `flutter doctor -v` run on Windows 11. Flutter/Dart pass; Android SDK and Chrome are unavailable, Edge is detected, and the Visual Studio C++ workload components are incomplete. `adb` and Docker are not on PATH. App build NOT RUN; no app scaffold exists. | Restart the terminal to load PATH. Continue S001 compatibility checks; configure Android SDK before Android builds. Flutter web-server preview can use Edge or Brave. |
| 15/12/2026 | Owner completed Android Studio and Android SDK setup after the prior environment check. Flutter stable 3.50.3/Dart 3.14.3 remain available; Android Studio 2026.2.3.6 and Android SDK Build Tools 36.0.0 are installed, and one API 37 emulator is configured. | `flutter doctor -v`: Android toolchain PASS and all Android licenses accepted. `adb.exe` version 1.0.41 is present (not on PATH); `adb devices -l` reports no connected device. `flutter devices` detects Windows/Edge; `flutter emulators` lists Medium Phone API 37. Chrome is not detected; Visual Studio C++ components are incomplete for Windows desktop only. App build/tests NOT RUN because no app scaffold exists. | Root and frontend READMEs remain accurate; they defer runnable app commands until S001 creates the scaffold. Continue S001 compatibility and local environment checks; start the emulator when Android runtime testing begins. |
| 15/12/2026 | Codex · Chưa có SPEC active. Owner duyệt quy tắc phối hợp trong AGENTS.md, docs/CONVENTIONS.md và docs/STATUS.md. | Rà soát tại `main` / `7e740fb` cùng thay đổi Android chưa commit lúc đó. Đã đối chiếu 42 file Markdown gồm 1 bản bàn giao riêng, 26 SPEC, 56 mã F/B và 73 mã nghiệm thu. Build và test app NOT RUN vì chưa có khung ứng dụng. | Claude Code đọc quy tắc và đối chiếu Git, chưa nhận quyền sửa. Bản bàn giao riêng giữ local. Chờ owner giao S001, cần kiểm tra Docker Compose cho backend. |
