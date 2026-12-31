# Pha và góc của ARTY trên cú sút thật (marker quang học)

31/12/2026 · SPEC-003 · engine `kick_leg_speed` · số đầy đủ: [prompt18-kicks.json](prompt18-kicks.json) · tiêu chí: [prompt18-kicks-criteria.json](prompt18-kicks-criteria.json)

> **Đã sửa engine sau trang này:** `kick_leg_speed` phiên bản 2, xem [Lượt hai](#lượt-hai-engine-phiên-bản-2-p18-b3c). Các bảng trước mục đó là số của phiên bản 1.

## Cách làm

- **Dữ liệu:** 11 cầu thủ nam nghiệp dư, marker 250 Hz ([Zenodo 3732988](https://zenodo.org/records/3732988), CC BY 4.0). 5 người để dựng cách đo (15 cú sút, 75 động tác khác). 6 người giữ lại, chạy một lần (18 và 90).
- **Hình:** marker được chiếu qua camera ảo ở bên cạnh, chéo 45° và phía trước, 30 và 60 hình/giây, nhiễu giả định 0,01 thân người.
- **Mốc so sánh:** tính trong không gian ba chiều, không dùng code của engine. "Lúc sút" là lúc cổ chân nhanh nhất, **không phải lúc chạm bóng đo được**.
- **Tiêu chí:** viết trước khi đọc vị trí marker. Sau nhóm 5 người có bổ sung cách đo (mục `amendments`), không đổi mức nào. Các mức do agent chọn, chưa HLV nào xác nhận.

## Kết quả ở 6 người giữ lại (trong ngoặc: 5 người đầu)

Đánh dấu đúng lúc sút, cho biết chân thuận. Sai số là trung vị độ lớn, tính theo từng người rồi lấy trung vị của nhóm.

| Góc quay, hình/giây | Có pha vung chân (cần ≥ 80 %) | Đúng chân sút khi không cho biết chân (cần ≥ 95 %) | Sai số lúc gối gập nhất | Sai số lúc cổ chân chậm lại |
| --- | --- | --- | --- | --- |
| Bên cạnh, 30 | **44 %** (60 %) | 100 % (100 %) | 6 ms | 36 ms |
| Bên cạnh, 60 | **10 %** (21 %) | 100 % (100 %) | không đủ 5 người | 15 ms |
| Chéo, 30 | 94 % (96 %) | 100 % (100 %) | 19 ms | 50 ms, P90 237 ms: **không đạt** |
| Chéo, 60 | 93 % (93 %) | 100 % (100 %) | 18 ms | 31 ms |
| Phía trước, 30 | **26 %** (25 %) | **93 %** (92 %) | không đủ 5 người | **328 ms** |
| Phía trước, 60 | **46 %** (33 %) | **92 %** (98 %) | không đủ 5 người | **116 ms** |

- **Chân sút** không lần nào bị chọn sai ở nhiễu 0,01; phần còn thiếu là "không rõ".
- **Đánh dấu lệch, góc chéo:** muộn tới 3 hình vẫn ổn. Sớm 2 hình ở 30 hình/giây thì pha vung chân còn 22 %; ở 60 hình/giây, sớm 3 hình còn 68 %. Ở góc bên cạnh 60 hình/giây, hai dòng "đạt" khi sớm 3 và 5 hình là đạt rỗng: tỉ lệ ban đầu chỉ 10 % nên không thể giảm quá 10 điểm.
- **Clip không có cú sút, cho biết chân, góc bên cạnh:** engine vẫn báo pha sút ở 67–89 % lần chạy, 74–86 % lần đổi hướng 90°, 44–49 % lần quay 180°, 22–24 % lần nhảy. Mức cần là ≤ 10 %. Không cho biết chân thì còn 0–21 % tính trên mọi góc quay. **Engine không bảo vệ người đánh dấu nhầm clip.**
- **Góc gối trên hình so với trong không gian** (bốn mốc): bên cạnh lệch 2–5°. Góc chéo lệch 25° lúc gối gập nhất và 35° lúc sút. Phía trước lệch 51° và 35°. Chỉ góc bên cạnh đọc được như góc khớp ở cả bốn mốc.
- **Tốc độ:** mọi cú sút quay từ bên cạnh đạt mức 10, nên `min_peak_speed` giữ được cú sút. Nó không tách được cú sút: ở 60 hình/giây, 75–89 % lần chạy, đổi hướng và quay người cũng đạt 10. `max_walking_speed` 6 chỉ là giới hạn cho đi bộ: từ bên cạnh, mọi lần chạy và đổi hướng đều vượt 6.

## Điều cần xem lại trong engine (số của 5 người đầu, chưa sửa gì)

Quay từ bên cạnh, pha vung chân bị từ chối với lý do `no_backswing_observed`. Có **hai** quy tắc gây ra (bản đầu của trang này chỉ nêu quy tắc thứ nhất):

1. `_moves_while_bent` bỏ đỉnh gập gối nếu bàn chân đi quá 0,25 thân người khi góc gối còn trong 5°. Ở cú sút thật, lúc gối gập nhất cổ chân đã đạt khoảng 55 % tốc độ lớn nhất.
2. `top >= burst[0]` bỏ đỉnh nằm trong đoạn chân đi nhanh (từ 70 % tốc độ lớn nhất). Engine lấy hình cuối cùng còn trong 5°, lúc đó cổ chân đã đạt khoảng 77 %.

| Thử trên 5 người, góc bên cạnh | 30 hình/giây | 60 hình/giây |
| --- | --- | --- |
| Engine hiện tại | 60 % | 21 % |
| Tắt `same_place` (tắt luôn `_goes_back`) | 73 % | 65 % |
| `knee_tolerance_deg` 1 thay vì 5 | 85 % | 83 % |

**Đã thử sửa quy tắc 1 bằng ba cách trên 5 người này: không cách nào đạt 80 %** (cao nhất 71 % ở 30 và 69 % ở 60 hình/giây), nên lượt đó engine giữ nguyên. Số liệu: [prompt18-backswing.json](prompt18-backswing.json).

Bảng trên là phép thử tìm nguyên nhân, không phải giá trị đề xuất. Chưa đo các thay đổi này làm tăng bao nhiêu lần báo nhầm ở động tác khác, và 6 người giữ lại đã dùng hết cho lần kiểm này.

## Lượt hai: engine phiên bản 2 (P18-B3c)

Đỉnh vung chân giờ là **hình gối gập nhất**, không còn là hình cuối cùng trong 5°. Bàn chân đi khi gối còn gập chỉ bị tính nếu xảy ra hơn 100 ms trước đỉnh. Các mức do orchestrator chốt [trước khi chạy](prompt18-backswing-2-criteria.json); cách sửa được chọn trên 5 người. Sau đó chạy đúng một lần trên 6 người giữ lại. Đây là **lần xem thứ hai** trên 6 người này, nên không còn là phép kiểm độc lập hoàn toàn. Số đầy đủ: [prompt18-backswing-2.json](prompt18-backswing-2.json).

| Mức (đánh dấu đúng, cho biết chân, trừ khi ghi khác) | 5 người: bản 1 → bản 2 | 6 người: bản 1 → bản 2 | Bản 2 |
| --- | --- | --- | --- |
| L1. Có pha vung chân, bên cạnh, 30 / 60 hình/giây (≥ 80 %) | 53 / 18 % → 86 / 92 % | 43 / 8 % → 86 / 86 % | đạt / đạt |
| L2. Góc chéo, 30 / 60 (không thấp hơn) | 100 / 98 % → 100 / 98 % | 92 / 93 % → 92 / 93 % | đạt / đạt |
| L2. Phía trước, 30 / 60 (không thấp hơn) | 23 / 43 % → 25 / 43 % | 26 / 49 % → 31 / 54 % | đạt / đạt |
| L3. Sai số trung vị của đỉnh, góc lớn nhất (≤ 33 ms) | 26 → 31 ms | 28 → 31 ms | đạt / đạt |
| L4. Đỉnh lệch quá 100 ms, cả khi đánh dấu lệch 1–2 hình (≤ 5 %) | 0 → 0 % | 0 → 0 % | đạt / đạt |
| L5. Động tác khác bị gọi là cú sút, không cho biết chân (tăng ≤ 5 điểm) | +0 điểm | +1,4 điểm | đạt / đạt |

- **Hai hình gập gần bằng nhau** (lệch dưới 0,05°) được coi là bằng nhau. Bản đầu chỉ coi là bằng khi trùng tới 0,000001°, và chỉ việc làm tròn số trong file đã đổi được khung (test tính chất của engine Dart bắt được). Sau khi sửa, cả hai nhóm được tính lại bằng mã cuối: mọi mức vẫn đạt, sai số trung vị đổi không quá 1,2 ms. Với 6 người giữ lại đó là lần thứ ba, không lựa chọn nào dựa vào họ.
- **Cái giá, không đặt mức:** cho biết chân mà đánh dấu nhầm một lần chạy, đổi hướng, quay người hay nhảy thì engine đưa ra pha vung chân nhiều hơn, tới **+37 điểm** (6 người: +33) ở trường hợp tăng nhiều nhất. Tỉ lệ cao nhất là 73 % (6 người: 65 %). Dấu là lời của người dùng rằng bóng được sút ở đó. Engine không kiểm tra được điều này, nên app phải nói rõ.
- **Mức cũ cho mục trên (+5 điểm) do orchestrator bỏ** ngày 31/12/2026, trước khi chạy lượt này, vì lý do vừa nêu.
- **Hình được báo là đỉnh:** hình gập nhất có sai số 11,7 ms, hình cuối trong 5° là 14,5 ms (5 người, bên cạnh và chéo gộp lại). Chênh lệch nhỏ hơn một hình. Riêng góc chéo thì hình cuối tốt hơn (15–22 ms so với 24–27 ms). Trên 6 người không so hai cách này.
- **Góc chéo và phía trước báo đỉnh sớm** khoảng 24–31 ms, vì góc gối trên hình gập nhất trước góc gối trong không gian.
- **Phía trước vẫn thường không có pha vung chân** (thiếu ở 46–75 % trường hợp).
- **Ở góc bên cạnh, 30 hình/giây,** 3–6 % cú sút giờ nhận lý do "dấu mâu thuẫn với chuyển động" và mất pha theo đà, trước đây không có.

## Trang này không nói lên điều gì

- **NOT EVALUATED:** hình thật và mô hình pose thật; thời điểm chạm bóng đo được; thân người. Vai được dựng theo tỉ lệ cơ thể, nên góc hông trong file số liệu không phải góc hông thật.
- **Lúc bắt đầu chạy đà:** quá ít bản ghi có đoạn này để đánh giá.
- **Người khác:** trẻ em, nữ và cầu thủ chuyên nghiệp không có trong dữ liệu.
- **P90** là P90 trong từng người, rồi lấy trung vị của nhóm. P90 trên 5–6 người gần như là số của một người, nên không được đưa ra.
- Đạt một mức ở đây không có nghĩa là pha đã được kiểm chứng, và không nói gì về trình độ.
