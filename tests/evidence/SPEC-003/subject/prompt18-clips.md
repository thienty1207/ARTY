# Theo đúng người trên clip ghép: Baseline, P16C, P17, P18

**Kết luận.** Theo người bằng cách chọn trước không nhận nhầm ai ở mọi nhóm clip. **Phiên bản 7 không cải thiện gì trên hình thật**, nên bản thử trong app giữ **phiên bản 3**. P17-24 vẫn mở.

> **Đính chính 01/01/2027 (W39).** Cột "Có chọn lại khi mất" ở trang này được đo bằng **phiên bản 7**, không phải phiên bản 3 mà app dùng. Chạy lại với đúng phiên bản 3 cho cùng số clip được nhận (367/426) và cùng tỉ lệ khung hình. Dòng "Mất dấu quá 500 ms" không lặp lại được chính xác và không nên dùng nữa. Xem [prompt19-w39.md](prompt19-w39.md).

Tiêu chí viết trước khi chạy: [prompt18-criteria.json](prompt18-criteria.json) (W3) và [prompt17-criteria.json](prompt17-criteria.json) (S1–S8). Số đầy đủ: [prompt18-clips.json](prompt18-clips.json). Chạy ngày 31/12/2026, mô hình Lite, 450 lượt clip đã đăng ký giấy phép, máy tính (không phải điện thoại).

**Đây là clip ghép từ cảnh có giấy phép,** không phải trận đấu thật. Các tỉ lệ dưới đây so sánh các phiên bản với nhau, không phải tỉ lệ đúng ngoài đời.

## Phiên bản 7 so với phiên bản 3

| | Phiên bản 3 | Phiên bản 7 |
| --- | --- | --- |
| Clip nhận nhầm người | 0 | 0 |
| Vết từng khung hình giống nhau | | 450 trên 450 lượt |
| Clip chỉ có một người mà vẫn dừng vì "gặp người giống" | 10 | 10 |
| Thời gian mỗi khung (trung vị, một người) | 39,3 ms | 44,0 ms |

Phiên bản 7 được làm để bớt bắt người dùng chọn lại khi không có ai khác. Trên cảnh vẽ, số lần chọn lại giảm còn 59 %. Trên 10 clip một người còn dừng, nó không cứu được ca nào. Theo luật đã khóa thì nó "được phép đề xuất" vì không làm gì sai. Orchestrator không đề xuất, vì nó chậm hơn mà không có lợi ích đo được.

## Bảng so sánh

Phần trăm khung hình thấy được người cần theo. **Đúng / nhầm người.**

| Nhóm clip | Baseline: cả hình | P16C (bản 2) | P17 và P18 (bản 3) | Có chọn lại khi mất |
| --- | --- | --- | --- | --- |
| Một người (60) | 85,1 / 0 | 91,1 / 0 | 89,1 / 0 | 96,4 / 0 |
| Hai người (64) | 34,5 / 31,5 | 85,2 / 0 | 84,6 / 0 | 90,3 / 0 |
| Người khác trong cảnh (152) | 5,4 / 19,4 | 82,4 / 0 | 82,1 / 0 | 93,1 / 0 |
| Người ở xa, nhỏ (46) | 35,3 / 0 | 86,4 / 0 | 80,9 / 0 | 94,1 / 0 |
| Cùng áo (48) | 34,9 / 16,4 | chưa có nhóm này | 71,2 / 0 | 86,1 / 0 |
| Áo trơn (40) | 91,1 / 0 | chưa có nhóm này | 92,3 / 0 | 97,5 / 0 |
| Chỉ khác ở thân (16) | 12,5 / 38,1 | chưa có nhóm này | 48,1 / 0 | 78,2 / 0 |

- Bản 3 thấp hơn bản 2 vài điểm vì bản 2 theo nhầm trong các cảnh cùng áo của Prompt 17; đó là lý do có bản 3.
- Ba nhóm cuối vẽ lại nên lệch với Prompt 17 (74,3 → 71,2 %, 93,4 → 92,3 %, 55,2 → 48,1 %). Thứ tự và kết luận không đổi.

| Trên cả clip | Baseline | Bản 3 | Có chọn lại khi mất |
| --- | --- | --- | --- |
| Clip được nhận, đúng người | 96 / 426 | 322 / 426 | 367 / 426 |
| Clip được nhận, **nhầm người** | 92 | **0** | **0** |
| Đúng người nhưng bị từ chối | 56 | 84 | 46 |
| Số lần nhảy sang người khác | 85 | 0 | 0 |
| Mất dấu quá 500 ms khi người vẫn thấy được | 106 | 92 | 36 |
| Tự bắt lại đúng / nhầm sau đó | 10 / 0 | 0 / 0 | 19 / 0 |
| Người dùng phải chọn lại, trung bình mỗi clip | | | 0,32 |
| Lệch góc gối so với clip gốc, trung vị | 3,0–3,8° | 2,8–3,1° | 2,9–3,2° |

- Bản 3 **không bao giờ tự bắt lại** sau khi mất quá 500 ms. Đây là chủ ý: thà hỏi người dùng còn hơn theo nhầm. "Có chọn lại" mô phỏng một người dùng chọn đúng từ lúc bị mất, tối đa ba lần.
- "Chọn nhầm từ đầu" (8 clip): engine theo người được chọn cả 8 lần. Nó không biết người dùng đã chọn nhầm.
- "Có chọn lại" được chạy với phiên bản 7. Lượt chọn đầu cho vết giống phiên bản 3 ở mọi clip; các lượt sau chưa được so riêng.
- Bộ nhớ cao nhất không đo lại ở lượt này; số của Prompt 16C ở [prompt16c-performance.json](prompt16c-performance.json).

## Còn mở

- **P17-24:** dừng không cần thiết khi chỉ có một người: 10 trên 146 clip một người. **Nguyên nhân (31/12, chạy lại từng clip và ghi điều kiện từ chối):** ở 9 trên 10 clip, mô hình pose báo thêm một thân người ở gần người được chọn. Engine không phân biệt được thân thừa đó với người thật khác, nên không dám nói "không có ai khác". Ở clip còn lại, phiên bản 7 có nhận là nghi vấn nhưng cuối cùng cũng không trả lại tư thế nào. Sau đó, ở lúc người dùng chọn, app hỏi lại bằng khung người đã hiện và gỡ được phần lớn lần dừng oan ([số đo](prompt18-box.md)). Khi đang theo mà gặp thân thừa thì vẫn dừng; chưa có cách đã kiểm chứng.
- **P14-22:** trên máy tính, phép theo người chặn mọi ca nhận nhầm trong bộ này. Trên điện thoại chưa chạy.
- Video thật nhiều người, đồng phục đội bóng thật: **NOT EVALUATED**.
