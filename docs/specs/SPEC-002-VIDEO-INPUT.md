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

**Bốn tình huống phải phân biệt** (làm rõ acceptance hiện có, không đổi manifest v1):

| Tình huống | Điều kiện | Kết quả |
|---|---|---|
| Clip bị từ chối (cấp clip) | Một clip có lý do từ chối (vượt thời lượng/dung lượng, không phải video, codec…) | Lý do hiện ngay trên clip đó kèm cách sửa. Chưa nói gì về cặp, chưa có manifest nếu thiếu clip kia |
| `SessionRejected` (cấp cặp) | **Cả hai clip đều đã có metadata** và ít nhất một clip bị từ chối | Manifest `status: rejected` kèm đúng lý do của từng clip; được tạo ngay khi cả hai clip ổn định, **không cần tới bước Confirm**; không job, không upload, không phân tích |
| `SessionIncomplete` | Thiếu clip, thiếu quyền, consent, chân thuận, câu trả lời bắt buộc, hoặc còn đang đọc | Không có manifest; liệt kê đúng thứ còn thiếu |
| `SessionReady` | Hai clip hợp lệ và đủ mọi điều kiện, **và** người dùng bấm hành động xác nhận cuối | Manifest `status: ready`. Không bao giờ tự tạo |

Không có manifest khi: chưa có clip nào, chỉ một clip (hợp lệ hay bị từ chối), hoặc một file không đọc được/bị chặn trước khi có metadata (probe lỗi, vượt dung lượng khi chọn, từ chối quyền truy cập). Khi đó không có clip nên không bịa metadata và không mở decoder chỉ để tạo kết quả từ chối. Manifest bị thu hồi ngay khi một thứ nó mô tả thay đổi: thay clip, xóa clip, mở picker để thay, rút consent, đổi chân thuận hay góc quay (manifest `rejected` được dựng lại từ dữ kiện mới nếu cặp vẫn bị từ chối).

**Giới hạn tùy chỉnh.** `VideoManifest.build` và `fromJson` đều nhận `VideoInputLimits`. Khi đọc lại một manifest, phải truyền đúng giới hạn đã dùng để tạo nó: manifest không tự mang giới hạn (để một file bị sửa không thể tự hợp thức hóa). Một clip ghi `accepted` mà metadata vượt giới hạn truyền vào, hoặc danh sách lý do khác tập lý do mà metadata sinh ra (thiếu, thừa, lặp, không hợp lệ; thứ tự không quan trọng) đều bị từ chối.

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
