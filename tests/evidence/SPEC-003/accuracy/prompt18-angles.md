# Prompt 18: góc gối và góc hông lệch bao nhiêu, sửa được không

Ngày 31/12/2026. Trạng thái: đã chọn cách sửa trên phần dữ liệu để chỉnh; **chưa chấm trên phần để dành**.

**Kết luận:** cách sửa tốt nhất giảm số góc sai nhiều từ 22 % xuống 8 %, nhưng chưa góc gối hay góc hông nào đạt mức đã đặt ra. Góc nghiêng thân đạt sẵn, không cần sửa. Chưa đổi gì trong ứng dụng.

## Đo thế nào

- Dữ liệu là vận động viên **dựng bằng máy tính** (chạy và squat), nên biết chính xác vị trí khớp. Phần để chỉnh có 26 người, 54 video, 12.898 hình. Phần để dành có 26 người khác, 46 video.
- Sai số là góc của ARTY trừ góc của khớp thật **trong cùng hình**, tính bằng độ. Đây là góc nhìn thấy trên hình, không phải góc trong không gian.
- Mức cần đạt, đặt ra trước khi đo: sai trung bình không quá 5°, 95 % số góc sai không quá 10°, không quá 2 % số góc sai hơn 10°, giữ lại ít nhất nửa số góc.
- Số của mỗi người được tính bằng cách sửa học từ **những người khác**.

## Vì sao lệch

- Điểm gối của ARTY nằm quá cao trên đùi, nên gối trông thẳng hơn thật. Khi chạy với bản Lite, độ lệch tăng từ 0,6 % chiều cao người lúc chân gần thẳng tới 4,7 % lúc gập sâu; góc gối lệch theo từ 2,6° tới 14,6°. Bản Full lệch đều hơn: 4,9° tới 8,8°.
- Điểm hông nằm lệch về phía trước, nặng nhất ở chân xa máy quay khi squat (khoảng 2 % chiều cao).
- Không phải do hình bị trễ.

## Cách sửa đã chọn

Dời điểm hông, gối và vai một đoạn cố định so với chiều dài chân (5 con số cho mỗi bản), rồi bỏ các hình kém tin cậy. Ứng dụng tự làm được, không cần biết góc đặt máy. Hai cách đơn giản hơn cho kết quả kém hơn.

Tỉ lệ góc sai hơn 10° (mức cần đạt: 2 %):

| Bản | Góc | Hiện nay | Sửa | Sửa và lọc | Còn giữ |
|---|---|---|---|---|---|
| Lite | Gối, chạy | 38,0 % | 19,8 % | 11,6 % | 51 % |
| Lite | Hông, chạy | 11,5 % | 10,3 % | 8,9 % | 83 % |
| Lite | Gối, squat | 26,7 % | 17,2 % | 7,1 % | 53 % |
| Lite | Hông, squat | 25,1 % | 17,0 % | 12,4 % | 58 % |
| Full | Gối, chạy | 28,6 % | 10,2 % | 5,7 % | 58 % |
| Full | Hông, chạy | 7,2 % | 4,9 % | 4,6 % | 72 % |
| Full | Gối, squat | 21,0 % | 7,2 % | 6,1 % | 66 % |
| Full | Hông, squat | 18,1 % | 12,4 % | 7,2 % | 54 % |

Sau khi sửa và lọc, sai trung bình của Full là 3,9° tới 4,3°; của Lite là 4,3° tới 6,1°.

**Có làm hỏng chỗ đang tốt không?** Không quá giới hạn đã đặt (tăng 1°). Chỗ xấu đi nhiều nhất là gối gần thẳng khi chạy với Lite: sai trung bình từ 4,9° lên 5,4°, và gối bắt đầu trông cong hơn thật khoảng 3°. Nhìn từ trước hoặc sau gần như không đổi. Góc thân giữ nguyên.

## Ứng dụng có thể hứa gì

| Giá trị | Kết quả trên phần để chỉnh |
|---|---|
| Nghiêng thân | Đạt, cả hai bản |
| Hông của chân gần, squat, máy hơi chếch | Đạt với Full đã sửa; Lite sát mức |
| Gối và hông khi chạy, số giữa của mỗi đoạn 1,5 giây | Full đã sửa: sát mức, chưa chắc |
| Mọi góc gối và hông khác | Chưa đạt, hoặc quá ít người để kết luận |

"Sát mức" nghĩa là con số đạt, nhưng khoảng dao động giữa các người vẫn vượt mức.

**Gối gập thêm bao nhiêu trong một clip** (từ thẳng nhất tới cong nhất): cách sửa giúp ít. Khi chạy, không tính góc nhìn trước và sau, sai trung bình là 5,5° xuống 4,8° với Full và 15,0° xuống 12,1° với Lite. Nhìn từ trước hoặc sau, con số này có thể sai trên 100° và không nên hiện ra. Phần tách riêng góc nhìn trước và sau được thêm sau khi đã thấy kết quả.

## Chấm trên phần để dành

> **CHỜ SỐ:** chấm một lần, cả hai bản, với cách sửa đã ghi. Kết quả thế nào cũng ghi vào đây.

## Điều chưa biết

- **Có đúng với người thật không.** Cách sửa học từ cơ thể dựng bằng máy; khớp của người thật có thể nằm chỗ khác so với điểm của ARTY. Riêng kết quả này chưa đủ để đổi ứng dụng.
- Không có cú đá nào trong dữ liệu.
- Nhìn từ trước hoặc sau chỉ có 1 người cho mỗi môn trong bảng theo góc nhìn.

Số đầy đủ: [prompt18-angles.json](prompt18-angles.json). Mức, cách chọn và các con số của cách sửa: [prompt18-angles-criteria.json](prompt18-angles-criteria.json), mục `P18-B2`.
