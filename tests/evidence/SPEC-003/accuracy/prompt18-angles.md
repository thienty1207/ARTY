# Prompt 18: góc gối và góc hông lệch bao nhiêu, sửa được không

Ngày 31/12/2026. Trạng thái: cách sửa được chọn trên phần để chỉnh, ghi vào Git (`51d38fd`), rồi chấm **một lần** trên phần để dành.

**Kết luận: chưa đạt mục tiêu.** Trên người chưa từng dùng để chỉnh, cách sửa kèm lọc đưa góc gối của bản Full về sai trung bình 3,7–3,8° và P95 9,3–9,4°, tức đạt hai trong ba mức. Còn 4 % số góc sai hơn 10°, trong khi mức là 2 %. Góc hông và bản Lite còn xa hơn. Nghiêng thân đạt khi chạy, không đạt khi squat. **Chưa đổi gì trong ứng dụng.**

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

Chấm một lần ngày 31/12/2026: 26 người khác, 46 video, 11.233 hình. Tỉ lệ góc sai hơn 10° (mức cần đạt: 2 %):

| Bản | Góc | Hiện nay | Sửa | Sửa và lọc | Còn giữ |
|---|---|---|---|---|---|
| Lite | Gối, chạy | 41,5 % | 22,9 % | 12,0 % | 39 % |
| Lite | Hông, chạy | 15,4 % | 12,4 % | 10,5 % | 70 % |
| Lite | Gối, squat | 24,0 % | 13,2 % | 4,5 % | 50 % |
| Lite | Hông, squat | 25,8 % | 21,9 % | 14,5 % | 59 % |
| Full | Gối, chạy | 35,4 % | 13,3 % | 4,2 % | 54 % |
| Full | Hông, chạy | 13,3 % | 9,0 % | 7,1 % | 57 % |
| Full | Gối, squat | 19,1 % | 7,9 % | 3,8 % | 68 % |
| Full | Hông, squat | 22,5 % | 14,6 % | 9,6 % | 60 % |

| Bản Full, sửa và lọc | Sai trung bình (≤ 5°) | P95 (≤ 10°) | Sai hơn 10° (≤ 2 %) |
|---|---|---|---|
| Gối, chạy | 3,7° | 9,3° | 4,2 %, chưa đạt |
| Gối, squat | 3,8° | 9,4° | 3,8 %, chưa đạt |
| Hông, chạy | 4,4° | 12,2° | 7,1 %, chưa đạt |
| Hông, squat | 5,3° | 11,7° | 9,6 %, chưa đạt |
| Nghiêng thân, chạy (không sửa) | 1,8° | 4,0° | 0,8 %, đạt nhưng chưa chắc |
| Nghiêng thân, squat (không sửa) | 2,3° | 9,1° | 4,2 %, chưa đạt |

- Cách sửa có tác dụng như trên phần để chỉnh, nên không phải do khớp quá vào 26 người đầu.
- Lite giữ lại chỉ 39 % góc gối khi chạy, thấp hơn mức tối thiểu 50 %.
- Nghiêng thân khi squat không đạt ở đây dù đạt trên phần để chỉnh. Vì vậy bảng "có thể hứa" phía trên chỉ còn đúng cho **nghiêng thân khi chạy**.

## Điều chưa biết

- **Có đúng với người thật không.** Cách sửa học từ cơ thể dựng bằng máy; khớp của người thật có thể nằm chỗ khác so với điểm của ARTY. Riêng kết quả này chưa đủ để đổi ứng dụng.
- Không có cú đá nào trong dữ liệu.
- Nhìn từ trước hoặc sau chỉ có 1 người cho mỗi môn trong bảng theo góc nhìn.

Số đầy đủ: [prompt18-angles.json](prompt18-angles.json). Mức, cách chọn và các con số của cách sửa: [prompt18-angles-criteria.json](prompt18-angles-criteria.json), mục `P18-B2`.
