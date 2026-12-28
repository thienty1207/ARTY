# Chọn người thực hiện: thiết kế thử nghiệm

28/12/2026 · Prompt 16C · [ADR-031](../../../../docs/DECISIONS.md#adr-031) phương án 3 · **EXPERIMENTAL / NOT APPROVED FOR PRODUCTION.** Trang này và [`prompt16c-criteria.json`](prompt16c-criteria.json) được viết trước khi có mã và trước mọi kết quả của prototype.

## 1. Chỗ đứng

`backend/app/tools/subject_select.py`, chạy bằng tay như `subject_check`. Không file nào của app, API, worker hay pipeline gọi tới nó. Không đổi hợp đồng `arty.pose_motion`, không đổi model, ngưỡng tin cậy hay thư viện.

Prototype bọc quanh model qua giao diện `PoseEstimator` có sẵn: nhận một hình đầy đủ, trả về một tư thế của người đã chọn, hoặc không trả gì. Nhờ vậy bước đọc video, PTS, góc và pha vẫn là mã của engine, không có bản thứ hai.

## 2. Đầu vào

`arty.subject_selection` phiên bản 1: `time_ms` của một khung hình có thật, và đúng một trong hai:

- `point`: `x`, `y` trong 0–1 của hình đã dựng thẳng;
- `box`: `left`, `top`, `right`, `bottom`, cùng hệ tọa độ.

Tracker chỉ được dùng: lựa chọn này, khung hình hiện tại và các khung đã xử lý. Khung trước lúc chọn không có tư thế (`before_selection`). Nhãn, tên file và mô tả kịch bản không bao giờ được truyền vào.

## 3. Các phương án

| | Vùng đưa cho model | Khi nào không trả lời |
|---|---|---|
| A | cả hình | model không thấy ai, hoặc thấy nhiều người |
| B | như A | thêm: `arty.subject_check` v1 giữ lại cả clip |
| C | một vùng cố định quanh người được chọn | như A, trong vùng đó |
| D | vùng đi theo người được chọn | thêm: mọi lúc không chắc còn là người đó |

**Bắt đầu.** Từ khung người dùng xác nhận, hoặc từ điểm chạm với vài cỡ vùng quanh điểm đó, model phải cho ra đúng một người chứa lựa chọn. Không có ai: `nobody_there`. Hai người đều hợp: `more_than_one_there`. Không tự chọn thay người dùng.

**Theo.** Ở mỗi khung, D nhận một tư thế khi có đủ:

1. ở trong tầm một cơ thể đi tới được kể từ khung đã xác nhận gần nhất, và cỡ người không đổi quá mức (giới hạn của `subject_check` v1, cùng cách tính);
2. không có người thứ hai cũng hợp với điều 1;
3. phần thân trong hình vẫn là phần thân của khung đã xác nhận gần nhất. Cách so điểm ảnh được chọn trên các clip `development`, đơn giản nhất mà đủ.

Không đủ thì khung đó không có tư thế, kèm lý do. Tư thế cũ không bao giờ được dùng lại để tạo số đo.

**Mất dấu.** Quá 500 ms không xác nhận được (giới hạn của `subject_check` v1) là mất hẳn: các khung còn lại của clip không có tư thế, dù trong hình có ai. Trong 500 ms đó, bắt lại phải thỏa đủ ba điều trên. Prototype không tự bắt lại sau một lần mất dài, vì không có cách nào biết đó vẫn là người cũ; ứng dụng thật sẽ phải hỏi lại người dùng.

**Điều nó không thể biết.** Người dùng chọn nhầm ngay từ đầu thì D bám đúng người đã chọn, tức là sai người thực hiện. Kết quả này được báo riêng, không tính là tracker đổi người.

## 4. Hình học

- Vùng là phần giao của một hình chữ nhật với hình gốc, tính bằng điểm ảnh nguyên. Không phóng to, không thêm viền: model tự co giãn và giữ tỷ lệ.
- Điểm khớp được đổi về hình gốc: `x = (trái + x' × rộng_vùng) / rộng_hình`, tương tự cho `y`; `z` nhân `rộng_vùng / rộng_hình` vì MediaPipe cho `z` theo bề rộng ảnh. PTS không đổi.
- Điểm khớp mà model đoán ra **ngoài vùng** nhưng còn trong hình là điểm model chưa nhìn thấy: ghi null, không ghi số. Ngoài hình thì theo quy tắc `out_of_frame` có sẵn.
- Kiểm bằng model giả biết trước đáp án: sai số tọa độ và góc sau khi cắt và đổi về, ở mép hình, ở 0°, 90°, 180°, 270°.

## 5. Tách dữ liệu

Bộ dựng clip và phần chấm do QA viết, tracker do AI & CV viết. Lúc chạy benchmark, container của tracker chỉ có video mang tên vô nghĩa, lựa chọn, model và `backend/app`. Một test chứng minh: đổi các khung hình phía sau không làm đổi kết quả của các khung phía trước.

Clip `development` là những clip duy nhất được xem khi viết tracker. Trước khi chạy phần còn lại, mã được commit; sửa sau đó phải ghi lý do và chạy lại tất cả.

## 6. Đã làm khác thiết kế, trước khi chạy benchmark

28/12/2026. Mã: `backend/app/tools/subject_select.py`, phiên bản 1; bộ chạy: `backend/tests/support/select_run.py`. Các giới hạn dưới đây được chọn trên 16 clip `development`, nên kết quả trên 16 clip đó không nói gì về clip mới.

| | Giá trị | Vì sao |
|---|---|---|
| Lề của vùng đang theo | tầm đi tới + 0,25 cơ thể, tối đa 1,0 | Không có mức tối đa thì sau vài khung bị che, vùng to ra và người nhỏ biến mất khỏi mắt model |
| Lề của vùng cố định (C) | 1,0 cơ thể | như trên |
| Cỡ vùng quanh điểm chạm | 0,25; 0,5; 1 cạnh dài của hình | chọn lần đầu, chưa thử giá trị khác |
| Lề quanh khung người dùng | 0,5 cạnh dài của khung | chọn lần đầu, chưa thử giá trị khác |
| So phần thân | tương quan màu đã chuẩn hóa ≥ 0,6 | bị từ chối cao nhất 0,553; được nhận thấp nhất 0,615. **Khoảng hở hẹp** |

- **So phần thân trước, rồi mới đếm "hai người đều hợp".** Làm ngược lại thì người đứng cạnh khóa mất người được chọn sau một khung bị lỡ.
- **C dùng hai lượt nạp model:** một lượt ở chế độ ảnh để tìm người, một lượt ở chế độ video như app cho vùng cố định.
- **D0** là D bỏ phép so phần thân. Trên clip `development` có hai người, D0 bám nhầm 49 khung và nhận 4 clip sai; D bám nhầm 0. Vì vậy phép so được giữ, dù làm mất vài khung đúng.
- Phép so phần thân chỉ nhìn màu áo quần ở vùng vai–hông của khung gần nhất. Hai người mặc giống nhau thì nó không phân biệt được. Nó không nhận dạng ai và không lưu gì sau khi clip kết thúc.
