# Prompt 19 — sửa cho đúng, đo độ chính xác, tăng tốc

Bắt đầu 01/01/2027. SPEC-003 `IN_PROGRESS`. Trang này giữ quyết định của Owner, mục tiêu và tiến độ, để phiên sau làm tiếp mà không cần dán lại prompt.

## Owner quyết định ngày 01/01/2027

| Việc | Quyết định |
|---|---|
| Cách làm | Làm 19A đến 19H theo thứ tự, không hỏi lại giữa các phase; gặp trở ngại thì ghi `BLOCKED` cho đúng phần đó và làm tiếp phần độc lập |
| Thứ tự ưu tiên | đúng, riêng tư, AI đáng tin, trải nghiệm, tốc độ, dễ bảo trì, sẵn sàng cho iOS, chi phí |
| Tiêu chí | không đổi tiêu chí để được PASS, không giấu giới hạn, không kéo dài nghiên cứu khi đã rõ giới hạn |
| Rust | chỉ nghiên cứu và đo; không viết mã, không tạo project, không FFI hay PyO3 |
| Dữ liệu công khai | ghi giấy phép và căn cứ đồng ý **trước** khi tải; chỉ số gộp từ 5 người; không video mạng xã hội, không trẻ em, không tạo tài khoản thay Owner |
| Điện thoại thật, iPhone | `NOT RUN / DEFERRED BY OWNER`; emulator không thay được thiết bị |
| iOS | tài liệu chuẩn bị và phần trừu tượng cần thiết; không viết engine iOS |
| Git, CI | commit, push `origin/main` không force, theo CI của đúng commit |

**Không làm:** SPEC-004, 005, theo bóng, ReID, nhận dạng khuôn mặt, đổi mô hình mặc định, xử lý video trên máy chủ, phát hành, chi phí, học mô hình mới, đổi trang chủ hay thanh điều hướng. Owner duyệt giao diện, chấp nhận ADR và đánh dấu `DONE`.

## Mục tiêu

| Số đo | Mức |
|---|---:|
| Góc trên dữ liệu tổng hợp; Python so với Dart | ≤ 0,1° |
| Gối và hông, MAE / P95 | ≤ 5° / ≤ 10° |
| Số được giữ lại mà sai quá 10° | ≤ 2 % |
| Clip 60 s, 30 hình/giây, cùng emulator | ≤ 90 s, cố gắng ≤ 60 s |

Không được đạt bằng cách từ chối gần hết. Tốc độ chỉ nhận khi đo lại nhiều lần vẫn nhanh hơn, không mất độ đúng, và gỡ ra được.

## 19A — Lỗi về tính đúng

| Mã | Mức | Lỗi | Nguyên nhân gốc | Sửa | Kiểm | Trạng thái |
|---|---|---|---|---|---|---|
| W36 | HIGH | Khai khác chân thuận thì mọi cú sút bị từ chối, hoặc chân trụ bị gọi là chân sút | engine tin chân người dùng khai thay vì nhìn chuyển động | chân sút lấy từ chuyển động quanh mốc; chân khai chỉ được ghi lại ([ADR-034](../../../docs/DECISIONS.md#adr-034)) `ac0ecee`, `c4be419`, `8c692da` | 106 ca dùng chung cho Python và Dart | FIXED AND VERIFIED |
| W37 | HIGH | Đánh dấu vào chỗ không có cú sút vẫn có giai đoạn cú sút, tới 73–88 % | mốc được nhận mà không hỏi chuyển động | mốc phải được chuyển động ủng hộ, nếu không thì nêu lý do | [trang cú sút](phases/prompt19-kicks.md): 88 % → 8,3 % / 9,7 % | FIXED, còn phần FAIL ở 19B |
| W38 | MEDIUM | Hai mức so sánh rơi khỏi báo cáo mà không ai thấy | danh sách mức không cố định | mọi mức nằm trong một danh sách; thiếu một mức là không có kết quả đạt `02a5ef4` | test của chương trình chấm | FIXED AND VERIFIED |
| W39 | MEDIUM | Con số 367/426 đo bằng bản 7 mà app dùng bản 3 | phép đo không ghi phiên bản nó chạy | chạy lại 450 lượt bằng đúng bản 3: 367/426, 0 lần nhầm người ([trang](subject/prompt19-w39.md)) | phép đo nay ghi và kiểm phiên bản | FIXED AND VERIFIED |
| W40 | HIGH | Mắt cá chân sút mất dấu ở những hình cuối thì chân trụ bị gọi là chân sút (QA tìm) | tới 200 ms không thấy vẫn được tính là "đã thấy" | quãng đường lúc mất dấu cho biết tốc độ tối thiểu; mất lâu hơn thì từ chối `c7ed622` | 29 → 0 lần nhầm trên 31.896 lượt thử | FIXED, chờ QA kiểm lại |
| W41 | MEDIUM | Mắt cá chưa từng thấy vẫn được coi là bằng chứng ở clip dưới 0,2 s (QA tìm) | như trên | như trên | test riêng | FIXED, chờ QA kiểm lại |
| W42 | LOW | Dart nhận tài liệu có giai đoạn mà không có chân sút (QA tìm) | thiếu một phép kiểm | `phase_inconsistent` `c7ed622` | test riêng | FIXED, chờ QA kiểm lại |

## Nghiệm thu

| Phần | Trạng thái |
|---|---|
| 19A | mã xong; còn QA kiểm lại W40–W42 và chạy lại emulator trên mã cuối |
| 19B | quy tắc đã chọn (K3); bảng điều kiện chưa tổng hợp |
| 19C đến 19H | chưa làm |
