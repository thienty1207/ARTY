# Prompt 19: cú sút hay động tác khác?

Câu hỏi: khi người dùng đánh dấu một khoảnh khắc, ARTY có nhầm chạy, quay người, đổi hướng hay nhảy thành cú sút không?

**Kết luận ngắn.** Quy tắc mới (gọi là K3) nhầm ít hơn nhiều: trường hợp xấu nhất giảm từ 88 % xuống còn 8–10 %. Nhưng nó **chưa đạt mọi mức**: khi thử lại trên 6 người để riêng, 4 mức **FAIL**. Theo đúng quy định, chúng tôi dừng ở đây, không chỉnh thêm cho vừa số.

## Đã thử thế nào

- Dữ liệu công khai của 11 người lớn, đo bằng điểm gắn trên người rồi dựng thành hình xương, nhìn từ bên cạnh, chéo và phía trước, 30 và 60 hình/giây. Không phải video thật.
- 5 người để xây dựng quy tắc (15 cú sút, 75 động tác khác). 6 người để riêng (18 cú sút, 90 động tác khác), chỉ chạy sau khi đã chọn xong quy tắc.
- 6 người này đã được xem ở Prompt 18. Đây là **lần kiểm tra lại trên người đã gặp**, không phải phép thử độc lập.
- **Đã chạy lại cả hai nhóm** sau khi sửa một lỗi do QA tìm ra (W40, W41): khi mắt cá của chân sút bị mất dấu đúng lúc sút, máy có thể gọi nhầm chân kia. Không mức nào và không ngưỡng nào đổi. Mọi con số trên trang này giống hệt lần đầu. Vì vậy lần chạy lại chỉ cho thấy phần sửa không làm hỏng gì ở đây; lỗi đã hết hay chưa được thử riêng ở mục "Khi mắt cá bị mất dấu".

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

**Vì sao FAIL.** Hai mức FP-REG chỉ trượt khi khai khác chân, gần như đều ở động tác nhảy: bản 1 được 0 % vì nó từ chối tất cả, kể cả cú sút thật. Với SIDE-RIGHT và L2, tệp số liệu cho biết lý do máy từ chối nêu tên chân (% cú sút của 6 người):

| Góc nhìn, hình/giây | Không nêu chân | Lý do máy ghi |
|---|---|---|
| Bên cạnh, 60 | 5,6 | không thấy đủ chân quanh cú sút: 5,6 |
| Chéo, 60 (L2) | 2,8 | như trên: 2,8, đúng bằng phần kém bản 1 |
| Phía trước, 30 | 11,1 | không mắt cá nào đủ nhanh: 8,3; hai chân nhanh gần bằng nhau: 2,8 |
| Phía trước, 60 | 5,6 | không mắt cá nào đủ nhanh: 2,8; hai chân nhanh gần bằng nhau: 2,8 |

"Không thấy đủ chân" gộp hai trường hợp: đoạn phim bắt đầu dưới 0,2 giây trước cú sút, hoặc chân kia bị mất dấu. Chúng tôi **đoán** là trường hợp đầu; tệp số liệu không tách hai trường hợp nên chưa chứng minh được. Từ phía trước, bản 1 và 2 cũng chỉ đạt 88,9 % (30 hình/giây) và 94,4 % (60 hình/giây) khi không khai chân.

## Ba quy tắc đã thử (trên 5 người)

- **K1**, chân sút lấy từ chuyển động: nhầm tới 35 %. **K2**, thêm "ngay trước đó chân kia không được nhanh gần bằng": tới 15 %. **K3**, thêm "gần mép đoạn phim phải nhanh gấp đôi": tới 8,3 %.
- Bốn con số mới của K2 và K3 được đặt trên 5 người, nên kết quả của 5 người lạc quan hơn thực tế.

## Khi mắt cá bị mất dấu (sau khi sửa W40)

Thử trên 15 cú sút của 5 người, xóa mắt cá của chân trụ ở từng chỗ trong 0,5 giây quanh cú sút. Cú sút thật bị từ chối (trung bình của 5 người, trước / sau khi sửa):

| Số hình mất liền nhau | 30 hình/giây | 60 hình/giây |
|---|---|---|
| 1 | 0,07 % / 0,10 % | 0 % / 0 % |
| 3 | 0,03 % / 1,07 % | 0 % / 0 % |

Xóa mắt cá của **chân sút** rồi cắt phim ngay sau đó: gọi nhầm chân 29 lần trong 31.896 lần thử trước khi sửa, 0 lần sau khi sửa. Trên hình dựng, 140 lần trước và 0 lần sau. Các số ở mục này do một chương trình thử riêng tính, không nằm trong hai tệp số liệu.

Còn lại: nếu mắt cá mất dấu dưới 0,2 giây rồi hiện lại, máy chỉ biết tốc độ **trung bình** lúc mất dấu. Một bước chạy của chân kia nhanh hơn 1,5 lần tốc độ đó vẫn có thể bị gọi nhầm; chưa gặp lần nào khi thử.

## Hai giới hạn còn lại (QA tìm, trên hình dựng)

- **W45, hiếm.** Chân kia bước nhanh gần bằng cú đá (vung khoảng 90° trong 0,1 giây) và mắt cá chân sút mất dấu dưới 0,1 giây ở sát cuối: ARTY có thể gọi tên chân bước. Với bước vung từ 70° trở xuống, QA không gặp lần nào trong khoảng 18.900 lượt thử. Đã thử hai cách sửa trong ngày 01/01/2027:
  - đòi chân sút nhanh gấp đôi khi chân kia có hình mất dấu: vẫn gọi nhầm ở ca này;
  - từ chối khi chân kia mất dấu lúc đang nhanh hơn đi bộ: vẫn gọi nhầm, mà còn từ chối khoảng 22 % cú đá có bước đà.

  Từ chối mọi clip có mắt cá mất dấu một, hai hình thì hết lỗi, nhưng cú đá bình thường cũng bị từ chối. Nên giữ quy tắc cũ. Ca này nằm trong `test_motion_hidden_ankle_sweep` như một lỗi đã biết (`xfail` chặt: nếu có ngày tự hết, phép thử sẽ báo).
- **W47.** Dấu đặt nhầm vào bước chạy đà, chân duỗi thẳng và vung 45°: bước đó vẫn được coi là cú đá. Đây là một phần của tỷ lệ nhầm 8,3 % và 9,7 % ở trên. Ba quy tắc được phép thử đã dùng hết, nên không chỉnh thêm.

## Hai chuyện khác nhau (W38)

1. **Lỗi của phép đo.** Ở Prompt 18, hai mức so với bản 1 bị bỏ ra giữa chừng, nên báo cáo không cho thấy chúng. Đã sửa: mọi mức nằm trong một danh sách cố định, và chương trình chấm không cho kết quả đạt nếu thiếu mức nào.
2. **Chất lượng của thuật toán.** Là các con số trên trang này: tốt hơn rõ, nhưng chưa đạt hết.

## Ma trận phase 19B

"Người đo marker" là 11 người ở trên. "Hình dựng" là tư thế tính bằng công thức, chạy tự động ở mỗi lần CI. Một ô PASS ở hình dựng chỉ nói phép tính đúng, không nói về video thật.

| Điều kiện | Người đo marker | Hình dựng (tệp kiểm thử) |
|---|---|---|
| 30 và 60 hình/giây | có, số ở trên | PASS |
| 24, 25, 50 hình/giây | NOT RUN | PASS (`test_motion_kick_evidence`, `test_motion_kicking_leg`) |
| Nhịp hình không đều | NOT RUN | PASS (như trên, bốn dãy thời gian) |
| Khung ngang, dọc, vuông, nhỏ | một khung 16:9 | PASS, cùng câu trả lời (`test_the_shape_of_the_picture_changes_nothing`, thêm trong đợt này) |
| Video xoay 90/180/270° | không có video | PASS ở bước đọc video (`test_pyav_source`, `PoseSessionTest`): khung hình được dựng đứng trước khi đo |
| Quay ngang, chếch, từ trước | có, số ở trên | PASS (`test_motion_kick_views`, 0 tới 90°) |
| Chân trái, chân phải | theo người | PASS: clip lật gương cho chân lật gương, góc gối y hệt |
| Khai sai chân thuận | có: kết quả không đổi | PASS |
| Dấu lệch khỏi cú đá | nhóm 6 người: 0 % thành cú đá | PASS: không tên chân, không góc tại dấu |
| Mất mắt cá gần lúc chạm bóng | có: 0 lần gọi nhầm trong 31.896 | PASS (`test_motion_lost_ankle`) |
| Nhiều lần nhanh trong một clip | bước chạy ngay trước cú đá, có ở mọi người | PASS (`two_kicks`, `quick_step_then_kick`): dấu chọn cú đá |
| Clip rất ngắn, bắt đầu hoặc kết thúc sát cú đá | một phần, xem SIDE-RIGHT | PASS: không đủ hình thì trả "chưa rõ" |
| Chỉ thấy một phần cơ thể | NOT RUN | PASS (`test_hidden_legs_give_no_phases`): "chưa rõ" |
| Video thật có bóng | **NOT RUN**: không có dữ liệu đủ điều kiện | |

Dấu lệch một khung hình làm góc gối đổi bao nhiêu: [prompt19-accuracy](../accuracy/prompt19-accuracy.md).

## Chưa đánh giá

Video thật và mô hình nhận dáng người thật; thời điểm chạm bóng đo được; trẻ em, phụ nữ, cầu thủ chuyên nghiệp; đi bộ và đứng yên (chỉ thử bằng hình dựng).

Số liệu đầy đủ: `prompt19-kicks-develop.json`, `prompt19-kicks-kept-back.json`. Tiêu chí: `prompt19-criteria.json`.
