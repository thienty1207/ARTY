# SPEC-019 — Player Insights Reports

**Phase 3:** Pro Comparison – Phân tích chuyên sâu<br>
**Trạng thái:** [S019 · tiến độ và bằng chứng](../STATUS.md#s019)<br>
**Traceability:** F44, F45, F46, F50<br>
**Phụ thuộc:** [SPEC-012-HISTORY-PROGRESS.md](SPEC-012-HISTORY-PROGRESS.md); [SPEC-016-ADVANCED-MOTION.md](SPEC-016-ADVANCED-MOTION.md); [SPEC-017-PRO-OVERLAY-SIMILARITY.md](SPEC-017-PRO-OVERLAY-SIMILARITY.md)

## 1. Mục tiêu và phạm vi
Player DNA, lỗi lặp lại, báo cáo tuần/tháng và xuất báo cáo.

- F44: Bản đồ năng lực cầu thủ
- F45: Thống kê lỗi lặp lại
- F46: Báo cáo tuần và tháng
- F50: Xuất báo cáo cá nhân

Ngoài phạm vi: chức năng thuộc SPEC khác và các phase sau; không mở rộng nếu chưa có ADR được duyệt.

## 2. Input / output và hợp đồng
Input: compatible history, date range; output: aggregate metrics, recurrence counts/denominator, export private PDF/report.

Áp dụng quy ước ID, version, error envelope, timestamp, ownership và quota tại [ARCHITECTURE](../ARCHITECTURE.md). API mới phải có OpenAPI; local engine phải có schema fixture. Không tạo endpoint công khai nếu chỉ cần module nội bộ.

## 3. Quy tắc triển khai
- Không xếp hạng người chơi khác; dữ liệu ít => chưa đủ mẫu, không vẽ điểm giả.
- Xuất report gồm versions, evidence references, data caveats; user chủ động export, không tự share.
- Progress, xu hướng và Player DNA dùng kết quả lần nộp tương thích đã có trong lịch sử [S012](SPEC-012-HISTORY-PROGRESS.md); không trộn Drill Score với Skill Score, ít mẫu thì ghi chưa đủ mẫu.

## 4. Acceptance tests
| Test ID | Given | When | Then |
|---|---|---|---|
| S019-T01 | Lịch sử 5 buổi có 3 lỗi giống nhau | Aggregate | Đếm đúng 3/5, không double-count một buổi |
| S019-T02 | Không có data skill | Export | N/A, không 0; report có nguồn và kỳ báo cáo |

## 5. Nghiệm thu và bàn giao
- Nếu SPEC có thay đổi UI, cung cấp screenshots và hướng dẫn preview, rồi chờ owner duyệt trước DONE theo [UI-REVIEW](../UI-REVIEW.md).
- Test cases trên phải có test tự động khi khả thi, hoặc quy trình kiểm tra thủ công lặp lại được với fixture và bằng chứng; lỗi/thiếu điều kiện ghi BLOCKED, không đánh dấu pass giả.
- Ghi lệnh chạy, môi trường, commit, kết quả thật, log đã loại PII, screenshots/metrics phù hợp tại `tests/evidence/SPEC-019/` (không commit video riêng tư).
- Kiểm tra regressions của các SPEC phụ thuộc; cập nhật [STATUS](../STATUS.md). Nếu đổi contract, scope, dependency, privacy hoặc mục tiêu hiệu năng, tạo ADR trước khi triển khai.
- Chỉ chuyển DONE sau khi acceptance đạt và owner duyệt; nếu chưa đủ dữ liệu/model/license, giữ feature flag tắt.
