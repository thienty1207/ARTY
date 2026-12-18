# SPEC-017 — Pro Overlay Similarity

**Phase 3:** Pro Comparison – Phân tích chuyên sâu<br>
**Trạng thái:** [S017 · tiến độ và bằng chứng](../STATUS.md#s017)<br>
**Traceability:** F29, F30, F32<br>
**Phụ thuộc:** [SPEC-004-MOTION-COMPARISON.md](SPEC-004-MOTION-COMPARISON.md); [SPEC-006-REVIEW-PLAYER.md](SPEC-006-REVIEW-PLAYER.md); [SPEC-016-ADVANCED-MOTION.md](SPEC-016-ADVANCED-MOTION.md)

## 1. Mục tiêu và phạm vi
Chồng skeleton, tương đồng theo tiêu chí và hướng dẫn luyện kỹ thuật mẫu.

- F29: Chồng lớp khung xương
- F30: Độ tương đồng thành phần kỹ thuật
- F32: Hướng dẫn tập kỹ thuật tham chiếu

Ngoài phạm vi: chức năng thuộc SPEC khác và các phase sau; không mở rộng nếu chưa có ADR được duyệt.

## 2. Input / output và hợp đồng
Input: alignment + normalized pose; output: overlay chồng hai bộ pose lên cùng hình, per-metric similarity with formula/version, guided drills.

Áp dụng quy ước ID, version, error envelope, timestamp, ownership và quota tại [ARCHITECTURE](../ARCHITECTURE.md). API mới phải có OpenAPI; local engine phải có schema fixture. Không tạo endpoint công khai nếu chỉ cần module nội bộ.

## 3. Quy tắc triển khai
- Không dùng tên cầu thủ làm bằng chứng nhận diện; clip khác góc hoặc skill => không score.
- Similarity bounded 0–100 chỉ khi công thức validated; hiển thị phương pháp và phạm vi.
- Similarity Score tách khỏi Skill Score và Drill Score ([ADR-024](../DECISIONS.md#adr-024)) và không là điểm trình độ. Hướng dẫn kỹ thuật tham chiếu (F32) có thể gắn với bài trong catalog của [S027](SPEC-027-TRAINING-SESSION.md); S017 không phụ thuộc S027.

## 4. Acceptance tests
| Test ID | Given | When | Then |
|---|---|---|---|
| S017-T01 | Hai chuỗi giống nhau | Compare | Similarity đúng công thức và overlay align |
| S017-T02 | Thiếu khớp quan trọng | Compare | Metric unavailable; không đánh đồng similarity với trình độ |

## 5. Nghiệm thu và bàn giao
- Nếu SPEC có thay đổi UI, cung cấp screenshots và hướng dẫn preview, rồi chờ owner duyệt trước DONE theo [UI-REVIEW](../UI-REVIEW.md).
- Test cases trên phải có test tự động khi khả thi, hoặc quy trình kiểm tra thủ công lặp lại được với fixture và bằng chứng; lỗi/thiếu điều kiện ghi BLOCKED, không đánh dấu pass giả.
- Ghi lệnh chạy, môi trường, commit, kết quả thật, log đã loại PII, screenshots/metrics phù hợp tại `tests/evidence/SPEC-017/` (không commit video riêng tư).
- Kiểm tra regressions của các SPEC phụ thuộc; cập nhật [STATUS](../STATUS.md). Nếu đổi contract, scope, dependency, privacy hoặc mục tiêu hiệu năng, tạo ADR trước khi triển khai.
- Chỉ chuyển DONE sau khi acceptance đạt và owner duyệt; nếu chưa đủ dữ liệu/model/license, giữ feature flag tắt.
