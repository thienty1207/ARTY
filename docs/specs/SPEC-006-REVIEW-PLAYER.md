# SPEC-006 — Review Player

**Phase 1:** PoC – Chứng minh giá trị cốt lõi<br>
**Trạng thái:** [S006 · tiến độ và bằng chứng](../STATUS.md#s006)<br>
**Traceability:** F24<br>
**Phụ thuộc:** [SPEC-003-POSE-MOTION.md](SPEC-003-POSE-MOTION.md); [SPEC-004-MOTION-COMPARISON.md](SPEC-004-MOTION-COMPARISON.md); [SPEC-005-EVIDENCE-FEEDBACK.md](SPEC-005-EVIDENCE-FEEDBACK.md)

## 1. Mục tiêu và phạm vi
Màn hình xem video, tua chậm, bước frame và overlay đồng bộ.

- F24: Phát chậm và xem từng khung hình

Ngoài phạm vi: chức năng thuộc SPEC khác và các phase sau; không mở rộng nếu chưa có ADR được duyệt.

## 2. Input / output và hợp đồng
Input: clip URI, timestamp, overlay; output: playback state, seek to evidence, synchronized phase view.

Áp dụng quy ước ID, version, error envelope, timestamp, ownership và quota tại [ARCHITECTURE](../ARCHITECTURE.md). API mới phải có OpenAPI; local engine phải có schema fixture. Không tạo endpoint công khai nếu chỉ cần module nội bộ.

## 3. Quy tắc triển khai
- S006 triển khai player hai video đồng bộ bằng alignment map từ S004, hoàn thiện phần hiển thị của F28.
- Overlay PoC là marker evidence hoặc pose trên từng video riêng; chồng hai bộ pose lên cùng hình thuộc S017.
- Phát bằng native decoder; frame-step dựa trên PTS, không giả lập chính xác bằng seek FPS.
- Không truyền raw frame qua Dart channel; giải phóng player khi rời màn hình.
- Hỗ trợ pause, speed 0.25/0.5/1x nếu thiết bị hỗ trợ, seek rõ; nếu không frame-accurate phải hiển thị giới hạn.
- Khi [S027](SPEC-027-TRAINING-SESSION.md) đã triển khai, từ một evidence có thể mở bài tập liên quan. S027 cung cấp điểm vào; S006 không phụ thuộc S027 và chỉ hiển thị điều hướng này khi có.

## 4. Acceptance tests
| Test ID | Given | When | Then |
|---|---|---|---|
| S006-T01 | Fixture timestamp và overlay | Chạm evidence | Seek tới đoạn đúng trong sai số ≤1 frame với fixture hỗ trợ |
| S006-T02 | Hai video mở rồi rời màn hình 20 lần | Repeat | Không crash, không giữ player/decoder cũ |
| S006-T03 | Video lệch tốc độ | Phát chế độ so sánh | Hai panel bám alignment map; không tự chạy lệch pha |

## 5. Nghiệm thu và bàn giao
- Nếu SPEC có thay đổi UI, cung cấp screenshots và hướng dẫn preview, rồi chờ owner duyệt trước DONE theo [UI-REVIEW](../UI-REVIEW.md).
- Test cases trên phải có test tự động khi khả thi, hoặc quy trình kiểm tra thủ công lặp lại được với fixture và bằng chứng; lỗi/thiếu điều kiện ghi BLOCKED, không đánh dấu pass giả.
- Ghi lệnh chạy, môi trường, commit, kết quả thật, log đã loại PII, screenshots/metrics phù hợp tại `tests/evidence/SPEC-006/` (không commit video riêng tư).
- Kiểm tra regressions của các SPEC phụ thuộc; cập nhật [STATUS](../STATUS.md). Nếu đổi contract, scope, dependency, privacy hoặc mục tiêu hiệu năng, tạo ADR trước khi triển khai.
- Chỉ chuyển DONE sau khi acceptance đạt và owner duyệt; nếu chưa đủ dữ liệu/model/license, giữ feature flag tắt.
