# SPEC-016 — Advanced Motion

**Phase 3:** Pro Comparison – Phân tích chuyên sâu<br>
**Trạng thái:** [S016 · tiến độ và bằng chứng](../STATUS.md#s016)<br>
**Traceability:** F16, F17<br>
**Phụ thuộc:** [SPEC-003-POSE-MOTION.md](SPEC-003-POSE-MOTION.md); [SPEC-015-MVP-RELEASE-GATE.md](SPEC-015-MVP-RELEASE-GATE.md)

## 1. Mục tiêu và phạm vi
Phân tích nhịp, độ ổn định và chuyển động nâng cao.

- F16: Phân tích trọng tâm và thăng bằng
- F17: Phân tích tốc độ động tác

Ngoài phạm vi: chức năng thuộc SPEC khác và các phase sau; không mở rộng nếu chưa có ADR được duyệt.

## 2. Input / output và hợp đồng
Input: pose/time series, calibration info; output: time/relative motion measures, confidence and units.

Áp dụng quy ước ID, version, error envelope, timestamp, ownership và quota tại [ARCHITECTURE](../ARCHITECTURE.md). API mới phải có OpenAPI; local engine phải có schema fixture. Không tạo endpoint công khai nếu chỉ cần module nội bộ.

## 3. Quy tắc triển khai
- Tái dùng chuỗi có timestamp và thông tin thiếu dữ liệu từ S003. Ưu tiên NumPy/SciPy cho phép toán theo mảng và lọc tín hiệu. Chỉ đánh giá Rust cho phép tính riêng còn gây chậm sau khi đã đo theo [ARCHITECTURE](../ARCHITECTURE.md#rust).
- Không gọi proxy hông là trọng tâm vật lý thật; tốc độ m/s cần calibration đủ và xác nhận.
- Ghi đơn vị, phương pháp, sai số; smoothing không làm mất mốc chạm.

## 4. Acceptance tests
| Test ID | Given | When | Then |
|---|---|---|---|
| S016-T01 | Chuỗi tổng hợp biết thời gian | Measure | Nhịp và thời lượng đúng |
| S016-T02 | Không có scale/camera calibration | Measure | Không xuất m/s hoặc COM vật lý |

## 5. Nghiệm thu và bàn giao
- Nếu SPEC có thay đổi UI, cung cấp screenshots và hướng dẫn preview, rồi chờ owner duyệt trước DONE theo [UI-REVIEW](../UI-REVIEW.md).
- Test cases trên phải có test tự động khi khả thi, hoặc quy trình kiểm tra thủ công lặp lại được với fixture và bằng chứng; lỗi/thiếu điều kiện ghi BLOCKED, không đánh dấu pass giả.
- Ghi lệnh chạy, môi trường, commit, kết quả thật, log đã loại PII, screenshots/metrics phù hợp tại `tests/evidence/SPEC-016/` (không commit video riêng tư).
- Kiểm tra regressions của các SPEC phụ thuộc; cập nhật [STATUS](../STATUS.md). Nếu đổi contract, scope, dependency, privacy hoặc mục tiêu hiệu năng, tạo ADR trước khi triển khai.
- Chỉ chuyển DONE sau khi acceptance đạt và owner duyệt; nếu chưa đủ dữ liệu/model/license, giữ feature flag tắt.
