# Hỏi lại bằng khung người đã hiện (P17-24)

**Kết luận.** Khi mô hình pose báo thừa một thân người quanh người được chọn, app hỏi lại một lần bằng khung của người đã hiện, thay vì bắt người dùng chọn lại. Cách này cứu được 44 trên 48 lần từ chối ở clip một người và không lần nào bắt sang người khác. P17-24 vì vậy **nhẹ đi, chưa hết**.

31/12/2026 · mô hình Full, phép chọn phiên bản 3, chạy trên máy tính trong container không mạng, không phải điện thoại. Tiêu chí viết trước mỗi lần chạy, nằm cùng số liệu trong [prompt18-box.json](prompt18-box.json).

## Vì sao phải thử

Trên emulator, clip dựng hình chỉ có một người chạy vẫn dừng ở khung đầu với lý do "có hơn một người ở đó". Màn hình đã hiện đúng người, người dùng đã xác nhận, nhưng app chỉ chuyển cho engine **điểm giữa** khung người. Engine nhìn quanh điểm đó ở ba cỡ; một cỡ có thân thừa là đủ để từ chối.

## Hai câu hỏi

| | Dùng khung thay cho điểm | Điểm trước, bị từ chối mới dùng khung |
|---|---|---|
| Clip | 60 clip dựng hình, 460 lúc có đúng một người | 56 góc quay phòng thí nghiệm chưa xem, 413 lúc |
| Bị từ chối | điểm 27, khung 6 | điểm 48; khung mở được 44, còn 4 |
| Theo hết clip (57 clip) | mất người: điểm 1, **khung 4** | giữ như điểm |
| Kết luận theo tiêu chí | **không dùng**: mất người nhiều hơn | **dùng** |

**Có hại không?** Chọn từng người ở 4 lúc trên cả 450 clip ghép đã đăng ký, 1.083 lượt. Điểm từ chối 58 lượt vì "hơn một người", khung mở được 28, trong đó 6 lượt có người khác trong hình. **0 lượt bắt sang người khác**; thân theo được trùng ít nhất 0,522 với khung đã chọn.

## Giới hạn

- 0 trên 28 chỉ cho biết tỉ lệ sai dưới khoảng 11 % (mức tin cậy 95 %).
- Không lượt nào bắt đầu bằng điểm rơi gần người khác hơn. Có 5 trên 1.390 lượt mà thân đo được trùng dưới 0,5 với khung, đều ở lúc hình chỉ có một người.
- Clip dựng hình và clip ghép. Video thật nhiều người: **NOT EVALUATED**.
- Chỉ giúp ở lúc bắt đầu. Khi đang theo mà gặp thân thừa, engine vẫn dừng như trước.

## Trong app

`frontend/lib/features/person_selection/data/following.dart`: chỉ khi lý do là `more_than_one_there` ở đúng lúc người dùng chọn; hỏi lại một lần rồi theo từ đầu clip. Sáu test trong `clip_measurer_test.dart`, một test trọn luồng trong `trial_flow_test.dart`. Clip `rendered_run_b` trước đây dừng ở khung đầu, nay đo xong trên emulator.
