# SPEC-028 — Drill Assessment & Retry

**Phase 2:** MVP thương mại – Ra mắt bản dùng thử<br>
**Trạng thái:** [S028 · tiến độ và bằng chứng](../STATUS.md#s028) · `PLANNED`, chưa triển khai<br>
**Traceability:** F52, F53, F54 (mã mở rộng theo [ADR-024](../DECISIONS.md#adr-024); không thuộc 50 F + 6 B của PDF gốc)<br>
**Phụ thuộc:** [SPEC-002-VIDEO-INPUT.md](SPEC-002-VIDEO-INPUT.md); [SPEC-004-MOTION-COMPARISON.md](SPEC-004-MOTION-COMPARISON.md); [SPEC-005-EVIDENCE-FEEDBACK.md](SPEC-005-EVIDENCE-FEEDBACK.md); [SPEC-008-DIRECT-UPLOAD.md](SPEC-008-DIRECT-UPLOAD.md); [SPEC-009-ASYNC-ANALYSIS-JOBS.md](SPEC-009-ASYNC-ANALYSIS-JOBS.md); [SPEC-010-CAPTURE.md](SPEC-010-CAPTURE.md); [SPEC-011-SCORING-HIGHLIGHTS.md](SPEC-011-SCORING-HIGHLIGHTS.md); [SPEC-012-HISTORY-PROGRESS.md](SPEC-012-HISTORY-PROGRESS.md); [SPEC-027-TRAINING-SESSION.md](SPEC-027-TRAINING-SESSION.md)

**Điểm vào giao diện (Prompt 09, [ADR-026](../DECISIONS.md#adr-026)):** tab **Training** mới chỉ có màn nền ([SPEC-027](SPEC-027-TRAINING-SESSION.md)). Nộp bài, đánh giá và thử lại của SPEC này chưa làm.

> Mọi nội dung dưới đây là **đặc tả đề xuất**. Owner đã duyệt phạm vi và hướng sản phẩm ([ADR-024](../DECISIONS.md#adr-024)). Ngưỡng, rubric, hạn mức, giá và thời hạn lưu **chưa được duyệt** và không được suy ra từ đây. Chưa có dòng mã nào được viết.

## 1. Mục tiêu và phạm vi
Cho người dùng thực hiện một bài tập của [session S027](SPEC-027-TRAINING-SESSION.md), nộp một clip, nhận đánh giá theo rubric của chính bài đó, sửa động tác và thực hiện lại. Người dùng **không phải upload lại video thần tượng** ở mỗi lần nộp: bài đã có rubric và mô tả mẫu phù hợp.

- F52: Nộp và đánh giá một lần thực hiện bài tập
- F53: Tập lại và so sánh tương thích với lần trước
- F54: Final Challenge (thực hiện lại động tác hoàn chỉnh, so với clip ban đầu)

Ngoài phạm vi: tạo session và tiến độ buổi tập (S027); kế hoạch dài hạn (S021); thử thách công khai và thành tích (S024); chia sẻ (S025); định giá và hạn mức (S014); phân tích một clip theo rubric kỹ thuật tổng quát (chế độ Analyze My Technique, S011, chưa bật); soạn rubric (cần HLV).

### Dependency trực tiếp và lý do
| Phụ thuộc | Dùng trực tiếp để |
|---|---|
| S002 | Chọn/kiểm tra clip, quyền sử dụng và consent theo manifest v1 |
| S004 | Final Challenge so sánh clip đầu và clip cuối (bản đồ căn chỉnh, chỉ số so sánh được) |
| S005 | Sinh findings, evidence và gợi ý cho từng lần nộp |
| S008 | Upload clip lần nộp (resume, quota reservation, quarantine) |
| S009 | Job phân tích, idempotency, cancel, trạng thái, retry kỹ thuật |
| S010 | Đường "Record" quay clip lần nộp |
| S011 | Rubric version, điểm hoặc `null`, điểm mạnh/yếu |
| S012 | Ghi lịch sử attempt và before/after; S012 không phụ thuộc ngược |
| S027 | Session, bài tập, trạng thái bài và `record_drill_result` |

S003 (pose) đạt qua S004/S005 và S007 (xác thực) qua S027, nên không khai báo trùng. S013 và S014 phụ thuộc S028, không phải ngược lại: S028 chỉ phát ra khóa định danh lượt (`attempt_id` + dòng job) và để S014 quyết định lượt/giá.

## 2. Input / output và hợp đồng

### 2.1 Luồng
Training Session → chọn bài → xem video mẫu → xem hướng dẫn và tiêu chí → Record hoặc Upload → kiểm tra video (S002) → xác nhận quyền và consent → phân tích (S009) → nhận kết quả → **đạt** hoặc **cần cải thiện** → tập lại, sang bài kế, hoặc để sau.

### 2.2 Attempt (mỗi lần nộp)
| Trường | Ý nghĩa |
|---|---|
| `attempt_id`, `session_id`, `drill_id`, `owner_id` | Định danh và chủ sở hữu |
| `video_id` | Clip của lần nộp (S008); `null` khi bị từ chối trước upload |
| `attempt_number` | 1, 2, … theo `(session_id, drill_id)`; chỉ tăng khi **người dùng** nộp một clip mới |
| `analysis_job_id` | Job hiện hành của attempt (S009); đổi khi retry kỹ thuật, `attempt_id` giữ nguyên |
| `rubric_version`, `target_definition` | Của bài tại lúc nộp; bất biến sau đó |
| `status` | Xem state machine 2.4 |
| `outcome` | `met`, `not_met`, `insufficient_data`, `rejected_quality`, hoặc `null` khi chưa đánh giá |
| `score` | Số theo rubric của bài, **hoặc `null`** với `reason`. Không bắt buộc thang 100 |
| `evidence_ids[]`, `findings[]`, `improvement_suggestions[]` | Từ S005/S011, đã validate evidence |
| `coverage` | Phần clip/giai đoạn đo được; ngưỡng tối thiểu do rubric bài quy định |
| `created_at`, `assessed_at` | UTC ISO-8601 |

Kết quả hiển thị cho từng bài: điểm khi đủ điều kiện; mục tiêu; kết quả lần trước; **chênh lệch tương thích** (cùng `rubric_version` và điều kiện, ngược lại hiển thị "không so sánh trực tiếp được" và lý do); điểm đã cải thiện; điểm cần sửa; video evidence; nút **Try Again**, **Continue**, **Save for Later**.

### 2.3 API và hợp đồng (đề xuất)
| Endpoint | Hành vi |
|---|---|
| `POST /v1/training-sessions/{sid}/drills/{did}/attempts` `{video_id, consent_ref}` + `Idempotency-Key` | Tạo attempt và job; cùng key trả lại attempt cũ (T10) |
| `GET /v1/attempts/{id}` | Trạng thái và kết quả; chỉ của chính chủ |
| `POST /v1/attempts/{id}/retry` | Retry **kỹ thuật** cùng `attempt_id` khi `FAILED_TECHNICAL` (T09) |
| `POST /v1/attempts/{id}/cancel` | Hủy: S009 cancel cooperative, S008 abort upload, giải phóng tài nguyên (T11) |
| `POST /v1/training-sessions/{sid}/final-challenge/attempts` | Nộp clip Final Challenge (cùng cơ chế) |
| `GET /v1/training-sessions/{sid}/final-challenge` | Kết quả so sánh đầu–cuối |

Hợp đồng ra: gọi `record_drill_result` của S027 chỉ khi `status=ASSESSED` và `outcome` hợp lệ; ghi sự kiện lịch sử vào S012; phát `attempt_id` + dòng job cho S014 (không quyết định quota).

### 2.4 State machine
```mermaid
stateDiagram-v2
  [*] --> CREATED
  CREATED --> VALIDATING: clip chosen
  VALIDATING --> REJECTED_QUALITY: S002 rejects
  REJECTED_QUALITY --> [*]
  VALIDATING --> AWAITING_CONSENT
  AWAITING_CONSENT --> SUBMITTED: rights + consent
  SUBMITTED --> ANALYZING: job accepted (S009)
  ANALYZING --> ASSESSED
  ANALYZING --> FAILED_TECHNICAL
  FAILED_TECHNICAL --> SUBMITTED: technical retry (same attempt_id)
  ANALYZING --> CANCELED: cancel
  SUBMITTED --> CANCELED: cancel
  ASSESSED --> [*]
  CANCELED --> [*]
```
`ASSESSED` mang `outcome` (`met`, `not_met`, `insufficient_data`). **Lỗi hệ thống** (`FAILED_TECHNICAL`: hết thời gian, worker lỗi, upload hỏng) khác hoàn toàn **lỗi thực hiện kỹ thuật** (`outcome=not_met`). Chỉ `outcome=not_met` được gọi là "cần cải thiện".

### 2.5 Final Challenge
Điều kiện mở: các bài bắt buộc của session ở trạng thái `completed`, `skipped` hoặc `insufficient_data` do người dùng chọn. Người dùng thực hiện lại động tác hoàn chỉnh và nộp **một clip mới**. Hệ thống so sánh clip ban đầu của analysis nguồn với clip mới bằng S004; cho phép đối chiếu clip tham chiếu **chỉ khi** quyền sử dụng còn hiệu lực và điều kiện so sánh phù hợp (cùng kỹ năng, góc, phiên bản). Hiển thị tiến bộ theo **từng tiêu chí so sánh được**, lưu kết quả vào lịch sử (S012) và chỉ gợi ý hướng tập tiếp theo khi đủ bằng chứng. Thiếu dữ liệu ở tiêu chí nào thì tiêu chí đó là `insufficient_data`; không tổng hợp thành "tiến bộ" giả.

## 3. Quy tắc triển khai
- Mỗi bài có tiêu chí riêng và người dùng **xem tiêu chí trước khi nộp**. Chấm điểm chỉ bằng dữ liệu đã xác thực; LLM chỉ diễn đạt lại, không tạo số hoặc điểm.
- **Không dùng ngưỡng mặc định thiếu phê duyệt**: đích của từng bài nằm trong `target_definition` do HLV duyệt. Rubric chưa duyệt => không sinh điểm, `outcome=insufficient_data` với `reason=rubric_not_approved` (T08). Không cố định 80/100 hay 85/100.
- Chỉ so sánh kết quả **tương thích** (cùng `rubric_version`, cùng điều kiện quay chấp nhận được); khác phiên bản hiển thị từng kết quả riêng (T15).
- Thiếu dữ liệu => `score=null` kèm `reason` (T07). Clip không hợp lệ được phép quay/chọn lại mà không mất bài.
- **Không tạo bản ghi trùng**: attempt và job idempotent theo `Idempotency-Key`; double tap chỉ tạo một (T10).
- **Retry kỹ thuật không tính lượt hai lần**: giữ `attempt_id`, tăng số lần thử của job, dùng cùng khóa reservation; S014 không thu hai lần (T09). Nộp **clip mới** là attempt mới.
- Không tự quyết định giá hoặc quota cho lượt luyện tập: S028 không có bảng giá. Khi hết hạn mức theo S014, trả lỗi `quota_exceeded` có hướng dẫn, không mất clip đã quay.
- Không bắt tập vô hạn: số lần nộp tối đa mỗi bài mỗi session do cấu hình (S014/Owner), mặc định đề xuất chỉ để kiểm thử; hết giới hạn đưa gợi ý nghỉ hoặc xem hướng dẫn bổ sung. Có thể tạm nghỉ, để sau, xem hướng dẫn.
- **Kết quả đến muộn** (job cũ trả về sau khi người dùng đã nộp lần mới hoặc hủy) bị loại nhờ fencing token của job: chỉ job hiện hành của attempt được ghi kết quả (T12).
- Privacy: clip lần nộp riêng tư theo mặc định, scope theo `owner_id`; clip tham chiếu dùng lại theo ID, không upload lại và không sao chép ra ngoài phạm vi quyền; không ghi đường dẫn, URL ký hoặc tên file vào log. Consent xử lý (kể cả khi gửi AI) kiểm tra lại cho **mỗi** attempt.
- Hết quyền hoặc rút lại clip tham chiếu: bài vẫn chấm được bằng rubric (không cần clip tham chiếu), Final Challenge bỏ đối chiếu tham chiếu và nói rõ.
- Phục hồi: mất mạng khi upload tiếp tục theo S008; mở lại app thấy đúng trạng thái attempt từ server (T13). Hủy giải phóng upload, job, bản nháp cục bộ và reservation theo policy S014.
- Hiệu năng/chi phí: mỗi attempt là một analysis job; không chạy video/AI trong API; giới hạn song song theo S009. Số đo thật thuộc S015, chưa có ở đây.
- Migration: bảng mới `drill_attempts`, `final_challenges`; expand → migrate → contract. Rollback: tắt feature flag, giữ dữ liệu đọc được, không đổi S027/S012.

## 4. Acceptance tests
Dùng fake adapters (storage, auth, AI, billing) và clip tổng hợp; không gọi AI thật.

| Test ID | Given | When | Then |
|---|---|---|---|
| S028-T01 | Session `ACTIVE`, drill có rubric đã duyệt (tổng hợp), clip hợp lệ | Nộp clip | Attempt `ASSESSED`, `attempt_number=1`, có `outcome`, evidence và `rubric_version`; `record_drill_result` được gọi đúng một lần |
| S028-T02 | Analysis nguồn có clip tham chiếu | Nộp attempt | Không có bước hoặc API upload clip idol; attempt không có `reference_video_id` bắt buộc; gọi với video tham chiếu bị bỏ qua hoặc từ chối |
| S028-T03 | Clip thiếu toàn thân, quá dài, hoặc codec không hỗ trợ (S002) | Nộp | `REJECTED_QUALITY` với lý do cụ thể, không tạo job, không trừ lượt, người dùng chọn lại clip được, bài vẫn ở `in_progress` |
| S028-T04 | Chưa có consent xử lý hoặc quyền sử dụng | Nộp | Chặn ở `AWAITING_CONSENT`; không upload, không job, không gọi AI; log chỉ có ID và mã |
| S028-T05 | Clip có chỉ số đạt `target_definition` của rubric đã duyệt, coverage đủ | Đánh giá | `outcome=met`; S027 chuyển bài `completed` đúng một lần; UI hiển thị Continue |
| S028-T06 | Clip chưa đạt tiêu chí (ví dụ không đạt target) | Đánh giá | `outcome=not_met` với điểm cần sửa và evidence; nút Try Again khả dụng; bài ở `needs_retry`; không bị đánh dấu hoàn thành |
| S028-T07 | Coverage dưới yêu cầu hoặc landmark không tin cậy | Đánh giá | `score=null`, `outcome=insufficient_data`, `reason` rõ (ví dụ `low_pose_coverage`); không điền 0 |
| S028-T08 | Bài có `rubric_version` chưa được duyệt | Đánh giá | Không có điểm; `reason=rubric_not_approved`; bài không `completed`; không dùng ngưỡng mặc định |
| S028-T09 | Job thất bại kỹ thuật (worker timeout) rồi người dùng/hệ thống retry | `retry` cùng `attempt_id` | `attempt_number` không đổi; ledger chỉ có một reservation cho `attempt_id`; không có charge thứ hai; trạng thái cuối đúng |
| S028-T10 | Người dùng chạm nút nộp hai lần liên tiếp (hoặc hai request cùng key song song) | Server xử lý | Một attempt và một job; request sau nhận cùng `attempt_id`; payload khác cùng key => `409 idempotency_conflict` |
| S028-T11 | Attempt đang `ANALYZING` hoặc upload dở | Người dùng hủy | Job vào `CANCEL_REQUESTED` rồi `CANCELED`; upload bị abort; file nháp cục bộ và reservation được giải phóng; không cập nhật session sau hủy; không rò tiến trình/worker |
| S028-T12 | Attempt 1 đang chạy, người dùng nộp attempt 2, kết quả attempt 1 về muộn | Kết quả trễ tới | Kết quả trễ bị loại (fencing); attempt 2 không bị ghi đè; session và `latest_result` phản ánh attempt 2 |
| S028-T13 | Attempt đang upload, mất mạng, tắt app | Mở lại app, có mạng | Upload tiếp tục hoặc báo cần chọn lại rõ ràng; trạng thái attempt lấy từ server; không tạo attempt trùng |
| S028-T14 | Attempt của user A | User B đọc, retry, cancel, hoặc đọc video | 404/401; DB không đổi; không lộ tồn tại hay object key |
| S028-T15 | Hai attempt cùng bài nhưng `rubric_version` khác | Tính chênh lệch | Không tính hiệu trực tiếp; UI nêu "không so sánh trực tiếp" và lý do; vẫn xem được từng kết quả |
| S028-T16 | Mọi bài bắt buộc xong; clip cuối hợp lệ và tương thích với clip ban đầu | Nộp Final Challenge | So sánh S004 chạy; tiến bộ theo từng tiêu chí so sánh được; kết quả lưu vào S012; gợi ý bước tiếp chỉ khi đủ bằng chứng |
| S028-T17 | Clip cuối thiếu dữ liệu ở một số tiêu chí, hoặc quyền tham chiếu hết hạn | Nộp Final Challenge | Tiêu chí thiếu là `insufficient_data`; không có "% tiến bộ" tổng nếu chưa đủ tiêu chí; đối chiếu tham chiếu được bỏ và nói rõ |
| S028-T18 | Có attempt `met` và `not_met` theo thời gian | Đọc Progress/History (S012) | Chuỗi chỉ gồm điểm tương thích, ghi rõ khoảng trống; không nối số giả; số lần hoàn thành đúng |
| S028-T19 | Attempt, video, kết quả và Final Challenge của user A | A xóa video hoặc tài khoản | Truy cập thu hồi ngay; object, derivatives, kết quả, cache bị xóa theo S013; session còn phần không chứa dữ liệu bị xóa; có audit tối thiểu |
| S028-T20 | Các màn: chọn bài, hướng dẫn, quay/chọn clip, kiểm tra, consent, đang phân tích, đạt, cần cải thiện, thiếu dữ liệu, bị từ chối, Final Challenge, offline, lỗi | Chạy trên Preview với dữ liệu tổng hợp | Đủ trạng thái, accessibility (screen reader, tap target, tương phản, không chỉ dùng màu), không overflow 320×568 → tablet, dark/light, en/vi, chữ 2×; screenshot thật tại `tests/evidence/SPEC-028/ui/`; chờ owner duyệt UI |

### Chiến lược kiểm thử
- Dữ liệu: clip tổng hợp từ `tests/fixtures/video/` (đạt, chưa đạt, thiếu coverage, quay sai); rubric tổng hợp đánh dấu `synthetic` và tắt với người dùng thật.
- Tầng domain (state machine, so sánh tương thích, idempotency) kiểm thử đơn vị thuần; tầng API với DB thật trong Docker Compose; hợp đồng với S027/S012/S014 bằng contract test; UI bằng widget test + Preview + Android emulator.
- Failure injection: timeout worker, upload bị cắt, kết quả đến muộn, hai thiết bị cùng thao tác, đồng hồ lệch.
- Không có test nào dựa vào ngưỡng chưa duyệt; ngưỡng trong test là hằng số của fixture, ghi rõ không phải tiêu chuẩn chuyên môn.

## 5. Tương thích và phát hành
- Cộng thêm: không đổi endpoint, bảng hay mã SPEC hiện có. Schema versioned; kết quả cũ vẫn đọc được khi rubric đổi version.
- Rollout: feature flag tắt mặc định; bật từng bước (nội bộ → beta) khi S015 đạt gate training. Không bật cho người dùng thật khi chưa có catalog bài và rubric do HLV duyệt.
- Rollback: tắt flag, ngừng nhận attempt mới, giữ dữ liệu đọc được; không xóa bảng khi còn dữ liệu.

## 6. Nghiệm thu và bàn giao
- SPEC có UI: cung cấp screenshots và hướng dẫn preview, rồi chờ owner duyệt trước DONE theo [UI-REVIEW](../UI-REVIEW.md).
- Test cases phải có test tự động khi khả thi, hoặc quy trình thủ công lặp lại được; lỗi/thiếu điều kiện ghi BLOCKED, không đánh dấu pass giả.
- Ghi lệnh chạy, môi trường, commit, kết quả thật, log đã loại PII, screenshots/metrics tại `tests/evidence/SPEC-028/` (không commit video riêng tư).
- Kiểm tra regressions của các SPEC phụ thuộc; cập nhật [STATUS](../STATUS.md#s028). Nếu đổi contract, scope, dependency, privacy hoặc mục tiêu hiệu năng, tạo ADR trước khi triển khai.
- Chỉ chuyển DONE sau khi acceptance đạt và owner duyệt.
