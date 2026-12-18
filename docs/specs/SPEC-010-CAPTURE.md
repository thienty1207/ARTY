# SPEC-010 — Capture

**Phase 2:** MVP thương mại – Ra mắt bản dùng thử<br>
**Trạng thái:** [S010 · tiến độ và bằng chứng](../STATUS.md#s010)<br>
**Traceability:** F10<br>
**Phụ thuộc:** [SPEC-002-VIDEO-INPUT.md](SPEC-002-VIDEO-INPUT.md); [SPEC-007-AUTH-PROFILE.md](SPEC-007-AUTH-PROFILE.md)

## 1. Mục tiêu và phạm vi
Quay video trong app theo hướng dẫn, lưu nháp và kiểm tra chất lượng.

- F10: Quay video trong ứng dụng

Ngoài phạm vi: chức năng thuộc SPEC khác và các phase sau; không mở rộng nếu chưa có ADR được duyệt.

## 2. Input / output và hợp đồng
Input: camera permission, clip settings; output: local clip manifest, preview, retake/use.

Áp dụng quy ước ID, version, error envelope, timestamp, ownership và quota tại [ARCHITECTURE](../ARCHITECTURE.md). API mới phải có OpenAPI; local engine phải có schema fixture. Không tạo endpoint công khai nếu chỉ cần module nội bộ.

## 3. Quy tắc triển khai
- Không cần microphone cho phân tích tư thế; xin quyền đúng lúc; hỗ trợ picker khi từ chối camera.
- Quay đủ toàn thân, chân và bóng nếu có; hẹn giờ, hướng dẫn tripod, không ép quay khi đang vận động nguy hiểm.
- Xử lý interruption/background và disk full; không gửi video tự động.
- Quay clip cho lần thực hiện bài tập ([S028](SPEC-028-DRILL-ASSESSMENT-RETRY.md)): preset hướng dẫn theo bài (góc, khoảng cách, thời lượng), một người, trả manifest cục bộ giống đường tải lên. Không ép quay khi đang vận động nguy hiểm.

## 4. Acceptance tests
| Test ID | Given | When | Then |
|---|---|---|---|
| S010-T01 | Camera được cấp quyền | Quay rồi retake | Clip preview được, clip bỏ được cleanup |
| S010-T02 | Quyền bị từ chối hoặc app bị ngắt | Quay | Thông báo rõ, picker thay thế, không file hỏng được submit |

## 5. Nghiệm thu và bàn giao
- Nếu SPEC có thay đổi UI, cung cấp screenshots và hướng dẫn preview, rồi chờ owner duyệt trước DONE theo [UI-REVIEW](../UI-REVIEW.md).
- Test cases trên phải có test tự động khi khả thi, hoặc quy trình kiểm tra thủ công lặp lại được với fixture và bằng chứng; lỗi/thiếu điều kiện ghi BLOCKED, không đánh dấu pass giả.
- Ghi lệnh chạy, môi trường, commit, kết quả thật, log đã loại PII, screenshots/metrics phù hợp tại `tests/evidence/SPEC-010/` (không commit video riêng tư).
- Kiểm tra regressions của các SPEC phụ thuộc; cập nhật [STATUS](../STATUS.md). Nếu đổi contract, scope, dependency, privacy hoặc mục tiêu hiệu năng, tạo ADR trước khi triển khai.
- Chỉ chuyển DONE sau khi acceptance đạt và owner duyệt; nếu chưa đủ dữ liệu/model/license, giữ feature flag tắt.
