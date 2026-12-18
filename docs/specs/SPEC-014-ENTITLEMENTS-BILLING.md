# SPEC-014 — Entitlements Billing

**Phase 2:** MVP thương mại – Ra mắt bản dùng thử<br>
**Trạng thái:** [S014 · tiến độ và bằng chứng](../STATUS.md#s014)<br>
**Traceability:** B04, B05<br>
**Phụ thuộc:** [SPEC-007-AUTH-PROFILE.md](SPEC-007-AUTH-PROFILE.md); [SPEC-009-ASYNC-ANALYSIS-JOBS.md](SPEC-009-ASYNC-ANALYSIS-JOBS.md); [SPEC-013-PRIVACY-DELETION.md](SPEC-013-PRIVACY-DELETION.md); [SPEC-028-DRILL-ASSESSMENT-RETRY.md](SPEC-028-DRILL-ASSESSMENT-RETRY.md)

## 1. Mục tiêu và phạm vi
Lượt thử, quota và mua lượt/gói qua store.

- B04: Lượt dùng thử và hạn mức
- B05: Mua lượt/gói, quản lý và hủy

Ngoài phạm vi: chức năng thuộc SPEC khác và các phase sau; không mở rộng nếu chưa có ADR được duyệt.

## 2. Input / output và hợp đồng
GET /v1/entitlements; POST /v1/billing/webhooks/revenuecat; ledger reserve/commit/release theo job_id; restore purchases.

Áp dụng quy ước ID, version, error envelope, timestamp, ownership và quota tại [ARCHITECTURE](../ARCHITECTURE.md). API mới phải có OpenAPI; local engine phải có schema fixture. Không tạo endpoint công khai nếu chỉ cần module nội bộ.

## 3. Quy tắc triển khai
- RevenueCat + StoreKit/Play Billing; server xác nhận entitlement, webhook verified và idempotent. Không tin client purchase success.
- Giá, số lượt, thời hạn chưa chốt; config do owner duyệt; không hard-code 99k. Trial cap và hard budget toàn hệ thống.
- Refund/revoke/cancel/renew và restore; hủy gói qua store; không tự trừ lượt nếu job không có kết quả usable theo policy đã duyệt.
- Phân biệt lần nộp mới (có thể tính lượt theo chính sách đã duyệt) với retry kỹ thuật cùng `attempt_id` (không tính lần hai). [S028](SPEC-028-DRILL-ASSESSMENT-RETRY.md) chỉ cung cấp khóa định danh; S014 quyết định lượt và giá, không có số mặc định.

## 4. Acceptance tests
| Test ID | Given | When | Then |
|---|---|---|---|
| S014-T01 | User hết quota | Submit | 429/quota_exceeded, không enqueue |
| S014-T02 | Webhook duplicate/out-of-order | Process | Ledger không trùng; reconcile current entitlement |
| S014-T03 | Job fail/cancel; purchase restore | Run flow | Quota settlement đúng policy, restore xác thực server |

## 5. Nghiệm thu và bàn giao
- Nếu SPEC có thay đổi UI, cung cấp screenshots và hướng dẫn preview, rồi chờ owner duyệt trước DONE theo [UI-REVIEW](../UI-REVIEW.md).
- Test cases trên phải có test tự động khi khả thi, hoặc quy trình kiểm tra thủ công lặp lại được với fixture và bằng chứng; lỗi/thiếu điều kiện ghi BLOCKED, không đánh dấu pass giả.
- Ghi lệnh chạy, môi trường, commit, kết quả thật, log đã loại PII, screenshots/metrics phù hợp tại `tests/evidence/SPEC-014/` (không commit video riêng tư).
- Kiểm tra regressions của các SPEC phụ thuộc; cập nhật [STATUS](../STATUS.md). Nếu đổi contract, scope, dependency, privacy hoặc mục tiêu hiệu năng, tạo ADR trước khi triển khai.
- Chỉ chuyển DONE sau khi acceptance đạt và owner duyệt; nếu chưa đủ dữ liệu/model/license, giữ feature flag tắt.
