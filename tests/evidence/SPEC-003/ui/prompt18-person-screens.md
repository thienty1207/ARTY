# Màn hình chọn người: bố cục và chữ sau Prompt 18

31/12/2026 · P18-D2b · tiếp [đề xuất Prompt 17](prompt17-person-screens.md) · **Chờ Owner duyệt** (PENDING OWNER REVIEW). Từ cuối ngày 31/12 các màn hình này đã chạy trong app, sau cờ tắt sẵn ([ảnh thật trên Android](#ảnh-chạy-thật-trên-android)); mười tám ảnh ở hai mục dưới là bản xem thử dùng hình vẽ.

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

## Màn kết quả bản thử (P18-D3a)

Trạng thái: **CHỜ OWNER DUYỆT**. Đã nối vào app sau cờ tắt sẵn. Chữ mới chưa vào file dịch của app cho tới khi Owner duyệt.

Một thẻ cho mỗi video, điện thoại cầm dọc xếp trên dưới, trang rộng xếp cạnh nhau. Không so hai video, không màu tốt xấu, không điểm, không lời khuyên. Số thiếu được nói bằng chữ kèm lý do, không hiện 0. Phiên bản mô hình, bộ máy và cách đo nằm trong "Chi tiết", mặc định đóng. Góc nào không qua cổng độ tin cậy thử nghiệm (`arty.reliability` v0, ADR-030) thì hiện lý do thay cho số.

| Chỗ | Tiếng Việt | English |
|---|---|---|
| Tiêu đề, nhãn | Kết quả đo · Bản thử nghiệm | What was measured · Trial result |
| Câu về độ chính xác | Góc gối và góc hông chưa đủ chính xác để đánh giá động tác. Mọi góc đều đọc trên ảnh, nên chỉ khi quay từ bên cạnh mới gần với góc của khớp. | The knee and hip angles are not accurate enough yet to judge a movement by. All angles are read from the picture, so only a view from the side reads like the angle of the joint. |
| Đo một phần, chưa đo | Chỉ đo được một phần video. · Video này chưa được đo. | Only part of the video was measured. · This video was not measured. |
| Độ phủ | Thấy người trong 95% số khung hình (228/240) | Person seen in 95% of frames (228 of 240) |
| Mốc | Lúc chạm bóng đã đánh dấu: 3,23 giây · Chưa đánh dấu lúc chạm bóng. | Ball contact marked at 3.23 s · Ball contact was not marked. |
| Chân đá | Chân đá: phải / trái / chưa xác định · Chân kia chuyển động nhanh hơn chân này. | Kicking leg: right / left / not known · The other leg moved faster than this one. |
| Góc | Góc lúc chạm bóng · Gối chân đá · Hông chân đá · Độ nghiêng thân · Nghiêng 11° sang trái ảnh | Angles at ball contact · Knee of the kicking leg · Hip of the kicking leg · Trunk lean · 11° to the left in the picture |
| Thiếu số | Không đo được. (lý do) · Không tìm được. (lý do) | Not measured. (reason) · Not found. (reason) |
| Giai đoạn | Các giai đoạn của cú đá: Chạy đà · Chuẩn bị · Vung chân · Kết thúc | Phases of the kick: Run-up · Preparation · Swing · Follow-through |
| Gợi ý về mốc | Không thấy cú đá nào ở đây. Lúc đánh dấu có thể chưa đúng. | No kick could be seen here. The marked moment may be wrong. |
| Nút | Chọn lại · Chi tiết · Xong | Choose again · Details · Done |

Ảnh (dữ liệu bịa, bản xem thử thật, Playwright Chromium trên laptop): `15` cả hai video, sáng; `16` một video đo một phần, tối, đã cuộn tới thẻ đó; `17` thiếu nhiều số, sáng; `18` tablet 1024×768. Trang dài hơn màn hình điện thoại nên ảnh chỉ thấy một phần; duyệt bằng cách cuộn trong bản xem thử, bốn mục "Kết quả · …" (`/#/__preview/person/resultBoth`, `resultPartial`, `resultOneMissing`, `resultManyMissing`).

Test bố cục chạy bốn trạng thái này ở bảy cỡ, chữ 100 % và 200 %, hai ngôn ngữ, sáng và tối. Riêng thứ tự đọc của trình đọc màn hình chạy chúng ở trang cao 390×3000 để mọi nút đều có trên trang. Chưa thử trên điện thoại thật, chưa nghe bằng trình đọc màn hình.

## Ảnh chạy thật trên Android

Trạng thái: **CHỜ OWNER DUYỆT**. 11 ảnh trong [prompt-18-android/](prompt-18-android/), chụp từ app thật trên emulator Android 37 (1080×2400, thu còn một nửa), mô hình pose thật, nền sáng và tối. Người chạy trong hình là **nhân vật dựng bằng máy** từ Synthlete ([Zenodo 25752537](https://zenodo.org/records/25752537), CC BY 4.0, đã cắt và nén lại); không có người thật. Nút tròn góc trên phải chỉ có trong bản debug.

| Ảnh | Cho thấy |
|---|---|
| `01` | Nút vào bản thử và câu nói rõ app làm gì, ở bước Xác nhận |
| `02`, `03` | Người duy nhất được chọn sẵn, cả đầu nằm trong khung; chọn lúc chạm bóng |
| `04` | Đang đo hai video |
| `05`, `06` | Kết quả nền sáng, và nền tối đã mở "Chi tiết" với phần giấy phép |
| `07`, `08` | Dừng vì rời app; video không đọc được |
| `09` | Người ở xa |
| `10`, `11` | Danh sách ứng dụng gần đây: bật bản thử thì để trống, tắt thì như thường |

**Chữ sửa sau khi Security soát:**

| Chỗ | Tiếng Việt | English |
|---|---|---|
| Dưới nút vào | Đây là bản thử. ARTY tìm các điểm trên cơ thể trong cả hai video ngay trên điện thoại này. Không có gì được gửi đi. ARTY quên các điểm này khi bạn rời phần video. | This is a trial. ARTY finds the points of the body in both videos on this phone. Nothing is sent. ARTY forgets them when you leave the videos. |
| Thẻ sẵn sàng | Cả hai clip đã được kiểm tra và chuẩn bị trên điện thoại này. Không có gì được tải lên. | Both clips are checked and prepared on this phone. Nothing was uploaded. |

**Một điều cần biết khi duyệt:** thay một video thì sự đồng ý cho cả cặp hết hiệu lực (quy tắc của SPEC-002). Video còn lại vẫn ở đó, nhưng phải đồng ý và chọn người lại cho cả hai.

**Thấy ở phần đã duyệt, không sửa:** bước Xác nhận của SPEC-002 ghi `8.0 giây`; tiếng Việt viết `8,0 giây`.
