# SPEC-026 — Scale Readiness

**Phase 5:** Growth & Live Coaching – Tương tác và phản hồi trực tiếp<br>
**Trạng thái:** [S026 · tiến độ và bằng chứng](../STATUS.md#s026)<br>
**Traceability:** Enabler kỹ thuật (không tính vào 50+6)<br>
**Phụ thuộc:** [SPEC-015-MVP-RELEASE-GATE.md](SPEC-015-MVP-RELEASE-GATE.md); [SPEC-023-LIVE-COACHING.md](SPEC-023-LIVE-COACHING.md); [SPEC-024-CHALLENGES-ACHIEVEMENTS.md](SPEC-024-CHALLENGES-ACHIEVEMENTS.md); [SPEC-025-SHARE-COMPARISON.md](SPEC-025-SHARE-COMPARISON.md)

## 1. Mục tiêu và phạm vi
Mở rộng có điều kiện; kiểm tra tải, recovery và chi phí trước tách dịch vụ.

- Hạ tầng/điều kiện nghiệm thu; không thêm chức năng sản phẩm.

Ngoài phạm vi: chức năng thuộc SPEC khác và các phase sau; không mở rộng nếu chưa có ADR được duyệt.

## 2. Input / output và hợp đồng
Input: production telemetry, traffic mix, cost/analysis, queue age; output: capacity report, bottleneck profile, ADR và rollback plan.

Áp dụng quy ước ID, version, error envelope, timestamp, ownership và quota tại [ARCHITECTURE](../ARCHITECTURE.md). API mới phải có OpenAPI; local engine phải có schema fixture. Không tạo endpoint công khai nếu chỉ cần module nội bộ.

## 3. Quy tắc triển khai
- Không rewrite FastAPI theo số đăng ký; scale API/worker độc lập, storage direct, DB indexes/pool trước.
- Tách service nếu có nhu cầu độc lập về tài nguyên/release/ownership; stable OpenAPI/event contract, outbox, data migration có rollback.
- Không cam kết 100k user, 99.9% hay 120 FPS nếu chưa benchmark; mô hình AI thay thế phải chạy holdout và canary.
- Mô hình năng lực tính mỗi lần nộp bài là một job: khối lượng job, retry và lưu trữ sinh ra từ [S027](SPEC-027-TRAINING-SESSION.md)/[S028](SPEC-028-DRILL-ASSESSMENT-RETRY.md) nằm trong profile tải. Chưa có số đo.

## 4. Acceptance tests
| Test ID | Given | When | Then |
|---|---|---|---|
| S026-T01 | Traffic vượt capacity | Load test | Đo saturation và controlled backpressure, không mất accepted job trong test |
| S026-T02 | Deploy worker model mới | Canary/rollback | Kết quả versioned; rollback không mất dữ liệu |
| S026-T03 | DB backup + Redis loss | Restore drill | Đo RPO/RTO thực tế, reconcile job/ledger |

## 5. Nghiệm thu và bàn giao
- Nếu SPEC có thay đổi UI, cung cấp screenshots và hướng dẫn preview, rồi chờ owner duyệt trước DONE theo [UI-REVIEW](../UI-REVIEW.md).
- Test cases trên phải có test tự động khi khả thi, hoặc quy trình kiểm tra thủ công lặp lại được với fixture và bằng chứng; lỗi/thiếu điều kiện ghi BLOCKED, không đánh dấu pass giả.
- Ghi lệnh chạy, môi trường, commit, kết quả thật, log đã loại PII, screenshots/metrics phù hợp tại `tests/evidence/SPEC-026/` (không commit video riêng tư).
- Kiểm tra regressions của các SPEC phụ thuộc; cập nhật [STATUS](../STATUS.md). Nếu đổi contract, scope, dependency, privacy hoặc mục tiêu hiệu năng, tạo ADR trước khi triển khai.
- Chỉ chuyển DONE sau khi acceptance đạt và owner duyệt; nếu chưa đủ dữ liệu/model/license, giữ feature flag tắt.
