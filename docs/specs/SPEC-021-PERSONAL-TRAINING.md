# SPEC-021 — Personal Training

**Phase 4:** AI Personal Coach – Huấn luyện cá nhân hóa<br>
**Trạng thái:** [S021 · tiến độ và bằng chứng](../STATUS.md#s021)<br>
**Traceability:** F36, F37, F38<br>
**Phụ thuộc:** [SPEC-019-PLAYER-INSIGHTS-REPORTS.md](SPEC-019-PLAYER-INSIGHTS-REPORTS.md); [SPEC-020-SKILL-CLASSIFICATION-BALL.md](SPEC-020-SKILL-CLASSIFICATION-BALL.md); [SPEC-027-TRAINING-SESSION.md](SPEC-027-TRAINING-SESSION.md); [SPEC-028-DRILL-ASSESSMENT-RETRY.md](SPEC-028-DRILL-ASSESSMENT-RETRY.md)

## 1. Mục tiêu và phạm vi
Giáo án, mục tiêu tuần và điều chỉnh sau buổi tập.

- F36: Giáo án cá nhân hóa
- F37: Mục tiêu theo tuần
- F38: Điều chỉnh giáo án

Ngoài phạm vi: chức năng thuộc SPEC khác và các phase sau; không mở rộng nếu chưa có ADR được duyệt.

## 2. Input / output và hợp đồng
POST /v1/training-plans; PATCH /v1/training-plans/{id}; output: plan version, drills, goals, rationale and completion.

Áp dụng quy ước ID, version, error envelope, timestamp, ownership và quota tại [ARCHITECTURE](../ARCHITECTURE.md). API mới phải có OpenAPI; local engine phải có schema fixture. Không tạo endpoint công khai nếu chỉ cần module nội bộ.

## 3. Quy tắc triển khai
- Dùng lỗi được xác thực và mục tiêu user, bài tập từ catalog reviewed; không tự chẩn đoán chấn thương.
- User duyệt thay đổi; không tăng tải chỉ vì thiếu data; đau/chóng mặt => dừng và tìm chuyên gia.
- Giáo án dài hạn kế thừa buổi tập và lần nộp từ [S027](SPEC-027-TRAINING-SESSION.md)/[S028](SPEC-028-DRILL-ASSESSMENT-RETRY.md) làm dữ liệu đầu vào. S021 không tạo hay sửa từng buổi tập; việc đó thuộc S027.

## 4. Acceptance tests
| Test ID | Given | When | Then |
|---|---|---|---|
| S021-T01 | Có lỗi lặp lại và mục tiêu | Create plan | Bài tập liên kết evidence, có mục tiêu đo được |
| S021-T02 | Thiếu dữ liệu hoặc user từ chối | Adapt | Giữ plan cũ hoặc đề nghị bổ sung, không ép thay đổi |

## 5. Nghiệm thu và bàn giao
- Nếu SPEC có thay đổi UI, cung cấp screenshots và hướng dẫn preview, rồi chờ owner duyệt trước DONE theo [UI-REVIEW](../UI-REVIEW.md).
- Test cases trên phải có test tự động khi khả thi, hoặc quy trình kiểm tra thủ công lặp lại được với fixture và bằng chứng; lỗi/thiếu điều kiện ghi BLOCKED, không đánh dấu pass giả.
- Ghi lệnh chạy, môi trường, commit, kết quả thật, log đã loại PII, screenshots/metrics phù hợp tại `tests/evidence/SPEC-021/` (không commit video riêng tư).
- Kiểm tra regressions của các SPEC phụ thuộc; cập nhật [STATUS](../STATUS.md). Nếu đổi contract, scope, dependency, privacy hoặc mục tiêu hiệu năng, tạo ADR trước khi triển khai.
- Chỉ chuyển DONE sau khi acceptance đạt và owner duyệt; nếu chưa đủ dữ liệu/model/license, giữ feature flag tắt.
