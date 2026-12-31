# Màn hình chọn người: bố cục và chữ sau Prompt 18

31/12/2026 · P18-D2b · tiếp [đề xuất Prompt 17](prompt17-person-screens.md) · **Chờ Owner duyệt** (PENDING OWNER REVIEW). Chỉ có trong gallery bản debug, dùng hình vẽ; app thật chưa nối tới các màn hình này.

## Đã đổi

- Nội dung nằm giữa khoảng trống; ảnh lấy phần cao còn lại; nút ở đáy. Máy nằm ngang giữ hai cột. Chữ lớn thì cuộn, nút vẫn tới được.
- Chỉ thấy một người: hỏi "Đây là bạn phải không?", một chạm là xong.
- Đang đo: mỗi video một thẻ (ảnh người đã chọn, tên, đang làm gì, thanh tiến độ). Thanh chỉ có phần thật; chưa biết thì chạy không định lượng; không có phần trăm bịa.
- Mất dấu: ghi đã đo bao nhiêu giây, dưới nút dùng đoạn đã đo.
- Thêm hai màn: không thấy rõ người ở lúc đã chọn; dừng đo vì rời app.
- Video không đọc được: có tiêu đề ngắn trước lời giải thích. 10-bit và HDR nay là hai câu khác nhau.

## Chữ mới

| Chỗ | Tiếng Việt | English |
|---|---|---|
| Một người, video của mình | Đây là bạn phải không? | Is this you? |
| Một người, video tham chiếu | Đây là cầu thủ cần so sánh phải không? | Is this the player to compare with? |
| Gợi ý khi một người | Không phải người này? Kéo sang lúc khác. | Not this person? Move to another moment. |
| Nút khi một người | Đúng, theo người này | Yes, follow this person |
| Mốc chạm bóng | ARTY tin theo mốc này và không tự kiểm tra được: chọn sai lúc thì các giai đoạn cũng sai. | ARTY relies on this mark and cannot check it: a wrong moment gives wrong phases. |
| Thẻ: chờ | Đang chờ tới lượt | Waiting its turn |
| Thẻ: theo người | Đang theo người đã chọn | Following the chosen person |
| Thẻ: số khung | 132 / 480 khung hình | 132 / 480 frames |
| Thẻ: tính góc | Đang tính các góc | Working out the angles |
| Thẻ: kết thúc | Đã xong · Đã dừng | Done · Stopped |
| Mất dấu | Đã đo 4,2 trên 8,0 giây | 4.2 of 8.0 seconds measured |
| Không thấy người: tiêu đề | Không thấy rõ người ở giây 4,2 | No one to follow at 4.2 s |
| Không thấy người: nên làm gì | Hãy chọn lại ở lúc thấy rõ toàn thân và không có ai đứng sát bên. | Choose again at a moment where the whole body is clear and no one stands close. |
| Đã dừng: tiêu đề | Đã dừng đo | Measuring stopped |
| Đã dừng: giải thích | Bạn đã rời ứng dụng nên ARTY dừng đo. Các lựa chọn của bạn vẫn còn. | You left the app, so ARTY stopped. Your choices are still here. |
| Đã dừng: nút | Đo lại | Measure again |
| Không đọc được: không thấy ai | Không thấy ai trong video này | No one found in this video |
| Không đọc được: hình kém | Hình chưa đủ rõ | The picture isn't clear enough |
| Không đọc được: lỗi app | ARTY gặp lỗi | ARTY ran into a problem |
| Không đọc được: lý do khác | Video này chưa dùng được | This video can't be used |

## Ảnh

14 ảnh trong [prompt-18/](prompt-18/), chụp từ bản xem thử thật bằng Playwright (Chromium trên laptop): `01`–`08` mỗi màn ở 390×844 sáng tiếng Việt; `09`–`11` tối (`11` tiếng Anh); `12` cỡ chữ 200 %; `13` tablet 1024×768; `14` nằm ngang 844×390. Nút tròn góc trên phải là thanh công cụ xem thử. Trình duyệt máy tính vẽ nút thấp hơn trên điện thoại; test trên nền Android kiểm tra vùng chạm từ 48.

Xem lại: trong `frontend/`, chạy `flutter run -d web-server --web-hostname localhost --web-port 8123`, mở `http://localhost:8123/#/__preview`, mục "Person selection (proposed)".

## Chưa kiểm

Chưa thử trên điện thoại thật và chưa nghe bằng trình đọc màn hình. Bản release không build lại trong đợt này.
