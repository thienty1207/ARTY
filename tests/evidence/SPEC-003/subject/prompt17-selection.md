# Chọn người thực hiện: phiên bản 3

30–31/12/2026 · Prompt 17 · [ADR-031](../../../../docs/DECISIONS.md#adr-031) phương án 3 · **EXPERIMENTAL / NOT APPROVED FOR PRODUCTION.** Tiêu chí viết trước: [`prompt17-criteria.json`](prompt17-criteria.json). Chỗ đứng, đầu vào và các phương án A–D giữ như [thiết kế phiên bản 2](prompt16c-selection.md); trang này chỉ nói phần khác. Mã: `backend/app/tools/subject_select.py`.

"BL" là chiều dài thân người đo được trong hình (khoảng 1,75 m ngoài đời). Mọi vị trí là điểm giữa thân trên.

## 1. Phiên bản 2 sai ở đâu (22 clip phát triển, model Lite)

| Nhóm | Clip sai / đúng | Sai mà vẫn ra số đo | Nguyên nhân |
|---|---|---|---|
| Hai người mặc giống nhau | 6 / 6 trên 12 | 6 | Khi người kia đi ngang và che người được chọn, model chỉ báo một tư thế, của người phía trước. Vị trí và áo đều khớp nên bản 2 theo người đó tới hết clip. |
| Chỉ thấy phần thân trên | 1 / 2 trên 4 | 1 | Dưới hai bộ phận chung thì không còn giới hạn kích thước (P16-24). |
| Áo trơn | 0 / 6 trên 6 | 0 | Mất người ở áo trắng và xám: mảnh áo trừ đi trung bình chỉ còn nhiễu (P16-23). |

"Chỉ có đúng một người vừa khớp" vì vậy không phải là bằng chứng.

## 2. Quy tắc của phiên bản 3

1. **Khớp với chính người đó.** Một tư thế chỉ được nhận khi vị trí, kích thước, dáng và áo đều nối tiếp lần thấy trước. Tầm với tính từ tốc độ vừa đo và gia tốc của người, không phải một con số rộng cho mọi lúc. Dáng gồm hướng mặt và vị trí các khớp so với thân; lấy trung bình nên một chân đang đá không làm mất người. Kích thước so trên mọi bộ phận chung, chỉ một bộ phận cũng đủ.
2. **Nhớ mọi người khác** trong 500 ms: vị trí, kích thước, dáng, tốc độ, áo. Cứ 125 ms nhìn thêm một vùng rộng quanh người được chọn để thấy người khác trước khi họ tới gần.
3. **Nghi ngờ tính cho người kia.** Nếu một người mặc giống có thể đã tới chỗ đó, phải thấy người ấy đang ở chỗ khác trong cùng khung (kể cả nhìn riêng vào chỗ cũ của họ). Không thấy thì kết thúc với lý do `met_somebody_alike` và người dùng được hỏi lại. Người mặc khác nhưng vừa ở ngay chỗ đó thì chỉ là "chưa chắc".
4. **Hai người đứng cạnh nhau, cùng thấy rõ** thì vẫn theo tiếp. Model báo một người thì nhìn lại riêng chỗ của người được chọn.
5. **Áo trơn so bằng màu và độ sáng, áo có hoa văn so bằng hoa văn;** trơn và có hoa văn là khác nhau. So với bốn khung đã xác nhận gần nhất, nên ánh sáng đổi chậm không sao.
6. **Người khác chỉ bị coi là mặc áo khác** khi dưới 1/4 số lần thấy họ qua được phép so áo; một lần được cộng sẵn cho nghi ngờ.
7. **Chọn nhiều lần.** Mỗi lần chọn bắt đầu lại từ đầu tại khung của nó, không giữ áo hay người nào của lần trước. Các lần phải theo thứ tự thời gian. Biến thể C (`fixed`) chỉ nhận một lần chọn.

Không có model, trọng số hay thư viện mới, không nhận dạng danh tính, không giữ gì sau `close()`.

## 3. Các giới hạn

"PT" = chọn khi nhìn 22 clip phát triển. **Hẹp** = có giá trị đo trên các clip đó cách giới hạn dưới 10 %.

| Giới hạn | Giá trị | Từ đâu |
|---|---|---|
| Mất dấu, thời gian nhớ người khác | 500 ms | `subject_check` |
| Kích thước | ln 0,25 + 4,0/s | `subject_check` |
| Hai người là "tách nhau" | 0,25 BL | `subject_check` |
| Sai số vị trí khi đứng yên | 0,12 BL | PT. **Hẹp:** tầm với chứa 95,6–99,7 % chuyển động thật, phần còn lại thành "chưa chắc" |
| Tốc độ tối đa | 2,2 BL/s (≈ 4 m/s) | vật lý: chạy, bật nhảy khi đá |
| Gia tốc | 5,6 BL/s² | vật lý: 1 g với người 1,75 m |
| Cửa sổ đo tốc độ | 60–210 ms | PT |
| Người khác có thể đi xa hơn | × 1,25 | PT, trên clip lấy bớt khung còn 10 hình/s; ở đó cần ít nhất 1,05 |
| Hướng mặt | 0,015 BL + 0,3/s | PT. **Hẹp:** chứa 98,9–100 % |
| Dáng | 0,06 BL + 0,5/s | PT. **Hẹp:** chứa 96,4–98,8 % |
| Khớp hoa văn áo | tương quan ≥ 0,6 | bản 2, PT. **Hẹp:** có giá trị 0,61 |
| Áo trơn | độ lệch < 35 % độ sáng, hoặc < 25 bậc với áo tối | PT. **Hẹp:** khoảng 10 % khung áo xám và 3,5 % khung áo có hoa văn của clip đấm |
| Lệch màu áo trơn | 40 trên 255 | PT; cùng áo nhiều nhất 33, trắng/xám/đen cách nhau ≥ 49 |
| Số khung áo được nhớ | 4 | PT; với một khung, cùng người khớp 0,86 sau 8 khung, với bốn khung 0,95 |
| Phần lần thấy để coi là mặc giống | 1/4 | PT; người mặc giống ≥ 0,39, áo khác ≤ 0,05. **Hẹp:** áo đen với áo tối khác tới 0,24 |
| Một người bị báo hai lần | 0,05 BL (≈ 9 cm) | PT |
| Nhìn rộng | 1,25 BL, mỗi 125 ms | tính từ tốc độ tối đa và giới hạn chi phí S8 |

## 4. Điều nó không thể biết

- Lựa chọn có đúng người hay không. Nếu **đúng lúc bấm chọn** người được chọn bị người mặc giống che kín, tư thế người che được nhận và theo tiếp. Thử bắt đầu ở nhiều thời điểm khác nhau thì đây là loại sai duy nhất còn thấy.
- Người mặc giống, cùng hướng mặt và dáng, thay đúng chỗ khi chưa từng được nhìn thấy trước đó.
- Người thứ ba: model báo nhiều nhất hai tư thế, nên có thể có người không được báo.
- Hai áo tối trơn khác nhau, hoặc một sọc mảnh trên áo trơn: có thể bị coi là giống. Khi đó nó im lặng nhiều hơn chứ không nhận bừa.
- Sau khi hai người giống nhau che nhau, ai là ai. Người dùng phải chọn lại.
- Góc và vị trí là hình chiếu 2D. Số đúng/sai ở đây nói về **chọn đúng người**, không nói góc khớp chính xác tới đâu.
- Clip phát triển là clip ghép từ ít người biểu diễn, 90 khung mỗi clip. Kết quả trên chúng không phải bằng chứng cho clip mới, vì các giới hạn được chọn ở đó.

## 5. Kết quả (Lite, chấm một lần sau khi khóa mã)

Mã khóa ở `7c30d2d`, luật chấm ở `c06dcd2`; sau đó mới rút 104 clip `final17`. Hai bộ cũ (`p15`, `confirm` của Prompt 15–16) chạy lại để chắc không mất gì. Số từng clip: [`prompt17-select-v3.json`](prompt17-select-v3.json).

A = app hôm nay (cả khung hình). D = chọn một lần. R = được hỏi lại khi mất dấu, nhiều nhất ba lần chọn. "Sai mà vẫn ra số" là clip lấy số đo của người khác mà không báo.

| Bộ, nhóm | Clip | Sai mà vẫn ra số: A / D / R | Khung đúng người: A / D / R |
|---|---:|---:|---:|
| Mới: mặc giống nhau | 48 | 13 / **0** / **0** | 35 % / 71 % / 86 % |
| Mới: áo trơn trắng, xám, đen | 40 | 0 / 0 / 0 | 91 % / 92 % / 98 % |
| Mới: chỉ thấy thân trên | 16 | 7 / **0** / **0** | 13 % / 48 % / 78 % |
| Cũ: có người khác (p15) | 152 | 49 / **0** / **0** | 5 % / 82 % / 93 % |
| Cũ: đứng xa (p15) | 46 | 0 / 0 / 0 | 35 % / 81 % / 94 % |
| Cũ: hai người (confirm) | 64 | 26 / **0** / **0** | 35 % / 85 % / 90 % |
| Cũ: một người (confirm) | 60 | 0 / 0 / 0 | 85 % / 89 % / 96 % |
| Cũ: chọn muộn, chọn lại (confirm) | 16 | 0 / 0 / 0 | 51 % / 25 % / 99 % |
| Cũ: người dùng chọn nhầm người | 8 | 4 / 8 / 8 | không tính |

Khi người dùng chọn nhầm, D và R theo đúng người đã được chọn. Không phép đo nào phát hiện được điều đó; màn hình chọn phải cho thấy rõ đang chọn ai.

| Tiêu chí | Kết quả |
|---|---|
| S1 không lấy số của người khác | đạt, 0 clip ở mọi nhóm |
| S2 khung sai | đạt, 0 trên mọi khung của ba nhóm mới |
| S3 áo trơn không kém áo thật | đạt |
| S4 vẫn hữu ích khi có người mặc giống | đạt, 12/12 (cần 9) |
| S5 không mất kết quả cũ | đạt, 130 (cần 122) và 43 (cần 41) |
| S6 chọn lại có ích và không thêm sai | đạt, 43 → 48 và 45 → 53, thêm 0 sai |
| S7 vị trí khớp không kém | đạt, góc gối lệch 2,4° so với 2,9° của A (5.743 cặp) |
| S8 chi phí | đạt, 1,32 lần A |

**Quyết định theo luật đã viết: đủ điều kiện để đề xuất đưa vào app.** Đưa vào hay không và giao diện nào là việc Owner duyệt (ADR-031).

Giới hạn khi đọc bảng này: clip được ghép từ vài người biểu diễn có giấy phép, 90 khung mỗi clip, chạy trên laptop trong container. 14 clip `distance` và 32 clip `another_person` không dựng được, có tên trong file kết quả. Một phần clip `final17` rút khi file tiêu chí còn chưa có ghi chú làm rõ cuối cùng; không ngưỡng nào đổi sau khi rút.

## 6. Bản 4, 5 và 6: bớt dừng thì lại nhầm

**Kết luận: cả ba bị bỏ, bản 3 được giữ.** Mục này ghi lại vì sao, để không ai thử lại đúng hướng đó.

**COMFI bị loại khỏi nghiệm thu ngày 31/12/2026** (không có bằng chứng về sự đồng ý của người tham gia); các số trên bộ đó chỉ để hiểu lý do.

**Lý do thử.** Bản 3 được thử trên 17 người thật của bộ dữ liệu COMFI: 136 video đi và nhảy, mỗi video chạm một lần, chấm bằng điểm gắn trên người ([tiêu chí](../accuracy/prompt17-follow-criteria.json), ghi trước). Nó không bám nhầm ai, nhưng chỉ đúng người ở 63 % số hình; mức đề ra là 80 %. Ở 49 video nó dừng vì "gặp người giống", và người đó chính là anh ta: model đặt mũi lệch 2,3–4 % chiều cao trong một hình (giới hạn 2,25 % ở 40 hình/giây), thân người ấy bị nhớ như người khác, hình kế tiếp gặp lại thì dừng.

**Ba bản cùng một ý:** một thân người đúng chỗ, đúng tư thế, đúng áo mà chỉ mặt sai thì bỏ hình đó, chưa coi là người khác.

| Bản | Thêm gì | Kết quả |
|---|---|---|
| 4 ([tiêu chí](prompt17-v4-criteria.json), [số liệu](prompt17-select-v4.json)) | giữ giới hạn mặt của lần nghi đầu tiên | người thật: 63 % → 86 % (8 người để dành: 88 %), 0 video nhầm; clip ghép: 0 nhầm. **Kiểm độc lập phá được:** người mặc giống vào đúng chỗ anh ta thì được theo sau vài hình, hoặc ngay ở lần nhìn thứ hai |
| 5 ([tiêu chí](prompt17-v5-criteria.json)) | sau khi nghi, mặt phải khớp chặt, tối đa 100 ms | **trượt tiêu chí viết trước:** thay người đột ngột: nhầm ở 417 trên 900 cảnh, cho phép 314 |
| 6 ([tiêu chí](prompt17-v6-criteria.json)) | thân người phải đi tiếp đúng đường của anh ta, lệch dưới 0,05 BL | clip ghép: 0 nhầm; cảnh ngẫu nhiên: xem dưới. **Kiểm độc lập phá được theo bốn cách** ([test](../../../../backend/tests/unit/test_subject_select_doubles.py)) |

**Vì sao clip ghép không thấy lỗi này:** trong 104 clip không có lúc nào model đặt sai mũi đúng khi người mặc giống đứng đúng chỗ. Vì vậy các bản sau được so trên **cảnh ngẫu nhiên** vẽ bằng số, biết trước ai là ai (`backend/tests/support/select_scenes.py`, [số liệu](prompt17-select-scenes.json)). Tần suất nhiễu là giả định: bảng chỉ để so hai bản, **không phải tỷ lệ lỗi thật**.

| Cảnh | Bản 3: cảnh có nhầm | Bản 6: cảnh có nhầm |
|---|---:|---:|
| Người mặc giống đi ngang (10.000) | 87 | 90 |
| Người mặc giống đi ngang (900 cảnh quyết định) | 3 | 4: **trượt mức "không hơn bản 3"** |
| Hai người đứng sát (900) | 157 | 147 |
| Thay người đột ngột (900), trong các cảnh còn đang theo | 301/540 | 356/674 |
| Cảnh người kiểm dựng để phá (500) | 194 | 310 |

Hàng 10.000 cảnh được thêm sau khi thấy mức kia trượt và ghi ra trước khi chạy; đếm theo cặp thì hai bản ngang nhau. Hàng cuối mới là chỗ khác biệt: ở 122 cảnh chỉ bản 6 nhầm, ở 6 cảnh chỉ bản 3 nhầm.

**Giới hạn chung của mọi bản, kể cả bản 3.** Khi hai người mặc giống nhau, cùng cỡ, **chồng lên nhau**, mặt chỉ lệch dưới 3 % chiều cao và model chỉ báo một người, thì vẫn có cảnh nhầm: 194 trên 500 cảnh dựng để phá. Khi video đã cắt ghép, nhảy từ người này sang người mặc giống ở cùng chỗ, hơn nửa số cảnh nhầm. Hướng dẫn quay phải nói rõ: đừng để người mặc giống đứng sát, và dùng video gốc chưa cắt.

**Bản 3 trên 104 clip vẽ lần thứ ba** (cỡ, nhịp, vị trí và người dùng giả khác; mức như mục 5):

| Nhóm | Clip | Sai mà vẫn ra số: A / D / R | Khung đúng người: A / D / R |
|---|---:|---:|---:|
| Mặc giống nhau | 48 | 13 / **0** / **0** | 35 % / 74 % / 85 % |
| Áo trơn trắng, xám, đen | 40 | 0 / 0 / 0 | 92 % / 93 % / 98 % |
| Chỉ thấy thân trên | 16 | 8 / **0** / **0** | 11 % / 55 % / 79 % |

S1, S2, S3, S4 (12/12), S7 (góc gối 2,6° so với 3,6° của A) và S8 (1,30 lần A) đạt trên bộ này; S5 và S6 cần hai bộ cũ, đã đạt ở mục 5 với đúng mã này. Ở 4 khung của R hai cách chấm không thống nhất; không mức nào đếm chúng. Số từng clip: [`prompt17-select-v3-again.json`](prompt17-select-v3-again.json).

**Muốn bớt dừng** thì cần đo khuôn mặt bằng nhiều điểm thay vì một điểm mũi, tức là đo tốt hơn chứ không phải bỏ qua. Việc đó cần video người thật được phép dùng để kiểm (câu hỏi đang chờ Owner), nên chưa làm.

`backend/tests/unit/test_select17_evidence.py` đếm lại các bảng của bản 3 và 4 từ số từng clip, không dùng mã của công cụ chấm.
