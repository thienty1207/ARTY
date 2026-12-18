# SPEC-002 — Video Input

**Phase 1:** PoC – Chứng minh giá trị cốt lõi<br>
**Trạng thái:** [S002 · tiến độ và bằng chứng](../STATUS.md#s002)<br>
**Traceability:** F09, F11, F25, B01<br>
**Phụ thuộc:** [SPEC-001-FOUNDATION.md](SPEC-001-FOUNDATION.md)

## 1. Mục tiêu và phạm vi
Nhập hai clip, xác nhận quyền sử dụng và kiểm tra chất lượng.

- F09: Tải video cá nhân
- F11: Kiểm tra chất lượng video
- F25: Tải video tham chiếu
- B01: Quyền sử dụng video và đồng ý xử lý

Ngoài phạm vi: chức năng thuộc SPEC khác và các phase sau; không mở rộng nếu chưa có ADR được duyệt.

## 2. Input / output và hợp đồng
Input PoC: bắt buộc video cá nhân và tham chiếu; phân tích chỉ một video để sau PoC và cần SPEC/rubric hợp lệ. skill=shooting_basic, chân thuận, consent; output: manifest metadata, quality flags, status ready/rejected; PoC dùng file local.

Áp dụng quy ước ID, version, error envelope, timestamp, ownership và quota tại [ARCHITECTURE](../ARCHITECTURE.md). API mới phải có OpenAPI; local engine phải có schema fixture. Không tạo endpoint công khai nếu chỉ cần module nội bộ.

## 3. Quy tắc triển khai
- Một người toàn thân, góc quay tương đương; gợi ý 10–30 giây, tối đa 60 giây/100 MB mỗi clip (giới hạn đề xuất, cấu hình được).
- MP4/MOV theo khả năng giải mã; xác thực bằng probe, không tin extension/MIME; không tự tải URL YouTube.
- Thiếu sáng, che khuất, cắt chân hoặc góc không phù hợp: cảnh báo hoặc từ chối với lý do; không sinh điểm.
- Manifest v1 (hai clip: cá nhân và tham chiếu) giữ nguyên. Luồng nộp một clip của [S028](SPEC-028-DRILL-ASSESSMENT-RETRY.md) và chế độ Analyze My Technique cần một phiên bản manifest một clip riêng; quyết định hợp đồng đó (kèm ADR nếu đổi v1) thuộc lúc triển khai S028, không thuộc S002. Màn nhập hai clip hướng dẫn rõ góc quay và điều kiện clip tham chiếu theo [DESIGN](../DESIGN.md#3-information-architecture).

## 4. Acceptance tests
| Test ID | Given | When | Then |
|---|---|---|---|
| S002-T01 | Hai clip hợp lệ, đã consent | Chọn clip và kiểm tra | Hiển thị thumbnail, thời lượng, trạng thái ready |
| S002-T02 | File giả video hoặc > giới hạn | Nhập video | Từ chối, không tạo job |
| S002-T03 | Chưa đồng ý xử lý hoặc không đủ toàn thân | Bấm phân tích | Không upload khi thiếu consent; video thiếu dữ liệu có cảnh báo rõ |

## 5. Nghiệm thu và bàn giao
- Nếu SPEC có thay đổi UI, cung cấp screenshots và hướng dẫn preview, rồi chờ owner duyệt trước DONE theo [UI-REVIEW](../UI-REVIEW.md).
- Test cases trên phải có test tự động khi khả thi, hoặc quy trình kiểm tra thủ công lặp lại được với fixture và bằng chứng; lỗi/thiếu điều kiện ghi BLOCKED, không đánh dấu pass giả.
- Ghi lệnh chạy, môi trường, commit, kết quả thật, log đã loại PII, screenshots/metrics phù hợp tại `tests/evidence/SPEC-002/` (không commit video riêng tư).
- Kiểm tra regressions của các SPEC phụ thuộc; cập nhật [STATUS](../STATUS.md). Nếu đổi contract, scope, dependency, privacy hoặc mục tiêu hiệu năng, tạo ADR trước khi triển khai.
- Chỉ chuyển DONE sau khi acceptance đạt và owner duyệt; nếu chưa đủ dữ liệu/model/license, giữ feature flag tắt.
