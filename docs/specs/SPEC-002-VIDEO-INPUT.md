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

**Vòng đời, consent và tính toàn vẹn** (làm rõ theo [ADR-025](../DECISIONS.md#adr-025), manifest vẫn là v1):

| Chủ đề | Quy tắc |
|---|---|
| Hủy chọn file | Không đổi gì: clip cũ, câu trả lời, consent và cả lỗi chưa được xử lý trước đó đều giữ nguyên |
| Chọn lỗi khi đang có clip (từ chối quyền, picker lỗi, không đọc được, vượt dung lượng, hết thời gian) | Clip cũ (dùng được hay đang bị từ chối) **được giữ và nói rõ là vẫn đang dùng**; có nút thử lại và giữ clip hiện tại. Chưa chọn một trong hai thì không qua bước và **không có manifest ở cả hai trạng thái**: việc chờ quyết định được ưu tiên trước mọi kết luận cặp, kể cả `rejected` (Prompt 09) |
| File mới đọc được nhưng vi phạm giới hạn (ví dụ dài quá 60 giây) | Thay clip cũ và hiện là bị từ chối |
| Đang mở picker hoặc đang đọc file | Không có kết luận `ready` hay `rejected`; không bấm tiếp được; kết quả đến muộn của file đã bỏ không ghi đè và file tạm được xóa |
| Consent xử lý | Gắn với **đúng cặp clip trên màn hình**. Thêm, xóa hoặc thay clip thì rút consent, hủy đo, xóa số đo và thu hồi manifest. Chỉ đo khi clip đó đã xác nhận quyền **và** consent còn hiệu lực |
| Xác nhận quyền | Riêng từng clip, trước khi mở picker. Khác consent xử lý; S002 không có consent cloud |
| Pick được Android trả lại sau khi đóng app | Không tự gán vai trò, không tự xác nhận quyền. Người dùng chọn video đó là của mình hay tham chiếu rồi xác nhận quyền; trước đó không đo, không có manifest |
| Trả lời "Chưa chắc" về ánh sáng | Ghi `low_light_unsure_reported` (cảnh báo, không chặn), khác `low_light_reported`. "Chưa chắc" không bao giờ thành "Có" hay "Không" |
| Manifest | Một hàm domain sinh cờ cho cả ghi và đọc. Từ chối: id không mờ hoặc trùng; cờ không khớp dữ kiện (mã, mức, nguồn); độ sáng thiếu phương pháp, ngoài 0–1, không consent hoặc trên clip bị từ chối; kích thước hiển thị không khớp kích thước và góc xoay. Lỗi không lặp lại nội dung file |
| Giới hạn tùy chỉnh | Kết luận được tính lại từ metadata bằng giới hạn đang dùng ở mọi nơi; giới hạn vô nghĩa (≤ 0, khoảng gợi ý ngược, độ sáng ngoài 0–1 hoặc NaN) ném lỗi khi tạo ở **mọi chế độ build**, không dựa vào `assert` (Prompt 09) |
| Thumbnail | Android: JPEG do native tạo. Web: một khung hình cạnh dài ≤ 320 px do trình duyệt cắt trong trang, sau object URL được thu hồi cùng clip; lỗi hoặc quá 10 giây thì dùng hình thay thế. Cắt thumbnail không phải phân tích nội dung và không tạo số đo |
| Điều hướng | Lối vào: Home → tab Analyze → `Compare with Idol` (luồng che thanh tab, [ADR-026](../DECISIONS.md#adr-026)). Back (app bar, hệ thống, trình duyệt) lùi đúng một bước (Confirm → Review → Add) và giữ clip, câu trả lời; từ Add về màn đã mở luồng. Mở thẳng `/analysis/new` thì Back về Analyze. Forward không khôi phục phiên đã đóng và không để lại lần Back nào không đổi gì trên màn (Prompt 10). Tải lại trang thì mất phiên (không lưu nháp) và không hiện bước thiếu dữ liệu. **Cần Owner xác nhận (Prompt 10):** câu về mở thẳng URL đúng với mũi tên app bar và Back của Android. Back của **trình duyệt** khi mở thẳng URL đi theo lịch sử trình duyệt (về trang trước đó, hoặc không làm gì nếu không có): app không chèn mục lịch sử giả để giữ người dùng lại. Muốn Back của trình duyệt cũng về Analyze là một thay đổi hành vi, làm riêng |
| Metadata không thể có (Prompt 09) | Góc xoay chỉ 0/90/180/270; fps hữu hạn và > 0; độ sâu bit > 0. Adapter nền tảng đổi giá trị sai thành "không biết" (không đoán); nếu vẫn tới domain thì clip bị từ chối (`metadataInvalid`) và manifest từ chối ghi/đọc ở cả hai trạng thái |
| Thời gian trong manifest (Prompt 09) | Chỉ `YYYY-MM-DDTHH:MM:SS`, tùy chọn phần lẻ 1–6 chữ số, và `Z`; kiểm ngày theo tháng (kể cả năm nhuận), giờ, phút, giây. Không để `DateTime` tự cuộn ngày sai. Không áp thứ tự giữa các mốc (chưa có yêu cầu) |
| Số đo trong manifest (Prompt 09) | Độ sáng chỉ được ghi khi có consent, **đã xác nhận quyền của đúng clip đó** và clip không bị từ chối, ở cả `ready` lẫn `rejected` |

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

**Regression bắt buộc** (không thêm test ID mới): thay video bị hủy, lỗi, thành công và kết quả đến muộn cho cả hai vai trò; consent sau khi đổi cặp; manifest đọc lại đúng bản đã ghi và từ chối bản tự mâu thuẫn; biên của giới hạn mặc định và tùy chỉnh; ma trận Có/Không/Chưa chắc; Back (nút trên app, hệ thống, trình duyệt) và hai lần kích hoạt trước khung hình kế tiếp; metadata không thể có, thời gian sai, giới hạn sai khi tắt assert, ưu tiên lần thay chưa quyết, quyền của số đo, giải phóng file tạm, lối vào từ tab Analyze, đích của Back và thanh tab ẩn trong luồng. Nằm ở `frontend/test/` (gồm `video_input/prompt09_*`, `navigation_test.dart`, `system_overlay_test.dart`), `frontend/tool/verify_runtime_validation.dart` và `frontend/integration_test/`.

## 5. Nghiệm thu và bàn giao
- Nếu SPEC có thay đổi UI, cung cấp screenshots và hướng dẫn preview, rồi chờ owner duyệt trước DONE theo [UI-REVIEW](../UI-REVIEW.md).
- Test cases trên phải có test tự động khi khả thi, hoặc quy trình kiểm tra thủ công lặp lại được với fixture và bằng chứng; lỗi/thiếu điều kiện ghi BLOCKED, không đánh dấu pass giả.
- Ghi lệnh chạy, môi trường, commit, kết quả thật, log đã loại PII, screenshots/metrics phù hợp tại `tests/evidence/SPEC-002/` (không commit video riêng tư).
- Kiểm tra regressions của các SPEC phụ thuộc; cập nhật [STATUS](../STATUS.md). Nếu đổi contract, scope, dependency, privacy hoặc mục tiêu hiệu năng, tạo ADR trước khi triển khai.
- Chỉ chuyển DONE sau khi acceptance đạt và owner duyệt; nếu chưa đủ dữ liệu/model/license, giữ feature flag tắt.
