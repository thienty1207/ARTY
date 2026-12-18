# SPEC-008 — Direct Upload

**Phase 2:** MVP thương mại – Ra mắt bản dùng thử<br>
**Trạng thái:** [S008 · tiến độ và bằng chứng](../STATUS.md#s008)<br>
**Traceability:** Enabler kỹ thuật (không tính vào 50+6)<br>
**Phụ thuộc:** [SPEC-002-VIDEO-INPUT.md](SPEC-002-VIDEO-INPUT.md); [SPEC-007-AUTH-PROFILE.md](SPEC-007-AUTH-PROFILE.md)

## 1. Mục tiêu và phạm vi
Upload R2 trực tiếp, tiếp tục khi mất mạng, kiểm tra sở hữu và hoàn tất.

- Hạ tầng/điều kiện nghiệm thu; không thêm chức năng sản phẩm.

Ngoài phạm vi: chức năng thuộc SPEC khác và các phase sau; không mở rộng nếu chưa có ADR được duyệt.

## 2. Input / output và hợp đồng
POST /v1/uploads → upload_id, signed PUT hoặc multipart part URLs; POST /v1/uploads/{id}/complete → video_id; DELETE ... → abort; GET ... → state.

Áp dụng quy ước ID, version, error envelope, timestamp, ownership và quota tại [ARCHITECTURE](../ARCHITECTURE.md). API mới phải có OpenAPI; local engine phải có schema fixture. Không tạo endpoint công khai nếu chỉ cần module nội bộ.

## 3. Quy tắc triển khai
- Private bucket, object key do server tạo theo owner; URL TTL đề xuất 15 phút; không ghi URL vào logs.
- Single PUT cho clip nhỏ; multipart với upload ID, part number/ETag persist và renew, size limit, cleanup orphan; không nhầm multipart với HTML POST.
- HEAD kiểm tra size/key, probe file trong worker/quarantine trước ready; xác minh checksum nếu hỗ trợ. Finalize idempotent; quota reservation và release.
- Upload phục vụ hai mục đích: clip phân tích và clip nộp bài ([S028](SPEC-028-DRILL-ASSESSMENT-RETRY.md)). Ghi `purpose` (`analysis`, `drill_attempt`, `final_challenge`) vào metadata upload để quota và xóa phân biệt được; cơ chế owner-scope, resume và quarantine không đổi.

## 4. Acceptance tests
| Test ID | Given | When | Then |
|---|---|---|---|
| S008-T01 | 100 users nhận URL đồng thời | Initiate/PUT/complete | 100 object riêng; byte video không qua FastAPI |
| S008-T02 | Mạng rớt sau part 2 | Resume | Chỉ upload part còn thiếu; checksum/size hợp lệ |
| S008-T03 | URL hết hạn, key người khác, file vượt limit | Complete | Renew có auth; từ chối trái quyền và oversize; cleanup |

## 5. Nghiệm thu và bàn giao
- Nếu SPEC có thay đổi UI, cung cấp screenshots và hướng dẫn preview, rồi chờ owner duyệt trước DONE theo [UI-REVIEW](../UI-REVIEW.md).
- Test cases trên phải có test tự động khi khả thi, hoặc quy trình kiểm tra thủ công lặp lại được với fixture và bằng chứng; lỗi/thiếu điều kiện ghi BLOCKED, không đánh dấu pass giả.
- Ghi lệnh chạy, môi trường, commit, kết quả thật, log đã loại PII, screenshots/metrics phù hợp tại `tests/evidence/SPEC-008/` (không commit video riêng tư).
- Kiểm tra regressions của các SPEC phụ thuộc; cập nhật [STATUS](../STATUS.md). Nếu đổi contract, scope, dependency, privacy hoặc mục tiêu hiệu năng, tạo ADR trước khi triển khai.
- Chỉ chuyển DONE sau khi acceptance đạt và owner duyệt; nếu chưa đủ dữ liệu/model/license, giữ feature flag tắt.
