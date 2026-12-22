# SPEC-027 — Training Session

**Phase 2:** MVP thương mại – Ra mắt bản dùng thử<br>
**Trạng thái:** [S027 · tiến độ và bằng chứng](../STATUS.md#s027) · `PLANNED`, chưa triển khai<br>
**Traceability:** F51 (mã mở rộng theo [ADR-024](../DECISIONS.md#adr-024); không thuộc 50 F + 6 B của PDF gốc)<br>
**Phụ thuộc:** [SPEC-005-EVIDENCE-FEEDBACK.md](SPEC-005-EVIDENCE-FEEDBACK.md); [SPEC-007-AUTH-PROFILE.md](SPEC-007-AUTH-PROFILE.md); [SPEC-009-ASYNC-ANALYSIS-JOBS.md](SPEC-009-ASYNC-ANALYSIS-JOBS.md); [SPEC-011-SCORING-HIGHLIGHTS.md](SPEC-011-SCORING-HIGHLIGHTS.md); [SPEC-012-HISTORY-PROGRESS.md](SPEC-012-HISTORY-PROGRESS.md)

**Điểm vào giao diện (Prompt 09, [ADR-026](../DECISIONS.md#adr-026)):** tab **Training** mở màn nền: trạng thái rỗng dẫn tới Analyze ở release, buổi tập mẫu ở debug. Không sinh buổi tập, không lưu tiến độ.

> Mọi nội dung dưới đây là **đặc tả đề xuất**. Owner đã duyệt phạm vi và hướng sản phẩm ([ADR-024](../DECISIONS.md#adr-024)); tên trường, endpoint, ngưỡng hiệu năng và UI chi tiết chỉ trở thành hợp đồng khi SPEC này được triển khai và nghiệm thu. Chưa có dòng mã nào được viết.

## 1. Mục tiêu và phạm vi
Chuyển kết quả phân tích đã được xác thực thành **một buổi tập cụ thể** mà người dùng có thể bắt đầu ngay: danh sách bài tập có thứ tự, lý do từng bài gắn với bằng chứng, tiêu chí cần đạt, tiến độ lưu bền, tạm dừng và tiếp tục.

- F51: Buổi tập từ kết quả phân tích (đề xuất, sắp thứ tự, bắt đầu, tạm dừng, tiếp tục, nghỉ/để sau, tổng kết)

**Phân biệt với S021.** S027 quản lý **một buổi tập**. [S021](SPEC-021-PERSONAL-TRAINING.md) quản lý kế hoạch dài hạn: mục tiêu tuần và điều chỉnh giáo án qua nhiều buổi. S021 đọc dữ liệu session và attempt do S027/S028 tạo; S027 không biết về plan dài hạn.

**S027 không được phụ thuộc** vào S019, S020, S021 hoặc S022. Phân loại kỹ thuật tự động (S020), báo cáo (S019) và chat (S022) là Phase 3–4. MVP chỉ cần kỹ năng đã biết từ phân tích (`skill`) và catalog bài tập đã duyệt.

Ngoài phạm vi: nộp clip và chấm bài ([S028](SPEC-028-DRILL-ASSESSMENT-RETRY.md)); giáo án tuần và điều chỉnh dài hạn (S021); upload (S008); lịch sử tổng hợp (S012 lưu, S027 ghi sự kiện); giá và hạn mức (S014); soạn nội dung bài tập (cần HLV, ngoài phần mềm).

## 2. Input / output và hợp đồng

### 2.1 Input
| Input | Nguồn | Ghi chú |
|---|---|---|
| `owner_id` | Phiên đã xác thực ([S007](SPEC-007-AUTH-PROFILE.md), [ADR-021](../DECISIONS.md#adr-021)) | Không nhận từ client |
| `analysis_id` | [S009](SPEC-009-ASYNC-ANALYSIS-JOBS.md) `GET /v1/analyses/{id}` | Chỉ phân tích ở trạng thái SUCCEEDED/PARTIAL của chính chủ |
| `skill` | Kết quả phân tích | MVP: `shooting_basic` |
| Validated findings + evidence references | [S005](SPEC-005-EVIDENCE-FEEDBACK.md), [S011](SPEC-011-SCORING-HIGHLIGHTS.md) | Chỉ finding có rule đã duyệt; quan sát thử nghiệm không sinh bài tập |
| Mục tiêu người dùng | [S007](SPEC-007-AUTH-PROFILE.md) (F08) | Tùy chọn; chỉ để sắp thứ tự, không thêm bài |
| Drill catalog đã duyệt | Catalog có version, người duyệt, nguồn chuyên môn, license | Do HLV duyệt; **chưa tồn tại**, xem mục 3 |
| `rubric_version` | Drill catalog / [S011](SPEC-011-SCORING-HIGHLIGHTS.md) | Mỗi bài gắn đúng một version |
| Attempt trước (nếu có) | [S028](SPEC-028-DRILL-ASSESSMENT-RETRY.md) qua hợp đồng nội bộ ở 2.4 | Chỉ để hiển thị kết quả trước; không bắt buộc |

### 2.2 Output: Training Session (có version)
| Trường | Ý nghĩa |
|---|---|
| `session_id` | UUID opaque |
| `owner_id` | Chủ sở hữu, mọi truy vấn scope theo trường này |
| `source_analysis_id` | Phân tích sinh ra buổi tập |
| `skill` | Kỹ năng |
| `title`, `objective` | Văn bản hiển thị; `objective` mô tả mục tiêu quan sát được, không hứa kết quả |
| `status` | Xem state machine 2.5 |
| `ordered_drills[]` | Danh sách bài đã sắp thứ tự (2.3) |
| `progress` | `{completed, total, skipped, deferred}`; tính từ `ordered_drills`, không lưu độc lập |
| `created_at`, `started_at`, `completed_at`, `updated_at` | UTC ISO-8601; `null` khi chưa xảy ra |
| `version` | Số nguyên tăng dần, dùng cho optimistic concurrency |
| `schema_version`, `catalog_version` | Phiên bản định dạng và catalog tại lúc tạo |

### 2.3 Mỗi bài tập (drill trong session)
| Trường | Ý nghĩa |
|---|---|
| `drill_id` | ID bài trong catalog (ổn định giữa các session) |
| `title`, `objective`, `instructions[]`, `common_mistakes[]` | Nội dung hướng dẫn từ catalog |
| `reason` | Vì sao bài này nằm trong buổi (văn bản dựng từ finding, không do LLM tự bịa) |
| `evidence_ids[]` | Tham chiếu tới evidence/finding trong phân tích nguồn; bắt buộc ít nhất một |
| `demonstration_asset_id` | Video hoặc hình minh họa hợp lệ; `null` => dùng fallback văn bản (T09) |
| `assessment_criteria[]` | Tiêu chí hiển thị **trước khi** làm bài |
| `rubric_version`, `target_definition` | Đích cần đạt do rubric của bài định nghĩa; **không** mặc định 80/100 hay 85/100 |
| `completion_status` | `not_started`, `in_progress`, `completed`, `needs_retry`, `skipped`, `deferred`, `insufficient_data` |
| `attempt_count`, `latest_result`, `best_compatible_result` | Tóm tắt từ S028; `best_compatible_result` chỉ so các kết quả cùng `rubric_version` và cùng điều kiện |

Không lưu video thô trong database. Chỉ lưu ID và tham chiếu tới object do [S008](SPEC-008-DIRECT-UPLOAD.md) quản lý.

### 2.4 API và hợp đồng module (đề xuất)
Base `/v1`, lỗi theo [error envelope trong ARCHITECTURE](../ARCHITECTURE.md#6-api-contract). Mọi thao tác ghi cần `Idempotency-Key`; mọi thao tác đổi trạng thái cần `expected_version`.

| Endpoint | Hành vi |
|---|---|
| `POST /v1/training-sessions` `{analysis_id}` | Tạo (hoặc trả lại) session đề xuất từ analysis. Cùng `Idempotency-Key` hoặc cùng `(owner_id, analysis_id, catalog_version)` trả về session đã có, không tạo trùng |
| `GET /v1/training-sessions/{id}`, `GET /v1/training-sessions?cursor=` | Đọc session / danh sách của chính chủ. Người khác nhận 404 |
| `POST /v1/training-sessions/{id}/transitions` `{to, expected_version}` | Đổi trạng thái hợp lệ (`start`, `pause`, `resume`, `defer`, `dismiss`, `finish`) |
| `POST /v1/training-sessions/{id}/drills/{drill_id}/status` `{to: skipped|deferred|in_progress}` | Người dùng bỏ qua, để sau hoặc bắt đầu bài. Không có giá trị `completed` ở đây |
| `GET /v1/training-sessions/{id}/summary` | Tổng kết (T12) |

Hợp đồng nội bộ cho S028 (S027 **không** gọi S028): `record_drill_result(session_id, drill_id, attempt_id, outcome, result_version)`. Chỉ một kết quả có `outcome` hợp lệ từ S028 mới được chuyển bài sang `completed`. Gọi lặp cùng `attempt_id` không đổi gì (T10).

Dữ liệu mới (xem ARCHITECTURE mục 7 khi cập nhật): `training_sessions`, `session_drills` (khóa `(session_id, drill_id)`), tham chiếu `drill_catalog_version`. Mọi bảng có `owner_id` và chỉ mục `(owner_id, created_at)`.

### 2.5 State machine
```mermaid
stateDiagram-v2
  [*] --> PROPOSED
  PROPOSED --> ACTIVE: start
  PROPOSED --> DISMISSED: dismiss
  ACTIVE --> PAUSED: pause
  PAUSED --> ACTIVE: resume
  ACTIVE --> DEFERRED: defer
  PAUSED --> DEFERRED: defer
  DEFERRED --> ACTIVE: resume
  ACTIVE --> COMPLETED: finish
  COMPLETED --> [*]
  DISMISSED --> [*]
```
- `COMPLETED` chỉ khi mọi bài bắt buộc ở `completed`, `skipped` hoặc `insufficient_data` và người dùng chủ động chọn kết thúc, hoặc khi người dùng kết thúc sớm (khi đó bài chưa xong giữ nguyên trạng thái, không bị đánh dấu hoàn thành).
- Chuyển trạng thái không hợp lệ trả `409 invalid_transition`; sai `expected_version` trả `409 version_conflict` kèm bản hiện tại.
- Một session đã `COMPLETED`/`DISMISSED` là bất biến; muốn tập lại tạo session mới từ analysis (nếu catalog đổi) hoặc dùng "tập lại bài" trong S028.

## 3. Quy tắc triển khai
- **Không finding hợp lệ thì không có bài.** Không tạo bài "cho đầy đủ", không dùng bài mặc định (T03). Nếu catalog không có bài tương ứng với finding, bỏ qua finding đó và ghi `unmapped_finding` trong log kỹ thuật, không trong UI như một bài giả.
- **Không có catalog đã duyệt thì không có bài.** Catalog chưa được HLV duyệt => tính năng tắt bằng feature flag; S027 vẫn kiểm thử logic bằng catalog **tổng hợp** đánh dấu `synthetic`, không bao giờ hiển thị cho người dùng thật.
- Mỗi bài trỏ tới evidence và lý do (T02). Lý do dựng từ finding và rule đã duyệt; LLM chỉ được diễn đạt lại văn bản, không thêm số liệu.
- Không tự tăng khối lượng khi thiếu dữ liệu: số bài tối đa cố định theo cấu hình catalog, không tăng theo "độ yếu". Không gợi ý tập khi đau/chóng mặt; hiển thị cảnh báo dừng và tìm chuyên gia, không chẩn đoán y tế.
- Người dùng luôn được nghỉ, để sau, bỏ qua bài và xem lại hướng dẫn. Không khóa app khi chưa tập.
- Tiến độ là **sự thật phía server**, có cache cục bộ (Drift). Thao tác offline xếp hàng kèm idempotency key và `expected_version`; mất mạng rồi retry không làm mất hoặc nhân đôi tiến độ (T08).
- `ordered_drills` sắp theo mức ưu tiên do rule định nghĩa (ví dụ severity × confidence), ghi lý do thứ tự; không dùng độ giống cầu thủ nổi tiếng để xếp hạng.
- Khi phân tích nguồn bị xóa ([S013](SPEC-013-PRIVACY-DELETION.md)), session giữ phần không chứa dữ liệu bị xóa và đánh dấu `source_removed`; không hiển thị evidence đã xóa.
- Authorization: mọi truy vấn lọc `owner_id`; ID đoán được không cho thấy tồn tại (404 thay 403).
- Privacy: log chỉ ghi ID và mã lỗi; không ghi nội dung hồ sơ, đường dẫn, URL ký, tên file. Không gửi gì tới nhà cung cấp AI từ S027 ngoài phần diễn đạt tùy chọn có consent.
- Hiệu năng (đề xuất, **chưa đo**): tạo session không chạy video/AI nặng, hoàn tất trong một giao dịch; mục tiêu p95 do S015 đo trên profile phát hành. Không cam kết con số trước khi có số đo.
- Migration: expand → migrate → contract, tương thích ngược. Rollback: tắt feature flag, giữ dữ liệu đọc được, bỏ giao diện Training; không xóa bảng khi còn dữ liệu người dùng.

## 4. Acceptance tests
Mỗi test chạy với adapter giả (auth, storage, AI) và dữ liệu tổng hợp theo [AGENTS](../../AGENTS.md#2-implementation-standards).

| Test ID | Given | When | Then |
|---|---|---|---|
| S027-T01 | User A có analysis SUCCEEDED với ≥1 finding hợp lệ khớp catalog tổng hợp | `POST /training-sessions {analysis_id}` | Trả session `PROPOSED`, `source_analysis_id` đúng, ≥1 drill, `version=1`, mọi trường bắt buộc ở 2.2/2.3 có mặt |
| S027-T02 | Session vừa tạo | Đọc từng drill | Mỗi drill có `evidence_ids` không rỗng trỏ tới evidence tồn tại trong analysis nguồn và có `reason` dựng từ finding; drill thiếu evidence làm test fail |
| S027-T03 | Analysis không có finding hợp lệ (hoặc finding không khớp catalog) | Tạo session | Không tạo drill; phản hồi là kết quả rỗng có `reason=no_validated_findings` (hoặc `no_matching_drill`); không có drill mặc định hay giả |
| S027-T04 | Session `ACTIVE`, 1/3 bài `completed` | `pause` rồi `resume` | Trạng thái `PAUSED` rồi `ACTIVE`; `progress` và `completion_status` từng bài không đổi; `version` tăng đúng 2 |
| S027-T05 | Session `ACTIVE` có tiến độ, app bị tắt đột ngột | Mở lại app (cache rỗng, server còn dữ liệu) | Hiển thị đúng session, đúng bài và tiến độ như trước; không tạo session mới |
| S027-T06 | Hai request tạo cùng `Idempotency-Key` (và một request khác key nhưng cùng analysis + catalog) song song | Cả hai tới server | Chỉ một session trong DB; request thứ hai nhận cùng `session_id`; payload khác với cùng key trả `409 idempotency_conflict` |
| S027-T07 | Session của A | User B gọi GET, transition, summary với `session_id` đó | 404, không lộ tồn tại; DB không đổi; test cả trường hợp phiên hết hạn/bị thu hồi => 401 |
| S027-T08 | Thao tác `start` gửi đi, mất mạng giữa chừng, rồi gửi lại cùng key | Server nhận lần 2 (lần 1 có thể đã commit) | Trạng thái chỉ chuyển một lần; `progress` và `version` không nhân đôi; UI không báo lỗi giả sau khi đồng bộ |
| S027-T09 | Drill có `demonstration_asset_id=null` hoặc asset không còn quyền | Mở chi tiết bài | Hiển thị hướng dẫn văn bản và tiêu chí, nêu rõ chưa có video mẫu; không hiển thị khung video hỏng; vẫn bắt đầu bài được |
| S027-T10 | Drill `in_progress`, S028 gửi `record_drill_result` hợp lệ | Gọi hợp đồng nội bộ hai lần cùng `attempt_id` | Drill thành `completed` một lần; `progress.completed` tăng đúng 1; lần hai không đổi gì |
| S027-T11 | Drill chưa có assessment hợp lệ (attempt bị từ chối, `insufficient_data`, hoặc không có attempt) | Cố đặt `completed` qua API hoặc gọi `record_drill_result` với outcome không hợp lệ | `422`/từ chối; drill không `completed`; nếu outcome là `insufficient_data` thì trạng thái là `insufficient_data`, không phải thành công |
| S027-T12 | Session có hỗn hợp `completed`, `skipped`, `deferred` | `GET /summary` | Số liệu khớp từng drill (không tự làm tròn lên); liệt kê bài chưa làm; kết quả cuối chỉ hiển thị cho bài có assessment; không có điểm khi rubric chưa duyệt |
| S027-T13 | Session có attempt liên quan; user yêu cầu xóa video hoặc tài khoản ([S013](SPEC-013-PRIVACY-DELETION.md)) | Xóa được xử lý | Truy cập bị thu hồi ngay; dữ liệu dẫn xuất bị xóa theo policy S013; session còn lại chỉ giữ phần không chứa dữ liệu bị xóa; có audit tối thiểu |
| S027-T14 | Màn Training ở các trạng thái: loading, empty (chưa có phân tích), no-drills (T03), thiếu video mẫu (T09), offline, lỗi, success, session hoàn tất | Chạy trên Preview ([UI-REVIEW](../UI-REVIEW.md)) với dữ liệu tổng hợp | Mọi trạng thái hiển thị đúng, không overflow ở 320×568 đến tablet, dark/light, en/vi, chữ 2×; có screenshot thật trong `tests/evidence/SPEC-027/ui/` và chờ owner duyệt UI |

Kiểm tra bổ sung bắt buộc: concurrency (hai thiết bị cùng đổi trạng thái => một thắng, một nhận `version_conflict`), cancel/dispose không để cập nhật trễ ghi đè trạng thái mới, đồng hồ lệch (dùng `version`, không dùng thời gian để quyết định thứ tự).

## 5. UI (đề xuất; duyệt theo [UI-REVIEW](../UI-REVIEW.md))
Tab **Training** (xem [DESIGN](../DESIGN.md#3-information-architecture)): buổi tập hôm nay, chi tiết bài (video mẫu, các bước, lỗi thường gặp, tiêu chí đạt), nút Bắt đầu / Tạm dừng / Để sau / Bỏ qua, tổng kết. Chỉ hiển thị khi SPEC đã triển khai; bản production không có tab hoặc nút "sắp ra mắt".

## 6. Nghiệm thu và bàn giao
- SPEC có UI: cung cấp screenshots và hướng dẫn preview, rồi chờ owner duyệt trước DONE theo [UI-REVIEW](../UI-REVIEW.md).
- Test cases trên phải có test tự động khi khả thi, hoặc quy trình thủ công lặp lại được với fixture và bằng chứng; lỗi/thiếu điều kiện ghi BLOCKED, không đánh dấu pass giả.
- Ghi lệnh chạy, môi trường, commit, kết quả thật, log đã loại PII, screenshots/metrics tại `tests/evidence/SPEC-027/` (không commit video riêng tư).
- Kiểm tra regressions của các SPEC phụ thuộc; cập nhật [STATUS](../STATUS.md#s027). Nếu đổi contract, scope, dependency, privacy hoặc mục tiêu hiệu năng, tạo ADR trước khi triển khai.
- Chỉ chuyển DONE sau khi acceptance đạt và owner duyệt. **Không bật cho người dùng thật khi chưa có catalog bài tập và rubric do HLV duyệt**; giữ feature flag tắt.
