# SPEC-024 — Challenges Achievements

**Phase 5:** Growth & Live Coaching – Tương tác và phản hồi trực tiếp<br>
**Trạng thái:** [S024 · tiến độ và bằng chứng](../STATUS.md#s024)<br>
**Traceability:** F47, F48<br>
**Phụ thuộc:** [SPEC-018-REFERENCE-LIBRARY.md](SPEC-018-REFERENCE-LIBRARY.md); [SPEC-019-PLAYER-INSIGHTS-REPORTS.md](SPEC-019-PLAYER-INSIGHTS-REPORTS.md); [SPEC-021-PERSONAL-TRAINING.md](SPEC-021-PERSONAL-TRAINING.md)

## 1. Mục tiêu và phạm vi
Thử thách kỹ thuật và thành tích dựa trên mục tiêu.

- F47: Thử thách kỹ thuật
- F48: Thành tích và cấp độ

Ngoài phạm vi: chức năng thuộc SPEC khác và các phase sau; không mở rộng nếu chưa có ADR được duyệt.

## 2. Input / output và hợp đồng
GET /v1/challenges; POST /v1/challenges/{id}/attempts; output: completion, earned achievement, criteria.

Áp dụng quy ước ID, version, error envelope, timestamp, ownership và quota tại [ARCHITECTURE](../ARCHITECTURE.md). API mới phải có OpenAPI; local engine phải có schema fixture. Không tạo endpoint công khai nếu chỉ cần module nội bộ.

## 3. Quy tắc triển khai
- Không leaderboard công khai mặc định; không khuyến khích tập quá sức; không thưởng điểm AI chưa xác thực.
- Thành tích idempotent theo attempt/rule version; clip tham chiếu có quyền sử dụng.
- Thành tích chỉ dựa trên kết quả hợp lệ (lần nộp ở trạng thái đã đánh giá với rubric được duyệt); idempotent theo `attempt_id` và phiên bản luật; `insufficient_data` không được thưởng.

## 4. Acceptance tests
| Test ID | Given | When | Then |
|---|---|---|---|
| S024-T01 | Attempt đạt tiêu chí | Complete twice | Một achievement duy nhất |
| S024-T02 | Không đủ bằng chứng | Complete | Pending/not met có lý do |

## 5. Nghiệm thu và bàn giao
- Nếu SPEC có thay đổi UI, cung cấp screenshots và hướng dẫn preview, rồi chờ owner duyệt trước DONE theo [UI-REVIEW](../UI-REVIEW.md).
- Test cases trên phải có test tự động khi khả thi, hoặc quy trình kiểm tra thủ công lặp lại được với fixture và bằng chứng; lỗi/thiếu điều kiện ghi BLOCKED, không đánh dấu pass giả.
- Ghi lệnh chạy, môi trường, commit, kết quả thật, log đã loại PII, screenshots/metrics phù hợp tại `tests/evidence/SPEC-024/` (không commit video riêng tư).
- Kiểm tra regressions của các SPEC phụ thuộc; cập nhật [STATUS](../STATUS.md). Nếu đổi contract, scope, dependency, privacy hoặc mục tiêu hiệu năng, tạo ADR trước khi triển khai.
- Chỉ chuyển DONE sau khi acceptance đạt và owner duyệt; nếu chưa đủ dữ liệu/model/license, giữ feature flag tắt.
