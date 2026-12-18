# SPEC-011 — Scoring Highlights

**Phase 2:** MVP thương mại – Ra mắt bản dùng thử<br>
**Trạng thái:** [S011 · tiến độ và bằng chứng](../STATUS.md#s011)<br>
**Traceability:** F21, F22, F23<br>
**Phụ thuộc:** [SPEC-005-EVIDENCE-FEEDBACK.md](SPEC-005-EVIDENCE-FEEDBACK.md); [SPEC-006-REVIEW-PLAYER.md](SPEC-006-REVIEW-PLAYER.md); [SPEC-009-ASYNC-ANALYSIS-JOBS.md](SPEC-009-ASYNC-ANALYSIS-JOBS.md)

## 1. Mục tiêu và phạm vi
Chấm điểm có rubric, tóm tắt điểm mạnh/yếu và trích đoạn cần sửa.

- F21: Chấm điểm kỹ thuật
- F22: Điểm mạnh và điểm yếu
- F23: Trích đoạn cần cải thiện

Ngoài phạm vi: chức năng thuộc SPEC khác và các phase sau; không mở rộng nếu chưa có ADR được duyệt.

## 2. Input / output và hợp đồng
Input: validated findings/metrics; output: rubric-versioned score or null, strengths/weaknesses, evidence clip intervals and optional exported segments.

Áp dụng quy ước ID, version, error envelope, timestamp, ownership và quota tại [ARCHITECTURE](../ARCHITECTURE.md). API mới phải có OpenAPI; local engine phải có schema fixture. Không tạo endpoint công khai nếu chỉ cần module nội bộ.

## 3. Quy tắc triển khai
- Score chỉ bật khi chuyên gia duyệt rubric và benchmark; không so sánh điểm giữa rubric version khác nhau nếu chưa hiệu chuẩn.
- Clip dùng timestamp đã xác thực, cắt local hoặc FFmpeg worker; không quảng cáo highlight toàn trận.
- Không dùng similarity thay cho skill; thiếu evidence phải hiển thị chưa đánh giá.
- Rubric versioned dùng chung cho điểm kỹ thuật và điểm bài tập: mỗi bài ở [S027](SPEC-027-TRAINING-SESSION.md) có `rubric_version` và `target_definition` riêng. Skill Score và Drill Score là hai loại khác nhau ([ADR-024](../DECISIONS.md#adr-024)); rubric chưa duyệt => `null` kèm lý do. Không lấy ví dụ 80/100 hay 85/100 làm ngưỡng.

## 4. Acceptance tests
| Test ID | Given | When | Then |
|---|---|---|---|
| S011-T01 | Rubric đã duyệt và fixture đủ coverage | Score | Tính đúng trọng số, trace được từng metric |
| S011-T02 | Rubric draft hoặc thiếu phase | Score | null và lý do, không hiển thị 0 giả |
| S011-T03 | Evidence ở cuối clip | Trích đoạn | Giới hạn start/end theo duration, phát được |

## 5. Nghiệm thu và bàn giao
- Nếu SPEC có thay đổi UI, cung cấp screenshots và hướng dẫn preview, rồi chờ owner duyệt trước DONE theo [UI-REVIEW](../UI-REVIEW.md).
- Test cases trên phải có test tự động khi khả thi, hoặc quy trình kiểm tra thủ công lặp lại được với fixture và bằng chứng; lỗi/thiếu điều kiện ghi BLOCKED, không đánh dấu pass giả.
- Ghi lệnh chạy, môi trường, commit, kết quả thật, log đã loại PII, screenshots/metrics phù hợp tại `tests/evidence/SPEC-011/` (không commit video riêng tư).
- Kiểm tra regressions của các SPEC phụ thuộc; cập nhật [STATUS](../STATUS.md). Nếu đổi contract, scope, dependency, privacy hoặc mục tiêu hiệu năng, tạo ADR trước khi triển khai.
- Chỉ chuyển DONE sau khi acceptance đạt và owner duyệt; nếu chưa đủ dữ liệu/model/license, giữ feature flag tắt.
