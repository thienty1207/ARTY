# ARTY · Mẫu bằng chứng nghiệm thu

Khi có công việc triển khai, sao chép phần dưới đường kẻ vào `tests/evidence/SPEC-NNN/README.md`. Thay các ô trong ngoặc vuông. Tạo một dòng cho từng ID nghiệm thu lấy từ SPEC. Giữ lịch sử các lần chạy lại cần thiết để giải thích thay đổi. Đọc [quy trình UI](../docs/UI-REVIEW.md) và [quy ước trạng thái](../docs/STATUS.md) trước khi cập nhật.

---

# SPEC-[NNN] · [Tên SPEC]

| Mục | Nội dung |
|---|---|
| Ngày, giờ và múi giờ | [Thời điểm thực tế] |
| Phiên bản được kiểm tra | [Nhánh, SHA, thay đổi chưa commit nếu có, build ID nếu có] |
| Phạm vi | [Mã F/B hoặc hạ tầng, thay đổi, phụ thuộc và trạng thái của chúng] |
| Môi trường | [Hệ điều hành, thiết bị, phiên bản SDK, lockfile, cấu hình build] |
| Dữ liệu và dịch vụ | [Dữ liệu tổng hợp hoặc nguồn đã được phép, phiên bản model, dịch vụ giả lập hoặc thật] |
| Trạng thái SPEC | [Theo STATUS] |

## Kết quả từng tiêu chí

| ID | Lệnh hoặc bước thao tác và thư mục chạy | Mong đợi | Thực tế | Kết quả | Bằng chứng hoặc lý do |
|---|---|---|---|---|---|
| [SNNN-Txx] | [Ghi đủ để lặp lại] | [Theo SPEC] | [Ghi điều quan sát được] | [NOT RUN] | [Đường dẫn tương đối hoặc lý do] |

- `PASS` cần kết quả thực tế khớp tiêu chí. `FAIL` ghi sai lệch và cách tái hiện. `NOT RUN` ghi rõ lý do chưa chạy. `BLOCKED` ghi điều kiện cần để tiếp tục. Với tiêu chí duyệt giao diện đang chờ owner, ghi `PENDING OWNER REVIEW` và liên kết tới ảnh.
- [Kết quả kiểm tra liên quan, CI, hồi quy và giới hạn. Với số đo, ghi đơn vị, cỡ mẫu, thiết bị và cách tính. Phân biệt số liệu từ dịch vụ giả lập với dịch vụ thật.]
- [Lỗi còn mở, trường hợp chưa thể xác nhận hoặc ngoại lệ do owner duyệt. Ghi nguyên kết quả thực tế kể cả khi có ngoại lệ.]

## Giao diện

Nếu không đổi UI, ghi `N/A` và bỏ phần hướng dẫn preview. Nếu có thay đổi, dùng ảnh chụp thật với dữ liệu tổng hợp. Chỉ ghi URL dùng trong môi trường phát triển, không kèm thông tin xác thực. Trong báo cáo công khai có thể dùng `<IP-LAN>` và ghi cách lấy địa chỉ hiện tại.

| Mục | Nội dung |
|---|---|
| Trạng thái UI | [NOT STARTED / PENDING OWNER REVIEW / APPROVED / N/A] |
| Mở preview | [Thư mục chạy, lệnh, phiên bản Flutter, URL Brave và đường vào màn hình] |
| Xem qua LAN | [Cách lấy URL và QR, thiết bị sử dụng và kết quả nếu thuộc phạm vi] |
| Ảnh | [Liên kết tương đối trong ui/ theo màn hình, thiết bị, hướng, theme, locale và trạng thái] |
| Release | [Bằng chứng loại bỏ công cụ debug khi SPEC yêu cầu] |
| Duyệt giao diện | [Phiên bản đã xem, ngày, phản hồi, xác nhận thực tế hoặc đang chờ] |

## Bàn giao

- [Dung lượng ổ C trước/sau khi chạy `scripts\cleanup_disk.ps1`, các bước dọn đã chạy và bước bị bỏ qua (AGENTS §8).]
- [Tổng hợp kết quả theo từng nhóm trạng thái, ID còn thiếu và bước gỡ vướng.]
- [Owner đã nghiệm thu SPEC hay đang chờ, ngày và tham chiếu nếu có. Duyệt UI không tự động đồng nghĩa duyệt SPEC.]
- [Bước tiếp theo cụ thể và file liên quan. Đồng bộ dòng SPEC và handoff trong docs/STATUS.md.]
