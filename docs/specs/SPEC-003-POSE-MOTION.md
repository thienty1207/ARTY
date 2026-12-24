# SPEC-003 — Pose Motion

**Phase 1:** PoC – Chứng minh giá trị cốt lõi<br>
**Trạng thái:** [S003 · tiến độ và bằng chứng](../STATUS.md#s003)<br>
**Traceability:** F13, F15, F18, F26<br>
**Phụ thuộc:** [SPEC-002-VIDEO-INPUT.md](SPEC-002-VIDEO-INPUT.md)

## 1. Mục tiêu và phạm vi
Giải mã, trích xuất pose, tính góc và phân đoạn kỹ thuật cho cả hai clip.

- F13: Theo dõi chuyển động cơ thể
- F15: Phân tích tư thế và góc khớp
- F18: Phân tích từng giai đoạn động tác
- F26: Phân tích video tham chiếu

Ngoài phạm vi: chức năng thuộc SPEC khác và các phase sau; không mở rộng nếu chưa có ADR được duyệt.

## 2. Input / output và hợp đồng
Input: clip manifest; output: versioned PoseSequence, MetricObservation, PhaseInterval, coverage; native MediaPipe hoặc Python reference worker, timestamp ms theo PTS. Hợp đồng kết quả là `arty.pose_motion` v1: [schema](../../tests/contract/pose_motion.v1.schema.json), [ví dụ](../../tests/contract/pose_motion.v1.example.json).

Áp dụng quy ước ID, version, error envelope, timestamp, ownership và quota tại [ARCHITECTURE](../ARCHITECTURE.md). API mới phải có OpenAPI; local engine phải có schema fixture. Không tạo endpoint công khai nếu chỉ cần module nội bộ.

## 3. Quy tắc triển khai
- [ADR-010](../DECISIONS.md#adr-010): Owner chọn phương án C (hybrid, ưu tiên trên máy) ngày 24/12/2026. Điều kiện phát hành còn mở (thiết bị thật, telemetry, HEVC 10-bit, video có nhãn, độ ổn định của pose) phải đạt trước khi đưa pipeline vào app; spike chỉ dùng dữ liệu tổng hợp hoặc có quyền. Bản đổi màu libyuv chỉ ở spike ([ADR-028](../DECISIONS.md#adr-028)).
- Trong lần so sánh này, dùng MediaPipe cho pose và NumPy cho tính góc ở bản Python. Chuyển kết quả thư viện sang schema ARTY ở mục 2. Ghi riêng thời gian giải mã, chạy model và tính chỉ số trên cùng clip theo [ADR-022](../DECISIONS.md#adr-022).
- Chỉ một người; không tự gán danh tính cầu thủ. Đọc frame tuần tự, giữ timestamp gốc; không mặc định FPS cố định.
- 33 landmark, visibility/presence, hệ tọa độ, orientation; chuẩn hóa kích thước/chân thuận, không biến 2D thành số đo vật lý.
- Giai đoạn chạy đà, chuẩn bị, vung chân, kết thúc; mốc chạm bóng do user đánh dấu ở PoC hoặc unknown, không giả định đã có ball tracking.
- So sánh Lite/Full trên thiết bị thật; confidence thấp => null/unknown.
- Bộ trích pose và tính chỉ số nhận một clip đơn lẻ, không giả định luôn có cặp cá nhân–tham chiếu, để [S028](SPEC-028-DRILL-ASSESSMENT-RETRY.md) tái dùng cho lần thực hiện bài tập qua S004/S005. Đầu ra giữ nguyên schema ở mục 2.

## 4. Acceptance tests
| Test ID | Given | When | Then |
|---|---|---|---|
| S003-T01 | Fixture góc 90° và 180° | Tính góc | Sai số số học ≤0.1° với dữ liệu tổng hợp |
| S003-T02 | Video có frame mất landmark | Trích xuất | Không crash; giữ gap và giảm coverage |
| S003-T03 | Clip có VFR/rotation | Decode và xuất phase | Timestamp tăng, overlay đúng hướng; mốc không đủ bằng chứng là unknown |

## 5. Nghiệm thu và bàn giao
- Nếu SPEC có thay đổi UI, cung cấp screenshots và hướng dẫn preview, rồi chờ owner duyệt trước DONE theo [UI-REVIEW](../UI-REVIEW.md).
- Test cases trên phải có test tự động khi khả thi, hoặc quy trình kiểm tra thủ công lặp lại được với fixture và bằng chứng; lỗi/thiếu điều kiện ghi BLOCKED, không đánh dấu pass giả.
- Ghi lệnh chạy, môi trường, commit, kết quả thật, log đã loại PII, screenshots/metrics phù hợp tại `tests/evidence/SPEC-003/` (không commit video riêng tư).
- Kiểm tra regressions của các SPEC phụ thuộc; cập nhật [STATUS](../STATUS.md). Nếu đổi contract, scope, dependency, privacy hoặc mục tiêu hiệu năng, tạo ADR trước khi triển khai.
- Chỉ chuyển DONE sau khi acceptance đạt và owner duyệt; nếu chưa đủ dữ liệu/model/license, giữ feature flag tắt.
