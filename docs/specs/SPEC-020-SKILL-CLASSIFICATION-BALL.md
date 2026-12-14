# SPEC-020 — Skill Classification Ball

**Phase 4:** AI Personal Coach – Huấn luyện cá nhân hóa<br>
**Trạng thái:** [S020 · tiến độ và bằng chứng](../STATUS.md#s020)<br>
**Traceability:** F12, F14<br>
**Phụ thuộc:** [SPEC-003-POSE-MOTION.md](SPEC-003-POSE-MOTION.md); [SPEC-016-ADVANCED-MOTION.md](SPEC-016-ADVANCED-MOTION.md); [SPEC-018-REFERENCE-LIBRARY.md](SPEC-018-REFERENCE-LIBRARY.md)

## 1. Mục tiêu và phạm vi
Nhận diện kỹ thuật và tracking bóng khi có đủ dữ liệu.

- F12: Tự nhận diện kỹ thuật
- F14: Theo dõi bóng

Ngoài phạm vi: chức năng thuộc SPEC khác và các phase sau; không mở rộng nếu chưa có ADR được duyệt.

## 2. Input / output và hợp đồng
Input: frames/pose, skill candidates; output: predicted skill + confidence, manual override, ball track with observed/gap flags.

Áp dụng quy ước ID, version, error envelope, timestamp, ownership và quota tại [ARCHITECTURE](../ARCHITECTURE.md). API mới phải có OpenAPI; local engine phải có schema fixture. Không tạo endpoint công khai nếu chỉ cần module nội bộ.

## 3. Quy tắc triển khai
- Không mở danh mục mới nếu chưa có dataset/rubric riêng; unknown khi confidence thấp.
- Ball detection model/license kiểm chứng trước chọn; không đo đường bóng khuất hoặc suy diễn thời điểm contact.

## 4. Acceptance tests
| Test ID | Given | When | Then |
|---|---|---|---|
| S020-T01 | Holdout skill được gắn nhãn | Classify | Báo confusion matrix; cho sửa dự đoán |
| S020-T02 | Bóng biến mất khỏi khung | Track | Gap marked, không giả vị trí đo được |

## 5. Nghiệm thu và bàn giao
- Nếu SPEC có thay đổi UI, cung cấp screenshots và hướng dẫn preview, rồi chờ owner duyệt trước DONE theo [UI-REVIEW](../UI-REVIEW.md).
- Test cases trên phải có test tự động khi khả thi, hoặc quy trình kiểm tra thủ công lặp lại được với fixture và bằng chứng; lỗi/thiếu điều kiện ghi BLOCKED, không đánh dấu pass giả.
- Ghi lệnh chạy, môi trường, commit, kết quả thật, log đã loại PII, screenshots/metrics phù hợp tại `tests/evidence/SPEC-020/` (không commit video riêng tư).
- Kiểm tra regressions của các SPEC phụ thuộc; cập nhật [STATUS](../STATUS.md). Nếu đổi contract, scope, dependency, privacy hoặc mục tiêu hiệu năng, tạo ADR trước khi triển khai.
- Chỉ chuyển DONE sau khi acceptance đạt và owner duyệt; nếu chưa đủ dữ liệu/model/license, giữ feature flag tắt.
