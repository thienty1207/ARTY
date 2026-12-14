# SPEC-023 — Live Coaching

**Phase 5:** Growth & Live Coaching – Tương tác và phản hồi trực tiếp<br>
**Trạng thái:** [S023 · tiến độ và bằng chứng](../STATUS.md#s023)<br>
**Traceability:** F40<br>
**Phụ thuộc:** [SPEC-020-SKILL-CLASSIFICATION-BALL.md](SPEC-020-SKILL-CLASSIFICATION-BALL.md); [SPEC-021-PERSONAL-TRAINING.md](SPEC-021-PERSONAL-TRAINING.md); [SPEC-022-AI-COACH-CHAT.md](SPEC-022-AI-COACH-CHAT.md)

## 1. Mục tiêu và phạm vi
Phản hồi camera trực tiếp cho kỹ thuật đã được duyệt.

- F40: Huấn luyện trực tiếp qua camera

Ngoài phạm vi: chức năng thuộc SPEC khác và các phase sau; không mở rộng nếu chưa có ADR được duyệt.

## 2. Input / output và hợp đồng
Input: camera stream locally; output: timestamped short cues, tracking confidence, session summary.

Áp dụng quy ước ID, version, error envelope, timestamp, ownership và quota tại [ARCHITECTURE](../ARCHITECTURE.md). API mới phải có OpenAPI; local engine phải có schema fixture. Không tạo endpoint công khai nếu chỉ cần module nội bộ.

## 3. Quy tắc triển khai
- Chạy local native MediaPipe live mode; drop frame có kiểm soát, không chặn UI, pause khi thermal/visibility thấp.
- Trong lần chạy 10 phút của S023-T01, tách độ trễ nhận khung hình, suy luận, tính quy tắc phản hồi và hiển thị. Nếu chính phần tính toán của ARTY gây trễ kéo dài, đánh giá trên thiết bị theo [ADR-022](../DECISIONS.md#adr-022). Tối ưu worker trên server không cải thiện luồng offline này.
- Cue có debounce/cooldown và chỉ khi an toàn; không yêu cầu nhìn màn hình khi chạy/sút; offline, không phát stream mặc định.

## 4. Acceptance tests
| Test ID | Given | When | Then |
|---|---|---|---|
| S023-T01 | Camera trên máy mục tiêu | Live 10 phút | Đo FPS, latency, nhiệt, pin; không crash |
| S023-T02 | Mất tracking, app background hoặc nhiệt cao | Live | Tạm dừng cue, release camera, thông báo rõ |

## 5. Nghiệm thu và bàn giao
- Nếu SPEC có thay đổi UI, cung cấp screenshots và hướng dẫn preview, rồi chờ owner duyệt trước DONE theo [UI-REVIEW](../UI-REVIEW.md).
- Test cases trên phải có test tự động khi khả thi, hoặc quy trình kiểm tra thủ công lặp lại được với fixture và bằng chứng; lỗi/thiếu điều kiện ghi BLOCKED, không đánh dấu pass giả.
- Ghi lệnh chạy, môi trường, commit, kết quả thật, log đã loại PII, screenshots/metrics phù hợp tại `tests/evidence/SPEC-023/` (không commit video riêng tư).
- Kiểm tra regressions của các SPEC phụ thuộc; cập nhật [STATUS](../STATUS.md). Nếu đổi contract, scope, dependency, privacy hoặc mục tiêu hiệu năng, tạo ADR trước khi triển khai.
- Chỉ chuyển DONE sau khi acceptance đạt và owner duyệt; nếu chưa đủ dữ liệu/model/license, giữ feature flag tắt.
