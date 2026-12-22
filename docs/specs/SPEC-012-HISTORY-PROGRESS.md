# SPEC-012 — History Progress

**Phase 2:** MVP thương mại – Ra mắt bản dùng thử<br>
**Trạng thái:** [S012 · tiến độ và bằng chứng](../STATUS.md#s012)<br>
**Traceability:** F41, F42, F43<br>
**Phụ thuộc:** [SPEC-007-AUTH-PROFILE.md](SPEC-007-AUTH-PROFILE.md); [SPEC-009-ASYNC-ANALYSIS-JOBS.md](SPEC-009-ASYNC-ANALYSIS-JOBS.md); [SPEC-011-SCORING-HIGHLIGHTS.md](SPEC-011-SCORING-HIGHLIGHTS.md)

**Điểm vào giao diện (Prompt 09, [ADR-026](../DECISIONS.md#adr-026)):** tab **Progress** (và `See all` trên Home) mở màn Progress nền: trạng thái rỗng ở release, điểm và biểu đồ mẫu ở debug. Lịch sử thật của SPEC này chưa làm.

## 1. Mục tiêu và phạm vi
Lịch sử, so sánh buổi tập, đồ thị tiến bộ.

- F41: Lịch sử phân tích
- F42: So sánh giữa các buổi tập
- F43: Biểu đồ tiến bộ

Ngoài phạm vi: chức năng thuộc SPEC khác và các phase sau; không mở rộng nếu chưa có ADR được duyệt.

## 2. Input / output và hợp đồng
GET /v1/analyses?cursor=...; GET /v1/progress?skill=...; output: compatible metric series, version, timestamps, missing values.

Áp dụng quy ước ID, version, error envelope, timestamp, ownership và quota tại [ARCHITECTURE](../ARCHITECTURE.md). API mới phải có OpenAPI; local engine phải có schema fixture. Không tạo endpoint công khai nếu chỉ cần module nội bộ.

## 3. Quy tắc triển khai
- SQLite lưu cache metadata và kết quả; sync server authoritative cho cloud records; không upload video offline mặc định.
- So sánh cùng skill, rubric/model compatible, góc quay và điều kiện; ghi rõ gap, không nối số giả.
- Pagination, lazy thumbnails; chỉ chủ tài khoản xem; video hết hạn vẫn có thể còn report tùy chính sách.
- Hợp đồng lịch sử nhận nhiều loại mục: phân tích, và buổi tập/lần nộp do [S027](SPEC-027-TRAINING-SESSION.md) và [S028](SPEC-028-DRILL-ASSESSMENT-RETRY.md) ghi vào. Hiển thị before/after theo chỉ số tương thích. S012 không phụ thuộc S027/S028.

## 4. Acceptance tests
| Test ID | Given | When | Then |
|---|---|---|---|
| S012-T01 | Ba buổi cùng rubric | Xem progress | Thứ tự ngày đúng và metric trace được |
| S012-T02 | Một buổi rubric khác | So sánh | Cảnh báo không tương thích, không tính delta sai |
| S012-T03 | Offline có cache | Mở lịch sử | Xem cache, báo offline; retry sync khi có mạng |

## 5. Nghiệm thu và bàn giao
- Nếu SPEC có thay đổi UI, cung cấp screenshots và hướng dẫn preview, rồi chờ owner duyệt trước DONE theo [UI-REVIEW](../UI-REVIEW.md).
- Test cases trên phải có test tự động khi khả thi, hoặc quy trình kiểm tra thủ công lặp lại được với fixture và bằng chứng; lỗi/thiếu điều kiện ghi BLOCKED, không đánh dấu pass giả.
- Ghi lệnh chạy, môi trường, commit, kết quả thật, log đã loại PII, screenshots/metrics phù hợp tại `tests/evidence/SPEC-012/` (không commit video riêng tư).
- Kiểm tra regressions của các SPEC phụ thuộc; cập nhật [STATUS](../STATUS.md). Nếu đổi contract, scope, dependency, privacy hoặc mục tiêu hiệu năng, tạo ADR trước khi triển khai.
- Chỉ chuyển DONE sau khi acceptance đạt và owner duyệt; nếu chưa đủ dữ liệu/model/license, giữ feature flag tắt.
