# Đề xuất màn hình: chọn người, mốc chạm bóng, mất dấu

30/12/2026 · Prompt 17 · điều kiện 5 của [danh sách đóng SPEC-003](../prompt17-report.md#điều-kiện-đóng-spec-003) · [ADR-031](../../../../docs/DECISIONS.md#adr-031) phần (c) **chưa duyệt**. Trang này là đề xuất. Bản xem thử chỉ có trong gallery của bản debug, dùng hình vẽ; app thật chưa đổi.

**Prompt 18:** bố cục, chữ mới và ảnh chụp mới ở [prompt18-person-screens.md](prompt18-person-screens.md); chỗ nào khác nhau thì theo trang đó.

## Vì sao cần

Khi trong hình có người khác, app hôm nay có thể đo nhầm người mà không biết. Cách sửa đã đo được là người dùng chỉ ra một người, rồi ARTY theo đúng người đó ([số liệu](../subject/prompt17-selection.md)). Ba điều phép đo dạy cho giao diện:

1. **Chọn nhầm ngay từ đầu thì ARTY không phát hiện được.** Màn hình phải cho thấy rõ đang chọn ai, và sửa phải dễ.
2. **Hỏi lại khi mất dấu có ích:** phần khung hình đúng người tăng lên 78–99 %, không thêm lần nhầm nào.
3. **Cú sút quay từ phía trước cần mốc chạm bóng**, vì từ góc đó chân nhìn chậm hơn thật.

## Luồng, cho từng video

| Bước | Người dùng thấy | Làm gì |
|---|---|---|
| 1. Chọn người | Một khung hình của video. ARTY khoanh những người nó thấy. Chỉ có một người thì người đó được khoanh sẵn. | Chạm vào người cần đo. Khung đổi thành nét đậm kèm nhãn "Bạn" hoặc "Thần tượng". Không ai rõ ở khung này thì kéo sang khung khác. |
| 2. Lúc chạm bóng | Cùng video, thanh kéo và hai nút lùi hoặc tiến một khung. | Dừng ở lúc bàn chân chạm bóng. "Không thấy rõ" là câu trả lời hợp lệ. |
| 3. Đang đo | Tiến độ của từng video. | Có thể hủy. Video không rời điện thoại. |
| 4. Mất dấu (chỉ khi xảy ra) | Khung hình tại lúc mất dấu và lý do bằng lời thường. | "Chọn lại" quay về bước 1 ở đúng thời điểm đó, hoặc "Chỉ dùng đoạn đã đo". |
| 5. Không đọc được | Video nào, vì sao, làm gì tiếp. | Thay video. |

**Khi người dùng trả lời "Không thấy rõ":** ARTY vẫn hiện góc theo thời gian nhưng không hiện số theo giai đoạn của cú đá. Lý do: không có mốc thì ARTY phải tự đoán bước nào là cú đá, và trên chuyển động giả khoảng 1 trong 7 lần đoán lấy nhầm một bước chạy đà (P17-20).

## Chữ trên màn hình

| Chỗ | Tiếng Việt | English |
|---|---|---|
| Bước 1, tiêu đề | Chạm vào bạn trong video | Tap yourself in the video |
| Bước 1, video tham chiếu | Chạm vào cầu thủ cần so sánh | Tap the player to compare with |
| Bước 1, đã chọn | ARTY sẽ theo người này. Không đúng? Chạm vào người khác. | ARTY will follow this person. Not right? Tap someone else. |
| Bước 1, chạm chỗ trống | Chưa thấy ai ở đây. Thử chạm vào thân người, hoặc kéo sang lúc nhìn rõ hơn. | No one found here. Tap the body, or move to a clearer moment. |
| Bước 1, nút | Theo người này | Follow this person |
| Bước 2, tiêu đề | Lúc chân chạm bóng | When the foot meets the ball |
| Bước 2, nút | Đúng lúc này · Không thấy rõ | This moment · I can't tell |
| Bước 2, sau "Không thấy rõ" | ARTY sẽ không chia cú đá thành từng giai đoạn cho video này. | ARTY won't split this kick into phases. |
| Bước 2, nút sau "Không thấy rõ" | Tiếp tục · Chọn lại lúc chạm bóng | Continue · Pick the moment again |
| Bước 3 | Đang đo chuyển động · Video ở lại trên điện thoại của bạn | Measuring the movement · Your video stays on this phone |
| Bước 4, tiêu đề | ARTY không chắc đâu là bạn từ giây {time} | ARTY lost track of you at {time} s |
| Bước 4, tiêu đề, video tham chiếu | ARTY không chắc đâu là cầu thủ cần so sánh từ giây {time} | ARTY lost track of the player at {time} s |
| Bước 4, hai người giống nhau | Có người mặc giống bạn đi ngang qua. | Someone dressed like you passed by. |
| Bước 4, giống nhau, video tham chiếu | Có người mặc giống cầu thủ này đi ngang qua. | Someone dressed like this player passed by. |
| Bước 4, bị che | Bạn bị che khuất hoặc ra khỏi hình. | You were hidden or out of the picture. |
| Bước 4, bị che, video tham chiếu | Cầu thủ này bị che khuất hoặc ra khỏi hình. | This player was hidden or out of the picture. |
| Bước 4, nút | Chọn lại · Chỉ dùng đoạn đã đo | Choose again · Use what was measured |
| Nút và nhãn nhỏ | Thời điểm trong video · Lùi một khung · Tiến một khung · Hủy · Thay video | Moment in the video · Back one frame · Forward one frame · Cancel · Replace video |
| Bước 5, 10-bit hoặc HDR | Video này quay ở chế độ HDR nên ARTY chưa đọc được. Hãy tắt HDR trong máy ảnh rồi quay lại, hoặc chọn video khác. | This video was recorded in HDR, which ARTY can't read yet. Turn HDR off in the camera and record again, or choose another video. |
| Bước 5, chung | ARTY không đọc được video này. Hãy chọn video khác. | ARTY can't read this video. Please choose another one. |

Không có phần trăm tin cậy và không nói "AI nhận ra bạn": ARTY không nhận dạng ai, chỉ theo người đã được chạm.

## Ràng buộc

- Mọi cỡ màn hình từ 320 dp tới tablet, dọc và ngang, sáng và tối, hai ngôn ngữ, chữ tới 200 %.
- Vùng chạm ít nhất 48 × 48 dp. Người nhỏ trong hình vẫn chọn được: chạm gần thân là đủ, và có danh sách "Người 1, Người 2…" cho trình đọc màn hình.
- Người được chọn khác người còn lại bằng nét, nhãn và độ tối của nền, không chỉ bằng màu.
- Hình trong bản xem thử là hình vẽ. Không có video hay ảnh người thật.
- Khi nối vào app, hướng dẫn quay cần thêm: "Đừng để người mặc giống bạn đứng sát. Dùng video gốc, chưa cắt ghép." Hai trường hợp đó phép theo người [vẫn có thể nhầm](../subject/prompt17-selection.md#6-bản-4-5-và-6-bớt-dừng-thì-lại-nhầm).

## Chờ Owner

1. Duyệt hay sửa năm màn hình này.
2. Nếu duyệt: ADR-031 phần (c) được làm tiếp, gồm phần đo chạy trên điện thoại, đặt sau một cờ tắt sẵn.
