# Pha và góc của ARTY trên cú sút thật (marker quang học)

31/12/2026 · SPEC-003 · engine `kick_leg_speed` · số đầy đủ: [prompt18-kicks.json](prompt18-kicks.json) · tiêu chí: [prompt18-kicks-criteria.json](prompt18-kicks-criteria.json)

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

**Đã thử sửa quy tắc 1 bằng ba cách trên 5 người này: không cách nào đạt 80 %** (cao nhất 71 % ở 30 và 69 % ở 60 hình/giây), nên engine giữ nguyên. Số liệu: [prompt18-backswing.json](prompt18-backswing.json).

Bảng trên là phép thử tìm nguyên nhân, không phải giá trị đề xuất. Chưa đo các thay đổi này làm tăng bao nhiêu lần báo nhầm ở động tác khác, và 6 người giữ lại đã dùng hết cho lần kiểm này.

## Trang này không nói lên điều gì

- **NOT EVALUATED:** hình thật và mô hình pose thật; thời điểm chạm bóng đo được; thân người. Vai được dựng theo tỉ lệ cơ thể, nên góc hông trong file số liệu không phải góc hông thật.
- **Lúc bắt đầu chạy đà:** quá ít bản ghi có đoạn này để đánh giá.
- **Người khác:** trẻ em, nữ và cầu thủ chuyên nghiệp không có trong dữ liệu.
- **P90** là P90 trong từng người, rồi lấy trung vị của nhóm. P90 trên 5–6 người gần như là số của một người, nên không được đưa ra.
- Đạt một mức ở đây không có nghĩa là pha đã được kiểm chứng, và không nói gì về trình độ.
