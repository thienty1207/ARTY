# SPEC-018 — Reference Library

**Phase 3:** Pro Comparison – Phân tích chuyên sâu<br>
**Trạng thái:** [S018 · tiến độ và bằng chứng](../STATUS.md#s018)<br>
**Traceability:** F33<br>
**Phụ thuộc:** [SPEC-013-PRIVACY-DELETION.md](SPEC-013-PRIVACY-DELETION.md); [SPEC-017-PRO-OVERLAY-SIMILARITY.md](SPEC-017-PRO-OVERLAY-SIMILARITY.md)

## 1. Mục tiêu và phạm vi
Thư viện clip kỹ thuật hợp pháp, có hướng dẫn và nguồn.

- F33: Thư viện kỹ thuật mẫu

Ngoài phạm vi: chức năng thuộc SPEC khác và các phase sau; không mở rộng nếu chưa có ADR được duyệt.

## 2. Input / output và hợp đồng
GET /v1/references?skill=...; admin draft/publish/withdraw; output: license metadata, clip, guide, supported rubric.

Áp dụng quy ước ID, version, error envelope, timestamp, ownership và quota tại [ARCHITECTURE](../ARCHITECTURE.md). API mới phải có OpenAPI; local engine phải có schema fixture. Không tạo endpoint công khai nếu chỉ cần module nội bộ.

## 3. Quy tắc triển khai
- Chỉ clip tự sản xuất hoặc có quyền phân phối, lưu license scope/expiry/territory; không scrape/download trái phép.
- Hết hạn hoặc withdrawal => ngừng cấp quyền, loại khỏi thư viện; không hàm ý cầu thủ bảo trợ.
- Clip mẫu bài tập ([S027](SPEC-027-TRAINING-SESSION.md)) và clip tham chiếu của Final Challenge ([S028](SPEC-028-DRILL-ASSESSMENT-RETRY.md)) dùng chung metadata quyền sử dụng ở đây; hết quyền thì bài hiển thị fallback văn bản và Final Challenge bỏ đối chiếu tham chiếu.

## 4. Acceptance tests
| Test ID | Given | When | Then |
|---|---|---|---|
| S018-T01 | Clip thiếu license | Publish | Blocked |
| S018-T02 | License hết hạn | Browse/play | Ẩn clip và không cấp URL mới |

## 5. Nghiệm thu và bàn giao
- Nếu SPEC có thay đổi UI, cung cấp screenshots và hướng dẫn preview, rồi chờ owner duyệt trước DONE theo [UI-REVIEW](../UI-REVIEW.md).
- Test cases trên phải có test tự động khi khả thi, hoặc quy trình kiểm tra thủ công lặp lại được với fixture và bằng chứng; lỗi/thiếu điều kiện ghi BLOCKED, không đánh dấu pass giả.
- Ghi lệnh chạy, môi trường, commit, kết quả thật, log đã loại PII, screenshots/metrics phù hợp tại `tests/evidence/SPEC-018/` (không commit video riêng tư).
- Kiểm tra regressions của các SPEC phụ thuộc; cập nhật [STATUS](../STATUS.md). Nếu đổi contract, scope, dependency, privacy hoặc mục tiêu hiệu năng, tạo ADR trước khi triển khai.
- Chỉ chuyển DONE sau khi acceptance đạt và owner duyệt; nếu chưa đủ dữ liệu/model/license, giữ feature flag tắt.
