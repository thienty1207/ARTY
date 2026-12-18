# SPEC-013 — Privacy Deletion

**Phase 2:** MVP thương mại – Ra mắt bản dùng thử<br>
**Trạng thái:** [S013 · tiến độ và bằng chứng](../STATUS.md#s013)<br>
**Traceability:** B03<br>
**Phụ thuộc:** [SPEC-007-AUTH-PROFILE.md](SPEC-007-AUTH-PROFILE.md); [SPEC-008-DIRECT-UPLOAD.md](SPEC-008-DIRECT-UPLOAD.md); [SPEC-009-ASYNC-ANALYSIS-JOBS.md](SPEC-009-ASYNC-ANALYSIS-JOBS.md); [SPEC-012-HISTORY-PROGRESS.md](SPEC-012-HISTORY-PROGRESS.md); [SPEC-027-TRAINING-SESSION.md](SPEC-027-TRAINING-SESSION.md); [SPEC-028-DRILL-ASSESSMENT-RETRY.md](SPEC-028-DRILL-ASSESSMENT-RETRY.md)

## 1. Mục tiêu và phạm vi
Quản lý lưu trữ, quyền riêng tư, xóa video và tài khoản.

- B03: Quyền riêng tư, quản lý/xóa video hoặc tài khoản

Ngoài phạm vi: chức năng thuộc SPEC khác và các phase sau; không mở rộng nếu chưa có ADR được duyệt.

## 2. Input / output và hợp đồng
GET /v1/me/privacy; DELETE /v1/videos/{id}; DELETE /v1/me; deletion request receipt/status; audit tombstone tối thiểu.

Áp dụng quy ước ID, version, error envelope, timestamp, ownership và quota tại [ARCHITECTURE](../ARCHITECTURE.md). API mới phải có OpenAPI; local engine phải có schema fixture. Không tạo endpoint công khai nếu chỉ cần module nội bộ.

## 3. Quy tắc triển khai
- Private mặc định; delete vô hiệu truy cập ngay, cancel jobs và invalidate signed links bằng TTL ngắn/ xóa object; không hứa thu hồi bản đã tải.
- Khi nhận xóa tài khoản, đánh dấu tài khoản ngừng hoạt động và thu hồi mọi phiên, token xác minh và token khôi phục của [S007](SPEC-007-AUTH-PROFILE.md) trong cùng giao dịch. Chặn đăng nhập, gia hạn và khôi phục trong khi dọn dữ liệu.
- Dọn object, derivatives, caches, Gemini files khi có; backup retention và nghĩa vụ lưu giao dịch được mô tả; draft retention 30 ngày video cloud / 7 ngày temp / 30 ngày backup, owner duyệt.
- Không log raw media, token, PII. Production không gửi video khách tới free tier nếu điều khoản/consent chưa phù hợp.
- Dữ liệu mới của [S027](SPEC-027-TRAINING-SESSION.md) và [S028](SPEC-028-DRILL-ASSESSMENT-RETRY.md) (buổi tập, bài, lần nộp, Final Challenge, kết quả dẫn xuất) thuộc phạm vi owner scope, retention (chưa duyệt) và xóa theo video hoặc tài khoản (S027-T13, S028-T19).

## 4. Acceptance tests
| Test ID | Given | When | Then |
|---|---|---|---|
| S013-T01 | Video đang phân tích | Delete | Access bị chặn, job không publish, object cleanup được theo dõi |
| S013-T02 | User xóa account | Confirm | Session revoke, dữ liệu liên quan purge theo policy, thông báo trạng thái |
| S013-T03 | Object deletion lỗi tạm thời | Retry | Tombstone vẫn chặn, retry có audit |

## 5. Nghiệm thu và bàn giao
- Nếu SPEC có thay đổi UI, cung cấp screenshots và hướng dẫn preview, rồi chờ owner duyệt trước DONE theo [UI-REVIEW](../UI-REVIEW.md).
- Test cases trên phải có test tự động khi khả thi, hoặc quy trình kiểm tra thủ công lặp lại được với fixture và bằng chứng; lỗi/thiếu điều kiện ghi BLOCKED, không đánh dấu pass giả.
- Ghi lệnh chạy, môi trường, commit, kết quả thật, log đã loại PII, screenshots/metrics phù hợp tại `tests/evidence/SPEC-013/` (không commit video riêng tư).
- Kiểm tra regressions của các SPEC phụ thuộc; cập nhật [STATUS](../STATUS.md). Nếu đổi contract, scope, dependency, privacy hoặc mục tiêu hiệu năng, tạo ADR trước khi triển khai.
- Chỉ chuyển DONE sau khi acceptance đạt và owner duyệt; nếu chưa đủ dữ liệu/model/license, giữ feature flag tắt.
