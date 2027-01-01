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
Input: clip manifest; output: versioned PoseSequence, MetricObservation, PhaseInterval, coverage; native MediaPipe hoặc Python reference worker, timestamp ms theo PTS. Hợp đồng kết quả là `arty.pose_motion` v2: [schema](../../tests/contract/pose_motion.v2.schema.json), [ví dụ](../../tests/contract/pose_motion.v2.example.json). V2 thêm câu trả lời chuyển động có ủng hộ mốc chạm bóng không ([ADR-034](../DECISIONS.md#adr-034), đề xuất); tài liệu v1 vẫn đọc được.

`PoseSequence` phải nhất quán với khung của chính nó (chỉ số, thời điểm tăng dần từ 0, coverage đếm lại được); cả engine Python lẫn Dart từ chối tài liệu tự mâu thuẫn. Khung mà model đặt hông cao hơn vai mang lý do `upside_down` và không được đo, nên một tư thế vượt quá phương ngang (ngả người móc bóng, bay người) cũng trả unknown.

Áp dụng quy ước ID, version, error envelope, timestamp, ownership và quota tại [ARCHITECTURE](../ARCHITECTURE.md). API mới phải có OpenAPI; local engine phải có schema fixture. Không tạo endpoint công khai nếu chỉ cần module nội bộ.

## 3. Quy tắc triển khai
- [ADR-010](../DECISIONS.md#adr-010): Owner chọn phương án C (hybrid, ưu tiên trên máy) ngày 24/12/2026. Điều kiện phát hành còn mở (thiết bị thật, telemetry, HEVC 10-bit, video có nhãn, độ ổn định của pose) phải đạt trước khi đưa pipeline vào app; spike chỉ dùng dữ liệu tổng hợp hoặc có quyền. Bản đổi màu libyuv ([ADR-028](../DECISIONS.md#adr-028)) chỉ có trong bản thử của [ADR-033](../DECISIONS.md#adr-033), mặc định tắt.
- Trong lần so sánh này, dùng MediaPipe cho pose và NumPy cho tính góc ở bản Python. Chuyển kết quả thư viện sang schema ARTY ở mục 2. Ghi riêng thời gian giải mã, chạy model và tính chỉ số trên cùng clip theo [ADR-022](../DECISIONS.md#adr-022).
- Chỉ một người; không tự gán danh tính cầu thủ. Đọc frame tuần tự, giữ timestamp gốc; không mặc định FPS cố định.
- 33 landmark, visibility/presence, hệ tọa độ, orientation; chuẩn hóa kích thước/chân thuận, không biến 2D thành số đo vật lý.
- Giai đoạn chạy đà, chuẩn bị, vung chân, kết thúc; mốc chạm bóng do user đánh dấu ở PoC hoặc unknown, không giả định đã có ball tracking. **Không có mốc thì không có giai đoạn nào:** cả bốn là unknown với lý do `contact_not_marked`, hoặc một lý do nói rõ hơn, vì riêng clip không cho biết động tác nào là cú đá. Cách tự đoán (`guess_without_mark`) chỉ để thử nghiệm, mặc định tắt. Mốc không gần động tác đá nào thì cả bốn là unknown với lý do `contact_mark_conflicts_with_motion`. Khi khung thấy được góc gối gần nhất trước hoặc sau điểm gập gối sâu nhất (hoặc điểm bắt đầu gập) cách điểm đó quá 100 ms thì điểm đó là unknown, vì chân có thể đã gập sâu hơn lúc bị che. Phần kết thúc là unknown khi nó kéo vào một lần gập gối và vung nhanh khác, ví dụ khi mốc đặt nhầm vào bước chạy đà. Khi cổ chân nhanh hơn lúc đi bộ nhưng chưa nhanh bằng cú đá nhìn từ bên cạnh (quay từ phía trước, tốc độ khung hình thấp hoặc cổ chân bị che đều có thể gây ra), clip không có mốc trả `unclear_kick_motion`; có mốc của user gần lúc cổ chân nhanh nhất thì vẫn tìm các giai đoạn, mọi quy tắc khác giữ nguyên. Mốc cũng chỉ ra động tác nào là cú đá: giai đoạn vung chân bắt đầu ở lần gập gối cuối cùng trước mốc, không lấy một bước chạy đà trước đó; clip không có mốc mà có hai động tác đều có thể là cú đá thì cũng trả `unclear_kick_motion`; không xác định được thì để unknown kèm lý do.
- So sánh Lite/Full trên thiết bị thật; confidence thấp => null/unknown.
- Video 10-bit trả `decode_unsupported`, video HDR hay BT.2020 trả `unsupported_pixel_format`, trước khi tạo bộ giải mã hay model; không đưa dữ liệu 10-bit qua đường 8-bit, không chặn HEVC 8-bit. Mọi tài nguyên được giải phóng đúng một lần kể cả khi lỗi; quá hạn sau khung cuối vẫn là `timeout`.
- Quy tắc độ tin cậy `arty.reliability` v0 và đánh giá làm mượt landmark là thử nghiệm ([ADR-030](../DECISIONS.md#adr-030), đề xuất): chưa đổi pipeline mặc định, chưa hiện số cho người dùng.
- Engine Dart trong `frontend/lib/features/motion` ([ADR-029](../DECISIONS.md#adr-029)) phải khớp bản Python trên [bộ ca dùng chung](../../tests/contract/motion_cases.v1.json.gz) (S003-T01: góc lệch ≤ 0,1°, còn lại trùng). App chỉ gọi nó trong bản thử [ADR-033](../DECISIONS.md#adr-033): hai cờ bật lúc build, mặc định tắt, không có trong bản phát hành.
- Đánh giá độ chính xác theo [bộ dữ liệu bóng đá](../../tests/fixtures/football/README.md): đáp án chỉ từ bộ sinh tổng hợp hoặc người; chưa có nhãn thì ghi `NOT EVALUATED`.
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
