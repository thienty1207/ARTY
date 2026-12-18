# SPEC-009 — Async Analysis Jobs

**Phase 2:** MVP thương mại – Ra mắt bản dùng thử<br>
**Trạng thái:** [S009 · tiến độ và bằng chứng](../STATUS.md#s009)<br>
**Traceability:** Enabler kỹ thuật (không tính vào 50+6)<br>
**Phụ thuộc:** [SPEC-005-EVIDENCE-FEEDBACK.md](SPEC-005-EVIDENCE-FEEDBACK.md); [SPEC-007-AUTH-PROFILE.md](SPEC-007-AUTH-PROFILE.md); [SPEC-008-DIRECT-UPLOAD.md](SPEC-008-DIRECT-UPLOAD.md)

## 1. Mục tiêu và phạm vi
Đảm bảo API nhanh, queue bền, worker độc lập và xử lý concurrent.

- Hạ tầng/điều kiện nghiệm thu; không thêm chức năng sản phẩm.

Ngoài phạm vi: chức năng thuộc SPEC khác và các phase sau; không mở rộng nếu chưa có ADR được duyệt.

## 2. Input / output và hợp đồng
POST /v1/analysis-jobs + Idempotency-Key → 202 job_id; GET /v1/analysis-jobs/{id}; POST .../cancel; GET /v1/analyses/{id}. PostgreSQL authoritative.

Áp dụng quy ước ID, version, error envelope, timestamp, ownership và quota tại [ARCHITECTURE](../ARCHITECTURE.md). API mới phải có OpenAPI; local engine phải có schema fixture. Không tạo endpoint công khai nếu chỉ cần module nội bộ.

## 3. Quy tắc triển khai
- Transaction job + outbox + quota reservation; dispatcher publish Celery at-least-once, reconcile orphan; unique request hash/key và terminal CAS, không hứa exactly-once.
- Lease/heartbeat, fencing token, bounded retry/backoff, visibility timeout > hard timeout + margin; worker ack late sau commit; stale jobs recovery.
- Global Gemini quota, bounded queue, per-user quota, 429/503 + Retry-After, cancel cooperative và refund ledger theo policy.
- Worker dùng riêng pool/process, tải model theo slot; không dùng FastAPI BackgroundTasks cho AI/video.
- Lưu `request_id` lúc tạo job. Log API và worker cùng ghi `job_id`. Khi xử lý, ghi thêm `stage`, `attempt` và mã lỗi nếu có để truy vết từng lần retry theo [ARCHITECTURE](../ARCHITECTURE.md). Queue chỉ chứa ID, không ghi payload nhạy cảm vào log.
- Job lifecycle áp dụng cho phân tích và lần nộp bài tập: mỗi job có `kind`. Retry kỹ thuật giữ cùng idempotency lineage và cùng reservation để không charge đôi ([S028](SPEC-028-DRILL-ASSESSMENT-RETRY.md)-T09); fencing token loại kết quả đến muộn của job cũ (S028-T12).

## 4. Acceptance tests
| Test ID | Given | When | Then |
|---|---|---|---|
| S009-T01 | 100 request song song hợp lệ | Submit | 202 hoặc controlled 429; P95 ≤500ms theo profile, không mất job đã nhận |
| S009-T02 | Cùng key gửi 10 lần; đổi payload | Submit | Một job/charge; payload khác 409 |
| S009-T03 | Kill worker giữa xử lý; Redis restart | Recover | Job được reconcile; chỉ một kết quả terminal; không nhân đôi ledger |
| S009-T04 | Gemini 429 và cancel | Retry/cancel | Backoff hữu hạn, không overwrite terminal, không ghi kết quả sau xóa |

## 5. Nghiệm thu và bàn giao
- Nếu SPEC có thay đổi UI, cung cấp screenshots và hướng dẫn preview, rồi chờ owner duyệt trước DONE theo [UI-REVIEW](../UI-REVIEW.md).
- Test cases trên phải có test tự động khi khả thi, hoặc quy trình kiểm tra thủ công lặp lại được với fixture và bằng chứng; lỗi/thiếu điều kiện ghi BLOCKED, không đánh dấu pass giả.
- Ghi lệnh chạy, môi trường, commit, kết quả thật, log đã loại PII, screenshots/metrics phù hợp tại `tests/evidence/SPEC-009/` (không commit video riêng tư).
- Kiểm tra regressions của các SPEC phụ thuộc; cập nhật [STATUS](../STATUS.md). Nếu đổi contract, scope, dependency, privacy hoặc mục tiêu hiệu năng, tạo ADR trước khi triển khai.
- Chỉ chuyển DONE sau khi acceptance đạt và owner duyệt; nếu chưa đủ dữ liệu/model/license, giữ feature flag tắt.
