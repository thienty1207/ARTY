# Chọn người thực hiện: thiết kế thử nghiệm

28/12/2026 · Prompt 16C · [ADR-031](../../../../docs/DECISIONS.md#adr-031) phương án 3 · **EXPERIMENTAL / NOT APPROVED FOR PRODUCTION.** Trang này và [`prompt16c-criteria.json`](prompt16c-criteria.json) được viết trước khi có mã và trước mọi kết quả của prototype.

## 1. Chỗ đứng

`backend/app/tools/subject_select.py`, chạy bằng tay như `subject_check`. Không file nào của app, API, worker hay pipeline gọi tới nó. Không đổi hợp đồng `arty.pose_motion`, không đổi model, ngưỡng tin cậy hay thư viện.

Prototype bọc quanh model qua giao diện `PoseEstimator` có sẵn: nhận một hình đầy đủ, trả về một tư thế của người đã chọn, hoặc không trả gì. Nhờ vậy bước đọc video, PTS, góc và pha vẫn là mã của engine, không có bản thứ hai.

## 2. Đầu vào

`arty.subject_selection` phiên bản 1: `time_ms` của một khung hình có thật, và đúng một trong hai:

- `point`: `x`, `y` trong 0–1 của hình đã dựng thẳng;
- `box`: `left`, `top`, `right`, `bottom`, cùng hệ tọa độ.

Tracker chỉ được dùng: lựa chọn này, khung hình hiện tại và các khung đã xử lý. Khung trước lúc chọn không có tư thế (`before_selection`). Nhãn, tên file và mô tả kịch bản không bao giờ được truyền vào.

## 3. Các phương án

| | Vùng đưa cho model | Khi nào không trả lời |
|---|---|---|
| A | cả hình | model không thấy ai, hoặc thấy nhiều người |
| B | như A | thêm: `arty.subject_check` v1 giữ lại cả clip |
| C | một vùng cố định quanh người được chọn | như A, trong vùng đó |
| D | vùng đi theo người được chọn | thêm: mọi lúc không chắc còn là người đó |

**Bắt đầu.** Từ khung người dùng xác nhận, hoặc từ điểm chạm với vài cỡ vùng quanh điểm đó, model phải cho ra đúng một người chứa lựa chọn. Không có ai: `nobody_there`. Hai người đều hợp: `more_than_one_there`. Không tự chọn thay người dùng.

**Theo.** Ở mỗi khung, D nhận một tư thế khi có đủ:

1. ở trong tầm một cơ thể đi tới được kể từ khung đã xác nhận gần nhất, và cỡ người không đổi quá mức (giới hạn của `subject_check` v1, cùng cách tính);
2. không có người thứ hai cũng hợp với điều 1;
3. phần thân trong hình vẫn là phần thân của khung đã xác nhận gần nhất. Cách so điểm ảnh được chọn trên các clip `development`, đơn giản nhất mà đủ.

Không đủ thì khung đó không có tư thế, kèm lý do. Tư thế cũ không bao giờ được dùng lại để tạo số đo.

**Mất dấu.** Quá 500 ms không xác nhận được (giới hạn của `subject_check` v1) là mất hẳn: các khung còn lại của clip không có tư thế, dù trong hình có ai. Trong 500 ms đó, bắt lại phải thỏa đủ ba điều trên. Prototype không tự bắt lại sau một lần mất dài, vì không có cách nào biết đó vẫn là người cũ; ứng dụng thật sẽ phải hỏi lại người dùng.

**Điều nó không thể biết.** Người dùng chọn nhầm ngay từ đầu thì D bám đúng người đã chọn, tức là sai người thực hiện. Kết quả này được báo riêng, không tính là tracker đổi người.

## 4. Hình học

- Vùng là phần giao của một hình chữ nhật với hình gốc, tính bằng điểm ảnh nguyên. Không phóng to, không thêm viền: model tự co giãn và giữ tỷ lệ.
- Điểm khớp được đổi về hình gốc: `x = (trái + x' × rộng_vùng) / rộng_hình`, tương tự cho `y`; `z` nhân `rộng_vùng / rộng_hình` vì MediaPipe cho `z` theo bề rộng ảnh. PTS không đổi.
- Điểm khớp mà model đoán ra **ngoài vùng** nhưng còn trong hình là điểm model chưa nhìn thấy: ghi null, không ghi số. Ngoài hình thì theo quy tắc `out_of_frame` có sẵn.
- Kiểm bằng model giả biết trước đáp án: sai số tọa độ và góc sau khi cắt và đổi về, ở mép hình, ở 0°, 90°, 180°, 270°.

## 5. Tách dữ liệu

Bộ dựng clip và phần chấm do QA viết, tracker do AI & CV viết. Lúc chạy benchmark, container của tracker chỉ có video mang tên vô nghĩa, lựa chọn, model và `backend/app`. Một test chứng minh: đổi các khung hình phía sau không làm đổi kết quả của các khung phía trước.

Clip `development` là những clip duy nhất được xem khi viết tracker. Trước khi chạy phần còn lại, mã được commit; sửa sau đó phải ghi lý do và chạy lại tất cả.

## 6. Đã làm khác thiết kế, trước khi chạy benchmark

28/12/2026. Mã: `backend/app/tools/subject_select.py`, phiên bản 1; bộ chạy: `backend/tests/support/select_run.py`. Các giới hạn dưới đây được chọn trên 16 clip `development`, nên kết quả trên 16 clip đó không nói gì về clip mới.

| | Giá trị | Vì sao |
|---|---|---|
| Lề của vùng đang theo | tầm đi tới + 0,25 cơ thể, tối đa 1,0 | Không có mức tối đa thì sau vài khung bị che, vùng to ra và người nhỏ biến mất khỏi mắt model |
| Lề của vùng cố định (C) | 1,0 cơ thể | như trên |
| Cỡ vùng quanh điểm chạm | 0,25; 0,5; 1 cạnh dài của hình | chọn lần đầu, chưa thử giá trị khác |
| Lề quanh khung người dùng | 0,5 cạnh dài của khung | chọn lần đầu, chưa thử giá trị khác |
| So phần thân | tương quan màu đã chuẩn hóa ≥ 0,6 | bị từ chối cao nhất 0,553; được nhận thấp nhất 0,615. **Khoảng hở hẹp** |

- **So phần thân trước, rồi mới đếm "hai người đều hợp".** Làm ngược lại thì người đứng cạnh khóa mất người được chọn sau một khung bị lỡ.
- **C dùng hai lượt nạp model:** một lượt ở chế độ ảnh để tìm người, một lượt ở chế độ video như app cho vùng cố định.
- **D0** là D bỏ phép so phần thân. Trên clip `development` có hai người, D0 bám nhầm 49 khung và nhận 4 clip sai; D bám nhầm 0. Vì vậy phép so được giữ, dù làm mất vài khung đúng.
- Phép so phần thân chỉ nhìn màu áo quần ở vùng vai–hông của khung gần nhất. Hai người mặc giống nhau thì nó không phân biệt được. Nó không nhận dạng ai và không lưu gì sau khi clip kết thúc.

## 7. Kết quả phiên bản 1

28/12/2026. Mã đóng băng ở `b0528e6`, tiêu chí SHA-256 `3b51b5c7…` (bản ở `b0a7b74`), 1.314 kết quả, không thiếu cái nào. Số đầy đủ và từng clip: [`prompt16c-select-v1.json`](prompt16c-select-v1.json). Theo luật viết trước, kết luận là **INCONCLUSIVE**: đạt K1, K3, K5, K6, K7, K8; không đạt **K2** và **K4**.

| Lite | A | B | C | D |
|---|---:|---:|---:|---:|
| Nhầm người mà vẫn đưa số, bộ `p15` (152 clip) | 49 | 34 | 8 | **0** |
| Nhầm người mà vẫn đưa số, bộ `new` (64 clip) | 24 | 14 | 11 | **0** |
| Đúng người và đưa số, `p15` | 4 | 2 | 76 | **83** |
| Đúng người và đưa số, `new` | 10 | 7 | 11 | **25** |
| Clip một người: khung bám đúng | 4.106/4.677 | như A | 2.654 | **2.584** |

- **K2:** ở `p15`, khung thấy rõ người đủ lớn, D bám đúng 1.365/2.586 (53 %), cần 60 %.
- **K4:** clip một người, D 898/1.440 (62 %), A 1.027/1.440 (71 %); cho phép kém 5 điểm.
- **K7 (0,63 lần) không có nghĩa là D rẻ hơn:** D ngừng gọi model sau khi mất dấu hoặc không bắt đầu được.

**Vì sao D bỏ cuộc: cách chọn bằng khung.** Tách theo cách người dùng chọn, bám đúng trên khung thấy người:

| Lite, D | Chọn bằng điểm | Chọn bằng khung |
|---|---:|---:|
| `new`, một người | 1.946/2.336 (83 %) | 638/2.341 (27 %) |
| `new`, hai người | 1.982/2.441 (81 %) | 590/2.243 (26 %) |
| `p15`, hai người | 2.291/2.813 (81 %) | 438/2.813 (16 %) |
| Clip không có khung đúng nào, cả ba dòng | 3/138 | 100/138 |

Khi chọn bằng khung, phiên bản 1 đòi 90 % điểm khớp nằm trong khung đúng như người dùng vẽ. Tiêu chí cho người dùng lệch tới 10 % mỗi cạnh, nên tay hay chân thường lọt ra ngoài và D từ chối bắt đầu. Cả 16 clip `development` đều chọn bằng điểm, nên lỗi này không lộ ra khi viết mã. Đó là lỗi của cách thử, do Orchestrator chọn bộ `development`.

Các nguyên nhân còn lại: mất dấu quá 500 ms (đúng thiết kế) và một clip một người bị coi là "nhiều hơn một người" lúc bắt đầu (`s05-B1`).

## 8. Phiên bản 2: điều được đổi và cách thử lại

Viết trước khi sửa mã. **Chỉ đổi luật chọn bằng khung**: khung được nới ra trước khi đếm điểm khớp. Mức nới được chọn trên bộ `development_box` (đúng 16 clip `development`, đổi điểm thành khung). Không giới hạn nào khác đổi.

Sau khi đóng băng, chạy một lần trên bộ **`confirm`**: 148 clip vẽ mới, cỡ người, vị trí, nhịp thời gian và độ lệch tay khác, điểm và khung đổi chéo. K1–K8 giữ nguyên từng chữ, `confirm` thay chỗ `new`. Bộ `p15` chạy lại với phiên bản 2.

Kết quả phiên bản 1 vẫn là kết quả của lần thử theo đúng tiêu chí ban đầu. Phiên bản 2 được sửa **sau khi thấy** kết quả đó, và ba cảnh gốc vẫn là ba cảnh ấy, nên nó chỉ trả lời: lỗi vừa tìm thấy có phải là lý do chính không.

**Mức nới đã chọn: 15 % mỗi cạnh**, mức nhỏ nhất trong các mức đã thử giúp cả 16 clip `development_box` bắt đầu được, như nhau với Lite và Full:

| Nới | 0 (phiên bản 1) | 10 % | 15 % | 20 % |
|---|---:|---:|---:|---:|
| Clip bắt đầu được | 3/16 | 14/16 | 16/16 | 16/16 |

Phiên bản 2 cũng **không còn dòng lệnh**: soát bảo mật cho thấy trong container công cụ không biết đang mở clip của ai. Muốn dùng với video người thật thì phải có lớp ngoài hỏi trước, như `scripts/predict_clips.py`, rồi soát lại.

## 9. Kết quả phiên bản 2

29/12/2026. Mã đóng băng ở `ece8fb9` trước khi vẽ bộ `confirm`; 74 file mã trong container trùng commit đó. 1.314 kết quả, không thiếu cái nào. Số đầy đủ và từng clip: [`prompt16c-select-v2.json`](prompt16c-select-v2.json). Theo luật viết trước, K1–K8 đều đạt: **PROMISING**.

**Đọc kết quả này kèm bốn điều.** Trong mọi clip, hai người mặc áo khác nhau, và [con số 0 của D dựa vào điều đó](#con-số-0-của-d-dựa-vào-màu-áo). Phiên bản 2 được sửa sau khi thấy phiên bản 1 không đạt. Bộ `confirm` là clip mới, nhưng vẽ từ cùng ba cảnh có giấy phép, nên không phải tập giữ riêng độc lập. Bộ `p15` không mới với cả hai phiên bản.

| Clip nhận nhầm người mà vẫn đưa số | A | B | C | D |
|---|---:|---:|---:|---:|
| Lite, `p15` (152 clip) | 49 | 34 | 15 | **0** |
| Lite, `confirm` hai người (64) | 23 | 16 | 16 | **0** |
| Full, `p15` (20) | 7 | 5 | 4 | **0** |
| Full, `confirm` hai người (32) | 11 | 10 | 7 | **0** |

| Clip đúng người và được đưa số | A | B | C | D |
|---|---:|---:|---:|---:|
| Lite, `p15` (152) | 4 | 2 | 113 | **129** |
| Lite, `confirm` hai người (64) | 9 ¹ | 8 ¹ | 24 | **43** |
| Lite, `confirm` một người (60) | 43 | 23 | **49** | 46 |
| Full, `p15` (20) | 0 | 0 | 12 | **17** |
| Full, `confirm` hai người (32) | 2 | 1 | 14 | **23** |
| Full, `confirm` một người (30) | **24** | 14 | 22 | 23 |

¹ **Đính chính 30/12/2026** (rà soát độc lập P17-AUDIT-1). Bản đầu ghi 10 và 9. Clip `confirm-p05-A2` có người được chọn bị che gần hết ở mọi khung, nên không khung nào chấm được, nhưng luật đếm vẫn coi là "đúng người". Bỏ clip đó thì A còn 9/19, B còn 8/19. C, D và mọi kết luận K1–K8 không đổi. File JSON giữ nguyên như lúc chấm.

**Clip không vẽ được.** Bộ `p15` có kế hoạch 184 clip có người khác và 60 clip quay xa; 32 và 14 clip không vẽ được vì phải phóng to cảnh gốc hoặc không vừa hình, nên các bảng ở đây chấm 152 và 46. Cả 32 clip đều có người thực hiện là `real_punt`. Bản đầu của trang này không nói điều đó. Bộ `confirm` vẽ đủ 148/148.

**Nguyên nhân chính của phiên bản 1 đúng là cách đọc khung.** Khung bám đúng của D, Lite:

| | Chọn bằng điểm | Chọn bằng khung |
|---|---:|---:|
| `confirm`, một người | 2.109/2.314 (91 %) | 2.106/2.310 (91 %) |
| `confirm`, hai người | 1.936/2.239 (86 %) | 2.049/2.441 (84 %) |
| `p15`, hai người | 2.291/2.813 (81 %) | 2.344/2.813 (83 %) |

### Đủ các chỉ số, Lite, `confirm`, 64 clip hai người

Cùng một bộ clip cho cả bốn biến thể; B dùng tư thế của A nên chỉ khác ở phần chấp nhận. Mỗi ô là tử số/mẫu số.

| Chỉ số | A | B | C | D |
|---|---:|---:|---:|---:|
| Khung bám đúng người, trên khung thấy người | 1.626/4.680 | như A | 3.478/4.680 | 3.985/4.680 |
| Bám đúng, trên khung chấm được | 1.626/2.970 | như A | 3.478/3.714 | 3.985/3.985 |
| Khung bám nhầm người, trên khung chấm được | 1.344/2.970 | như A | 236/3.714 | 0/3.985 |
| Bám người khác lúc người được chọn vắng mặt | 790/846 | như A | 613/846 | 0/846 |
| Khung nhầm người vẫn nằm trong clip được nhận | 1.573/2.134 | 1.181/2.134 | 600/849 | không có khung nhầm |
| Khung nhầm người đã bị chặn | 561/2.134 | 953/2.134 | 249/849 | không có khung nhầm |
| Clip đúng người được nhận | 9/19 ¹ | 8/19 ¹ | 24/38 | 43/61 |
| Clip đúng người bị từ chối | 10/19 ¹ | 11/19 ¹ | 14/38 | 18/61 |
| Đổi người (mức tối thiểu) | 29 | 29 | 32 | 0 |
| Mất dấu (không có tư thế dù thấy người) | 84/4.680 | như A | 179/4.680 | 692/4.680 |
| Thấy nhiều người nên không chọn ai | 1.473/4.680 | như A | 612/4.680 | 0/4.680 |
| Không phân định được | 153/4.680 | như A | 175/4.680 | 3/4.680 |
| Bắt lại được sau khi mất | 38/48 | như A | 19/33 | 3/3 |
| Mất rồi không có lại | 13 | như A | 10 | 27 |
| Bao phủ khung khớp nhãn | 5.526/5.526 | như A | 5.526/5.526 | 5.526/5.526 |
| Bao phủ phần chấm được | 2.970/4.680 | như A | 3.714/4.680 | 3.985/4.680 |
| Bao phủ đúng người, từ đầu đến cuối | 35 % | như A | 74 % | 85 % |
| Lệch góc gối so với video gốc, trung vị / P95 | 4,1° / 25,6° | 4,3° / 25,7° | 3,0° / 15,4° | 2,8° / 14,1° |
| Lệch vị trí hông, theo chiều cao người, trung vị / P95 | 0,013 / 0,073 | 0,013 / 0,083 | 0,007 / 0,026 | 0,007 / 0,023 |

- Bao phủ "có điều kiện" bằng bao phủ "từ đầu đến cuối" ở đây vì mọi nhãn đều có khung và mọi clip đều có kết quả.
- Bốn cột đếm góc trên số khung khác nhau. So trên **cùng các khung** mà cả A và D đều đúng (K5, 7.933 cặp): A 3,3°, D 2,6°.
- "Nguồn": cả bộ chỉ có **một** nhóm nguồn chung khi tính theo quy tắc chặt nhất, vì các cảnh dùng chung nhau. Mọi tỷ lệ mang dấu `few_sources`.
- Theo phép chấm chặt hơn (`match`, còn đòi đúng khớp), D đúng 1.905/4.680, A 423/4.680.

### Quay xa, một người (Lite, `p15`, 46 clip)

A bám đúng 850/2.408 khung và đưa số ở 6 clip; D 2.081/2.408 và 41 clip. C bằng D. Lợi ích ở đây đến từ việc cho model nhìn vùng nhỏ, không phải từ việc bám theo. Lệch góc gối của D lúc quay xa: trung vị 3,6°, P95 19,1°.

### D còn hỏng ở đâu

| Trường hợp (`confirm`, mỗi loại 4 clip) | Khung bám đúng | Clip được nhận |
|---|---:|---:|
| Người khác đứng chắn 1 giây (`p12`) | 34 % | 0/4 |
| Đi ngang ngay trước mặt (`p07`, `p08`) | 46 %, 55 % | 1/4, 1/4 |
| Hai người đi cắt nhau (`p09`) | 47 % | 1/4 |
| Ra khỏi hình rồi quay lại, vật che 1 giây (`s09`, `s11`, `s12` và cảnh `p15` của bộ này) | 57–70 % | 0/16 |

- Cả nhóm này là **bỏ cuộc**, không phải nhầm người: mất dấu quá 500 ms thì dừng hẳn, đúng luật. Muốn đo tiếp, người dùng phải chọn lại.
- **Người dùng chọn nhầm người thì D không biết.** 8/8 clip chọn nhầm vẫn được nhận, 642/720 khung trên người bị chọn nhầm. Prototype chỉ hứa bám theo người được chỉ.
- Chọn vào chỗ không có ai hoặc khung lệch xa: D không đưa số ở cả 12 clip.

### Con số 0 của D dựa vào màu áo

Phép đo **thăm dò**, chạy sau khi có kết quả trên, không nằm trong tiêu chí viết trước. D0 là D bỏ phép so áo, chạy trên đúng các clip đó với Lite. Từng clip: [`prompt16c-select-no-shirt.json`](prompt16c-select-no-shirt.json). Nó cho biết trường hợp xấu nhất khi áo không giúp phân biệt được, ví dụ đồng đội mặc cùng màu.

| Lite | A | D | D0, không so áo |
|---|---:|---:|---:|
| Nhầm người mà vẫn đưa số, `p15` (152 clip) | 49 | 0 | **26** |
| Nhầm người mà vẫn đưa số, `confirm` hai người (64) | 23 | 0 | **19** |
| Đúng người và được đưa số, `p15` / `confirm` | 4 / 9 ¹ | 129 / 43 | 119 / 36 |
| Mọi khung nằm trên người khác, `confirm` | 2.134/5.760 | 0/5.760 | 698/5.760 |

Theo luật đã viết, D0 sẽ bị **REJECT** (nhầm nhiều hơn B ở `confirm`: 19 so với 16). Vậy chọn người và bám vùng giúp **giữ** người đúng, còn phép so áo mới là thứ **chặn** người sai. Hai người mặc áo giống hệt nhau chưa được thử trực tiếp. Phải thử trước khi nghĩ tới việc đưa vào app.

## 10. Kiểm chứng độc lập

| Kiểm tra | Người làm | Kết quả |
|---|---|---|
| Đếm lại phiên bản 1 từ file gốc, không đọc bộ chấm | QA | 1.752 dòng: từng khung trùng; kết luận trùng |
| Vai trò từng khung, tính bằng cách không dùng khung người | QA | 30.259/30.323 khung trùng; D không lệch khung nào; 54 khung không so được |
| Nhãn sai lệch ngẫu nhiên 2, 5, 10 % | QA | K1–K4 không đổi kết quả |
| Nhãn lệch hẳn một phía | QA | bắt đầu đổi khi lệch 25 % bề ngang khung sang phải |
| Lời hứa của phiên bản 2 (tọa độ, nhân quả, mất dấu, hợp đồng, lỗi) | QA | hơn 1.000 ca, tìm ra bốn lỗi, gộp thành ba mã bên dưới |
| 53 lỗi cố ý trong mã | QA | 52 bị bắt; 1 lỗi không làm đổi hành vi |
| Không dùng tương lai, model thật | QA viết, Orchestrator chạy | 8/8 lượt: đổi mọi khung sau khung 45 thành nhiễu, đen hoặc clip khác thì khung 0–45 vẫn giống từng bit |
| Đếm lại phiên bản 2 từ file gốc, Lite và Full | QA | 1.752 dòng, 121.636 khung: 0 chữ khác, 0 clip khác về chấp nhận; kết luận trùng |
| Góc gối tính lại bằng công thức riêng (K5) | QA | A 3,7°, D 2,9° (Lite); 3,0° và 2,2° (Full): cùng kết luận. Lệch bản chấm vì phạm vi khung khác nhau |
| Bảo mật, ba lượt chỉ đọc | Security | các lỗi đã báo đều đóng; còn lại là giới hạn đã ghi ở [data-privacy](../../../../docs/agents/data-privacy.md) |

Lần chạy đầu của phép kiểm tương lai báo FAIL vì script chỉ tự tìm được 3 trong 4 clip; 6/6 lượt của nó đều độc lập. Lần thứ hai dùng bốn clip được chỉ tên trước.

**Lỗi tìm được ở phiên bản 2:**

| Mã | Mức | Lỗi | Trạng thái |
|---|---|---|---|
| P16-22 | thấp | Tọa độ dạng chữ hoặc đúng/sai, phiên bản `true` hoặc `1.0` vẫn được nhận | đã sửa; tư thế và đường bám của 32 lượt thử không đổi |
| P16-23 | cao | Áo một màu trắng, xám hoặc đen, không có nếp hay họa tiết: phép so áo không nhận ra chính người đó, D mất dấu ngay sau khung đầu | **còn mở**; hỏng về phía im lặng, không phải nhầm người. Áo thật có nếp gấp: chưa đo |
| P16-24 | cao | Khi chỉ thấy phần thân thì không có gì để so cỡ người; người to gấp ba, mặc áo giống, đứng đúng chỗ thì được bám theo | **còn mở**; phải sửa trước khi dùng cho việc gì |

Hai lỗi còn mở được giữ bằng test đánh dấu `xfail(strict)`: sửa xong mà quên bỏ dấu thì test báo đỏ. Không sửa trong 16C, vì sửa sau khi đã thấy kết quả thì phải chạy lại cả bộ.

## 11. Hiệu năng

Số đầy đủ, hai lượt: [`prompt16c-performance.json`](prompt16c-performance.json). AMD Ryzen 5 5500U, Docker trên WSL2, không GPU, CPython 3.14.11, mediapipe 1.4.0, av 19.1.0, numpy 2.5.5. Mỗi ô 1.800 khung (4 clip 1280×720, 5 lần), một clip khởi động không tính. **Đây là laptop, không phải điện thoại hay emulator.**

| Mili giây mỗi khung, lượt 2: trung vị / P90 / P95 | A Lite | D Lite | A Full | D Full |
|---|---:|---:|---:|---:|
| Giải mã | 1,3 / 2,2 / 2,4 | 1,3 / 2,2 / 2,4 | 1,3 / 2,2 / 2,4 | 1,3 / 2,1 / 2,3 |
| Chuẩn bị ảnh | 0,6 / 0,7 / 0,8 | 0,6 / 0,7 / 0,8 | 0,6 / 0,7 / 0,7 | 0,6 / 0,7 / 0,8 |
| Cắt vùng | không có | 0,1 / 0,2 / 0,3 | không có | 0,1 / 0,2 / 0,3 |
| Chạy model | 25,1 / 26,8 / 34,0 | 25,5 / 26,8 / 29,5 | 32,9 / 37,6 / 43,9 | 31,0 / 32,9 / 36,6 |
| So áo | không có | 1,5 / 1,9 / 2,0 | không có | 1,5 / 2,0 / 2,1 |
| Luật bám theo, đổi tọa độ | không có | 0,3 / 0,5 / 0,5 | không có | 0,3 / 0,5 / 0,5 |

| Mỗi clip 90 khung | A Lite | D Lite | A Full | D Full |
|---|---:|---:|---:|---:|
| Nạp model, trung vị | 174 ms | 173 ms | 236 ms | 234 ms |
| Khung chọn người (tối đa ba lần nhìn), trung vị / P95 | không có | 46 / 101 ms | không có | 51 / 118 ms |
| Góc và giai đoạn, trung vị | 8 ms | 21 ms | 8 ms | 21 ms |
| `subject_check`, trung vị | 2 ms | 8 ms | 2 ms | 7 ms |
| Cả clip, trung vị / P95 | 2,7 / 2,8 s | 2,8 / 3,1 s | 3,6 / 3,8 s | 3,4 / 3,7 s |
| RAM cao nhất | 390 MB | 372 MB | 421 MB | 416 MB |

- Phần thêm của D: khoảng **2 ms mỗi khung (7–8 %)**, cộng một khung đầu chậm hơn. Model chiếm khoảng 9/10 thời gian. Góc và giai đoạn của D lâu hơn A vì D có nhiều khung đo được hơn.
- C nạp hai model: 279 ms và 443 MB với Lite, 373 ms và 502 MB với Full.
- Đổi tọa độ một người (33 điểm): 0,07 ms. Đọc và kiểm nhãn của 18 mục: 7 ms; chấm: 176 ms, đo trên Windows, không liên quan tới video.
- Prototype không ghi file tạm. RAM là mức cao nhất của cả tiến trình, lấy số lớn hơn của hai lượt.
- Hai lượt chạy ngược thứ tự: trung vị theo khung lệch nhau dưới 1 ms, nạp model dưới 4 ms, cả clip dưới 3 %.
- Trong mốc K7, D bằng 0,94 lần A, vì D ngừng gọi model sau khi mất dấu. Bảng trên là số đúng để so khi D bám suốt.

**Rust: KEEP CURRENT STACK.** Theo [ADR-022](../../../../docs/DECISIONS.md#adr-022), chỉ xét Rust khi đo được nút thắt mà thư viện sẵn có không xử lý được. Phần do mình viết tốn khoảng 2 ms trong 28 ms; viết lại nó nhanh vô hạn cũng chỉ bớt 7 %. Thời gian nằm trong MediaPipe, vốn đã là mã native. Trên điện thoại thì **chưa đo**, và kết luận này chỉ nói về prototype trên laptop.
