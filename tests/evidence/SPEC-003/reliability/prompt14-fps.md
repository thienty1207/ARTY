# SPEC-003 · Prompt 14 mục E: độ tin cậy theo FPS (thử nghiệm)

## 1. Tiêu chí, viết trước khi chạy phương pháp mới

Bản máy đọc được, gồm đủ giới hạn, lưới tham số và cách chia: [prompt14-fps-criteria.json](prompt14-fps-criteria.json). Script đánh giá đọc file này và ghi SHA-256 của nó vào kết quả. Khi viết, chỉ biết số liệu của Prompt 13 và tốc độ đỉnh thật của các chuyển động thử; chưa chạy phương pháp mới nào.

Mốc so sánh là `arty.reliability/0` (min 3) trên **phần giữ riêng**. Một phương pháp chỉ được chọn khi đạt **mọi** dòng:

| Tiêu chí | Giới hạn |
|---|---|
| Giữ dù sai trên 10° | tỷ lệ trong số giá trị giữ tăng không quá 0,5 điểm %, số lượng không quá 1,25 lần v0; p95 tăng không quá 0,5° |
| Loại dù đúng trong 5° | giảm ít nhất 5 điểm % |
| Chênh lệch FPS (24–120 fps, cùng chuyển động) của tỷ lệ giữ giá trị đúng | không quá nửa của v0 và không quá 15 điểm % |
| Không đánh đổi giữa các FPS | không FPS nào mất quá 5 điểm % giá trị đúng so với v0 |
| Lệch mốc pha của các pha còn giá trị | p95 tăng không quá 17 ms |
| Giữ chuyển động nhanh | số giá trị đúng của pha swing ở cú đá nhanh không giảm; chuỗi góc và tốc độ đỉnh không đổi |
| Chi phí | thời gian và bộ nhớ không quá 2 lần v0 |
| 22 kịch bản Prompt 13 | giữ dù sai không quá 2 như v0 |

Đáp án là chính chuyển động liên tục, không nhiễu, lấy mẫu mỗi 1 ms và đo bằng mã riêng không dùng engine. Khác với đáp án của Prompt 13 (clip sạch ở đúng các khung đó), nó tính cả sai số do lấy mẫu thưa. Tham số chỉ được chọn trên phần tinh chỉnh; phần giữ riêng dùng chuyển động, tốc độ, chân, FPS và seed khác, chạy một lần sau khi đã chọn.

## 2. Kết luận

- **Nguyên nhân:** phép thử nhiễu của v0 dịch mỗi khung một cách độc lập. Ở 60 fps, cú dịch đó tạo ra tốc độ hông giả đúng bằng cỡ làm đứt đoạn chạy đà, nên cả pha `approach` (7 giá trị) thành "không rõ". Đây là hạn chế của phép thử kết hợp với cách engine tìm pha chạy đà; góc đo ở 60 fps không kém hơn.
- **Phương pháp mới:** không phương pháp nào trong ba nhóm A, B, C đạt đủ tiêu chí. **Giữ `arty.reliability/0`**, không thêm lựa chọn nào vào code chính, không có phiên bản Dart của phương pháp mới.
- **23,037° giữa Lite và Full:** hai model đặt cổ chân và gối ở chỗ khác nhau trong cùng hai khung hình. Mốc pha không gây ra số này.
- Lỗi góc nghiêng thân qua mốc 180° (P14-18) đã sửa ở Python và Dart. Kết quả v0 trên mọi số liệu cũ không đổi.

Số liệu đầy đủ: [prompt14-reliability.json](../benchmarks/prompt14-reliability.json). Tất cả là khung xương tổng hợp, trừ mục 5 và 6. Không phần nào chứng minh độ chính xác trên bóng đá thật.

## 3. Nguyên nhân, thay từng yếu tố một

Chuyển động `kick` ×1,0, không nhiễu, 35 giá trị mỗi clip. "6 bộ" là bốn mẫu dịch của v0 và năm bộ khác, để không kết luận từ một bảng dấu may rủi.

| FPS | Khung | v0 giữ | Trung bình 6 bộ | Số bộ mất pha chạy đà | Tốc độ hông giả (RMS, thân/giây) |
|---:|---:|---:|---:|---:|---:|
| 10 | 26 | 7/35 | 17,17 | 3/6 | 0,22 |
| 15 | 39 | 29/35 | 29,33 | 0/6 | 0,302 |
| 24 | 62 | 29/35 | 29,83 | 0/6 | 0,464 |
| 25 | 65 | 30/35 | 29,33 | 0/6 | 0,488 |
| 30 | 78 | 31/35 | 30,17 | 0/6 | 0,593 |
| 50 | 130 | 31/35 | 28,0 | 2/6 | 0,993 |
| 60 | 156 | 24/35 | 23,33 | 6/6 | 1,144 |
| 120 | 312 | 30/35 | 30,17 | 0/6 | 2,376 |

**Phép tính.** Một cú dịch ±0,02 chiều dài thân đổi dấu giữa hai khung làm hông "nhảy" 0,04 thân, tức tốc độ giả 0,04 × FPS. Pha chạy đà cần hông liên tục nhanh hơn 1 thân/giây trong ít nhất 300 ms. Đoạn này chỉ bị đứt khi |tốc độ thật − 0,04 × FPS| < 1. Chạy đà thật ở đây nhanh 2 thân/giây:

| FPS | 0,04 × FPS | Chênh với 2,0 | Khung bị kéo xuống dưới 1 | Mất pha chạy đà (24 mẫu) |
|---:|---:|---:|---:|---:|
| 24 | 0,96 | 1,04 | 0 % | 0 |
| 30 | 1,2 | 0,8 | 5,0 % | 0 |
| 50 | 2,0 | 0,0 | 5,0 % | 2 |
| 60 | 2,4 | 0,4 | 5,1 % | 6 |
| 90 | 3,6 | 1,6 | 0 % | 0 |
| 120 | 4,8 | 2,8 | 0 % | 0 |

Trên 5 tốc độ chuyển động × 7 FPS, phép tính đoán đúng 33/35 cặp; hai cặp còn lại nằm ngay trên ranh giới, chênh đúng 1,0 (`cause.run_up_speed`). Vì vậy lỗi **không tăng đều theo FPS**: 120 fps lại không mất. Ở 30 fps có khung tụt nhưng không mất pha; có ít khung hơn nên đoạn dài ít khi bị chia nhỏ đến dưới 300 ms.

| Yếu tố | Kết quả |
|---|---|
| Biên độ dịch | 60 fps: 0,005 thân giữ 35/35; 0,01 và 0,02 còn 24, mất pha chạy đà ở 6/6 bộ. 30 fps: gấp đôi biên độ lên 0,04 không mất pha chạy đà |
| Tương quan thời gian | 60 fps: dịch mượt theo mốc 33 ms mất ở 1/6 bộ, từ 50 ms trở lên 0/6. Giữ một cú dịch cho mỗi 33 ms (như clip 30 fps) cũng 0/6 |
| Chỉ dịch điểm dùng tìm pha | 60 fps: 24/35, đúng bằng v0 |
| Chỉ dịch điểm dùng đo góc | 60 fps: 35/35. Góc không phải nguyên nhân |
| Khoảng cách thời gian | 60 fps vẫn mất pha: đều 6/6, VFR nhẹ 5/6, PTS rung 6/6, rớt 10 % khung 3/6, VFR mạnh 1/6. 30 fps: 0/6 ở mọi kiểu |
| Tốc độ chuyển động | 60 fps mất ở 4/6 (×0,85), 6/6 (×1,0), 5/6 (×1,5) |
| Chân trái hay phải | 60 fps: 5/6 và 6/6. Không phải do hướng |
| Che tay trong swing | Không đổi việc mất pha chạy đà ở 60 fps |
| Nhiễu sẵn trong điểm | Nhiễu trắng 3 px ở 60 fps làm **chính engine** mất pha chạy đà (28 giá trị trước khi kiểm). Nhiễu cùng cỡ nhưng mượt theo thời gian thì không |

Trường hợp **10 fps khác hẳn**: tốc độ cổ chân đo được chỉ 10,97 thân/giây, sát ngưỡng 10 để nhận là cú đá. Vài cú dịch kéo nó xuống dưới ngưỡng và cả bốn pha cùng mất.

Dòng nhiễu trắng cho thấy cảnh báo ở 60 fps không hoàn toàn vô lý: engine thật sự nhạy với rung từng khung khi tìm chạy đà. Muốn sửa tận gốc thì sửa cách tìm pha (ví dụ đo tốc độ hông trên một khoảng thời gian cố định), nhưng việc đó đổi kết quả mặc định nên cần owner quyết định. Cách này **chưa được thử**.

## 4. So phương pháp

- **A:** dịch theo tín hiệu thời gian (mốc 50/100/200 ms, biên độ 0,02/0,025). Chọn được trên phần tinh chỉnh: 200 ms, 0,025.
- **B:** không tìm lại pha, dời hai đầu pha ±20/40/60 ms. Chọn được: ±20 ms.
- **C:** 8 mẫu dịch của v0, lấy phân vị 0,5/0,75 thay cho giá trị lớn nhất. Chọn được: 0,75.

Phần giữ riêng: 92 clip, 2849 quan sát, engine đo được 2847, trong đó 2598 đúng trong 5° và 92 sai trên 10°.

| Chỉ số | Engine, không kiểm | v0 | A | B | C |
|---|---:|---:|---:|---:|---:|
| Giữ | 2847 | 2119 | 1962 | 2282 | 2444 |
| Không rõ | 0,07 % | 25,62 % | 31,13 % | 19,9 % | 14,22 % |
| Loại dù đúng | 0 % | 21,36 % | 28,64 % | 14,82 % | 9,97 % |
| Giữ dù sai trên 10° | 92 (3,23 %) | 9 (0,42 %) | 30 (1,53 %) | 19 (0,83 %) | 18 (0,74 %) |
| MAE / trung vị sai số | 1,955° / 0,551° | 1,112° / 0,387° | 1,407° / 0,386° | 1,185° / 0,359° | 1,21° / 0,406° |
| p95 / lớn nhất | 7,607° / 68,505° | 4,28° / 28,081° | 5,299° / 62,654° | 3,907° / 68,505° | 4,632° / 35,325° |
| Lệch mốc pha, p95 | 214 ms | 178 ms | 186 ms | 190 ms | 182 ms |
| Pha thật còn giá trị | 91,57 % | 81,98 % | 85,76 % | 89,24 % | 87,21 % |
| Swing nhanh ×1,5 giữ đúng (trên 113) | 113 | 81 | 84 | 75 | 95 |
| Chênh lệch 24–120 fps (điểm %) | 0 | 9,61 | 3,86 | 4,27 | 8,92 |
| Thời gian so với v0 | – | 1 | 1,34 | 0,47 | 1,98 |
| Bộ nhớ đỉnh (KiB) | – | 420 | 352 | 422 | 361 |
| 22 kịch bản cũ: giữ dù sai | 9 | 2 | 4 | 2 | 3 |

Tỷ lệ giữ giá trị đúng theo FPS, cùng chuyển động. Trong ngoặc: tổng giữ; giữ dù sai. Mỗi FPS có 6 clip.

| FPS | v0 | A | B | C |
|---:|---:|---:|---:|---:|
| 10 | 92,86 % (39; 0) | 95,24 % (40; 0) | 92,86 % (39; 0) | 100,0 % (42; 0) |
| 15 | 82,87 % (170; 6) | 69,06 % (143; 4) | 77,9 % (147; 0) | 93,37 % (187; 5) |
| 24 | 86,81 % (168; 0) | 69,23 % (142; 6) | 84,62 % (160; 1) | 95,6 % (190; 3) |
| 25 | 84,66 % (163; 0) | 71,96 % (150; 7) | 84,66 % (164; 3) | 94,18 % (187; 3) |
| 30 | 85,41 % (163; 0) | 69,73 % (141; 3) | 85,95 % (166; 2) | 96,22 % (189; 1) |
| 50 | 77,2 % (156; 0) | 70,47 % (141; 1) | 88,6 % (178; 1) | 94,3 % (190; 1) |
| 60 | 77,89 % (154; 0) | 72,11 % (143; 3) | 88,42 % (176; 3) | 88,95 % (178; 2) |
| 120 | 85,19 % (168; 1) | 68,25 % (133; 1) | 88,89 % (175; 2) | 87,3 % (172; 1) |

Dòng 10 fps có tỷ lệ cao nhưng rất ít số: engine chỉ đo được 42 trên 210 giá trị có thể có.

**Vì sao không chọn:**

- **A** trượt 6 tiêu chí: giữ dù sai (tỷ lệ, số lượng, 22 kịch bản cũ), p95, loại dù đúng, mất giá trị ở từng FPS. Nó đều giữa các FPS vì loại nhiều ở mọi FPS.
- **B** trượt 2: giữ dù sai 19 (giới hạn 11,25), swing nhanh giữ đúng 75 (v0: 81). B giảm chênh lệch FPS rõ nhất mà vẫn giữ được nhiều hơn, nhưng do không tìm lại pha nên bỏ lọt pha đặt sai, có giá trị lệch 68,5°.
- **C** trượt 3: giữ dù sai 18 (giới hạn 11,25), chênh lệch FPS 8,92 (giới hạn 4,8), 22 kịch bản cũ 3 (giới hạn 2). Thời gian 1,98 lần, sát giới hạn 2.

Chuỗi góc và tốc độ đỉnh giống nhau ở mọi phương pháp vì phép thử không ghi vào kết quả engine. Kết quả từng điều kiện (VFR, trùng PTS, khoảng trống, che, ngoại lai, mờ, người thứ hai, đứng, đi, hai cú đá) nằm ở `held_out.*.by_condition`.

**Một lỗi của mã đánh giá, sửa sau lần chạy đầu.** Đáp án liên tục ban đầu quên điều kiện "chạy đà dài ít nhất 300 ms" của định nghĩa v0, nên mốc đầu pha chạy đà sai ở hai chuyển động giữ riêng (717 và 840 ms thay vì 1 ms). Lỗi lộ ra khi xem kết quả giữ riêng (lệch mốc p95 khoảng 800 ms). Đã sửa bằng test đối chiếu với engine ở 240 fps, không đổi tiêu chí hay tham số. Phần tinh chỉnh và lựa chọn tham số không đổi. Trước và sau khi sửa đều không phương pháp nào đạt; với B, `fps_spread`, `no_fps_loses` và `phase_boundary` chuyển từ trượt sang đạt. Vì thế phần giữ riêng đã chạy lại, không phải đúng một lần như mục 1 dự định.

## 5. Ba cặp pose thật đã lưu, xét riêng từng cặp

Đây là mức **lệch nhau**, không phải sai số: không có đáp án cho clip thật. Mỗi ô: số giá trị cả hai bên cùng giữ; lệch lớn nhất; số giá trị lệch trên 10°.

| Cặp | Không kiểm | v0 | A | B | C |
|---|---|---|---|---|---|
| Python ↔ libyuv | 196; 76,743°; 13 | 89; 5,17°; 0 | 102; 8,664°; 0 | 100; 8,159°; 0 | 113; 6,808°; 0 |
| Kotlin ↔ libyuv | 196; 53,483°; 3 | 103; 10,951°; 1 | 101; 10,951°; 1 | 104; 2,835°; 0 | 119; 10,951°; 1 |
| Lite ↔ Full | 94; 71,692°; 15 | 36; 11,564°; 1 | 50; 21,263°; 3 | 46; 11,564°; 1 | 53; 20,901°; 2 |

Số của v0 trùng số liệu Prompt 13.

## 6. Gối phải trong pha swing của `real_punt.mp4`: Lite và Full

Chạy lại mỗi model 2 lần trong container không mạng: hai lần giống nhau và giống hệt pose đã lưu (lệch 0 px).

| | Lite | Full |
|---|---|---|
| Pha swing | 2433–2500 ms, 3 khung | 2433–2467 ms, 2 khung |
| Khung dùng được | 2/3 (khung 2500 ms: gối có độ tin thấp) | 2/2 |
| Trung vị | 107,705° | 130,742° |

| Khung | Gối Lite | Gối Full | Lệch góc | Khoảng cách hông / gối / cổ chân giữa hai model (thân) |
|---:|---:|---:|---:|---|
| 2400 | 108,09° | 106,22° | 1,87° | 0,03 / 0,05 / 0,04 |
| 2433 | 83,8° | 94,62° | 10,82° | 0,02 / **0,18** / 0,06 |
| 2467 | 131,61° | 166,87° | 35,25° | 0,03 / 0,03 / **0,49** |
| 2500 | không rõ | 97,22° | – | 0,06 / – / 0,12 |
| 2533 | 127,15° | 137,34° | 10,19° | 0,02 / 0,06 / 0,03 |

- **Mốc pha:** hai model bắt đầu swing cùng khung, chỉ khác khung cuối. Lite không có góc ở khung cuối đó, nên trên đúng hai khung chung vẫn là 107,705° và 130,742°. Toàn bộ 23,037° bằng trung bình của 10,82° và 35,25°.
- **Điểm mốc:** phần lớn đến từ cổ chân ở khung 2467 ms, hai model đặt cách nhau 0,49 chiều dài thân.
- **Độ nhạy khi dời mốc một khung:** Full đi từ 94,6° đến 166,9°, Lite từ 107,7° đến 131,6°. Hai hoặc ba khung ở đoạn nhanh nhất không đủ để tóm tắt bằng một số.
- **Phản ứng của các quy tắc:** v0 loại cả hai vì `too_few_frames` (cần 3 khung dùng được). Riêng phép thử nhiễu thì không thấy vấn đề: chỉ đổi 3,273° và 1,717°, dưới ngưỡng 5°. A và C cũng vậy. B thấy cả hai không ổn định (22,832° và mất giá trị).
- Loại cả hai chỉ có nghĩa là không hiện số không chắc. Nó **không** cho biết model nào đúng. Muốn biết cần nhãn do người đặt ở các khung 2433–2533 ms.

## 7. Giới hạn

- Khung xương tổng hợp nhìn ngang, hai cú đá phẳng. Hướng máy khác, khung dọc trong tổng hợp và cả clip nhiều người không nằm trong thử nghiệm này. Trong clip thật có bản xoay và bản hai người (mục 5), không có đáp án.
- Không chạy tích đầy đủ mọi FPS × nhiễu × điều kiện; danh sách bỏ lại nằm trong `left_out` của file tiêu chí.
- Nhiễu tương quan của phần đánh giá (mốc 80 ms) cùng dạng với cú dịch của A, nên có thể ưu ái A. A vẫn trượt.
- 92 clip dùng chung ít chuyển động, nên các giá trị không độc lập. Số "giữ dù sai" nhỏ (9 đến 30), chênh vài đơn vị không có ý nghĩa thống kê.
- Thời gian đo trên một laptop, một lần mỗi clip.
- **Lỗi khác, chưa sửa:** trung vị của góc nghiêng thân lấy trực tiếp trên số độ. Với số khung chẵn dao động quanh ±180°, nó có thể ra khoảng 0°. Chỉ xảy ra khi thân chúc đầu xuống; sửa sẽ đổi kết quả mặc định của engine.

## 8. Chạy lại

Từ `backend/`; `POSES` là thư mục pose đã lưu của Prompt 12, nằm ngoài Git:

```text
uv run --with numpy==2.5.5 python -m tests.support.fps_eval --criteria ../tests/evidence/SPEC-003/reliability/prompt14-fps-criteria.json --out OUT.json --pair LITE.json FULL.json --set python=POSES/py_ref --set kotlin=POSES/kotlin --set libyuv=POSES/libyuv
```

`LITE.json` và `FULL.json` là kết quả của `app.tools.pose_spike --single real_punt.mp4 --dominant-foot right --i-have-rights --variant lite|full`. Không có `--pair` và `--set` thì chỉ chạy phần tổng hợp.
