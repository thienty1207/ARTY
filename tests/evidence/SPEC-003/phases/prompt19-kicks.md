# Prompt 19: cú sút hay động tác khác?

Câu hỏi: khi người dùng đánh dấu một khoảnh khắc, ARTY có nhầm chạy, quay người, đổi hướng hay nhảy thành cú sút không?

**Kết luận ngắn.** Quy tắc mới (gọi là K3) nhầm ít hơn nhiều: trường hợp xấu nhất giảm từ 88 % xuống còn 8–10 %. Nhưng nó **chưa đạt mọi mức**: khi thử lại trên 6 người để riêng, 4 mức **FAIL**. Theo đúng quy định, chúng tôi dừng ở đây, không chỉnh thêm cho vừa số.

## Đã thử thế nào

- Dữ liệu công khai của 11 người lớn, đo bằng điểm gắn trên người rồi dựng thành hình xương, nhìn từ bên cạnh, chéo và phía trước, 30 và 60 hình/giây. Không phải video thật.
- 5 người để xây dựng quy tắc (15 cú sút, 75 động tác khác). 6 người để riêng (18 cú sút, 90 động tác khác), chạy đúng một lần.
- 6 người này đã được xem ở Prompt 18. Đây là **lần kiểm tra lại trên người đã gặp**, không phải phép thử độc lập.

## Nhầm động tác khác thành cú sút (%, trường hợp xấu nhất)

Mỗi ô: bản 1 / bản 2 (đang có trong app) / **K3**. Mức cho phép: 10 %.
"Cùng chân" và "khác chân" so chân thuận người dùng khai với chân đang chạy nhanh hơn.

| Động tác | Nhóm | Không khai chân | Cùng chân | Khác chân |
|---|---|---|---|---|
| Chạy nhanh dần | 5 người | 15 / 15 / **3** | 70 / 75 / **3** | 57 / 57 / **3** |
| | 6 người | 21 / 21 / **7** | 89 / 88 / **7** | 67 / 67 / **7** |
| Chạy chậm dần | 5 người | 18 / 18 / **2** | 85 / 88 / **2** | 13 / 18 / **2** |
| | 6 người | 11 / 11 / **0** | 72 / 72 / **0** | 18 / 18 / **0** |
| Quay 180° | 5 người | 20 / 20 / **8** | 43 / 43 / **8** | 12 / 12 / **8** |
| | 6 người | 10 / 10 / **6** | 49 / 46 / **6** | 10 / 10 / **6** |
| Đổi hướng 90° | 5 người | 7 / 7 / **3** | 72 / 72 / **3** | 20 / 20 / **3** |
| | 6 người | 8 / 8 / **8** | 86 / 82 / **8** | 38 / 38 / **8** |
| Nhảy | 5 người | 5 / 5 / **2** | 15 / 17 / **2** | 2 / 2 / **2** |
| | 6 người | 11 / 11 / **10** | 24 / 25 / **10** | 0 / 0 / **10** |

## Cú sút thật bị từ chối (%, khai đúng chân)

| Góc nhìn | 5 người: bản 1 / bản 2 / K3 | 6 người: bản 1 / bản 2 / K3 |
|---|---|---|
| Bên cạnh | 0 / 3 / **3** | 0 / 6 / **6** |
| Chéo | 0 / 0 / **0** | 0 / 0 / **3** |
| Phía trước | 2 / 2 / **2** | 17 / 17 / **17** |

Nếu khai khác chân sút, bản 1 và 2 từ chối **mọi** cú sút; K3 cho kết quả như khi khai đúng. K3 không lần nào gọi nhầm chân.

## Từng mức

| Mức | Nội dung | 5 người | 6 người |
|---|---|---|---|
| FP-ABS | nhầm thành cú sút tối đa 10 % | PASS (cao nhất 8,3) | PASS (cao nhất 9,7) |
| FP-REG-KICK | không nhầm hơn bản 1 quá 5 điểm | PASS | **FAIL** 6/90 |
| FP-REG-SWING | như trên, riêng pha vung chân | PASS | **FAIL** 6/90 |
| SIDE-RIGHT | đúng chân ít nhất 95 % | PASS (100) | **FAIL** 9/18 (thấp nhất 88,9) |
| SIDE-WRONG, FOOT-MISMATCH | không gọi nhầm chân; khai khác chân không đổi kết quả | PASS | PASS |
| L1, L3, L4, L5, L6, FN | các mức cũ và mức từ chối cú sút | PASS | PASS |
| L2 | chéo/trước: thấy vung chân không kém bản 1 | PASS | **FAIL** 1/4 (90,3 so với 93,1) |
| MARK-ELSEWHERE | đánh dấu sai chỗ thì không có cú sút | không đủ người (4, cần 5) | PASS (0 %) |

**Vì sao FAIL.** Hai mức FP-REG chỉ trượt khi khai khác chân, gần như đều ở động tác nhảy: bản 1 được 0 % vì nó từ chối tất cả, kể cả cú sút thật. SIDE-RIGHT và L2: K3 từ chối cú sút khi đoạn phim bắt đầu dưới 0,2 giây trước cú sút; từ phía trước, bản 1 và 2 cũng chỉ đạt 88,9 % khi không khai chân.

## Ba quy tắc đã thử (trên 5 người)

- **K1**, chân sút lấy từ chuyển động: nhầm tới 35 %. **K2**, thêm "ngay trước đó chân kia không được nhanh gần bằng": tới 15 %. **K3**, thêm "gần mép đoạn phim phải nhanh gấp đôi": tới 8,3 %.
- Bốn con số mới của K2 và K3 được đặt trên 5 người, nên kết quả của 5 người lạc quan hơn thực tế.

## Hai chuyện khác nhau (W38)

1. **Lỗi của phép đo.** Ở Prompt 18, hai mức so với bản 1 bị bỏ ra giữa chừng, nên báo cáo không cho thấy chúng. Đã sửa: mọi mức nằm trong một danh sách cố định, và chương trình chấm không cho kết quả đạt nếu thiếu mức nào.
2. **Chất lượng của thuật toán.** Là các con số trên trang này: tốt hơn rõ, nhưng chưa đạt hết.

## Chưa đánh giá

Video thật và mô hình nhận dáng người thật; thời điểm chạm bóng đo được; trẻ em, phụ nữ, cầu thủ chuyên nghiệp; đi bộ và đứng yên (chỉ thử bằng hình dựng).

Số liệu đầy đủ: `prompt19-kicks-develop.json`, `prompt19-kicks-kept-back.json`. Tiêu chí: `prompt19-criteria.json`.
