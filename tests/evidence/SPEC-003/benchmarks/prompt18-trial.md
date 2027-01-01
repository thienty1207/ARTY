# Bản thử hai video: thời gian, bộ nhớ, kênh gọi

**Kết luận.** Trên emulator, đo một video mất khoảng **2 giây cho mỗi giây video** (30 hình/giây). Clip 60 giây mất 121 giây, **chưa đạt mức cơ bản 90 giây** của Prompt 14. Gần ba phần tư thời gian nằm trong mô hình pose. **KEEP CURRENT STACK**: phần ARTY tự viết bằng Dart chiếm khoảng 4 %.

31/12/2026 · mã app `fbef802`, bản profile · emulator Android 37, x86_64, 6 nhân, vẽ bằng phần mềm · mô hình Full, phép chọn phiên bản 3 · từng lượt: [prompt18-trial-emulator.json](prompt18-trial-emulator.json). **Emulator không nói gì về điện thoại ARM64; điện thoại thật: NOT RUN** (chưa có máy nối vào).

## Thời gian

Theo dõi chạy ở luồng nền như trong app. Clip dựng hình một người chạy, đi tới rồi đi lùi nên không có chỗ cắt.

| Clip | Mở file | Thấy người đầu tiên | Theo người và đo | Tính góc, giai đoạn |
|---|---:|---:|---:|---:|
| 5 s (150 khung) | 0,4 s | 0,9 s | 10,8 s | 0,02 s |
| 10 s (300) | 0,3 s | 0,9 s | 20,0 s | 0,04 s |
| 30 s (900) | 0,7 s | 1,2 s | 59,2 s | 0,15 s |
| 60 s (1.800) | 1,1 s | 1,7 s | 121,3 s | 0,37 s |

- **Vì sao chậm hơn Prompt 14** (77 đến 82 s cho 60 s): Prompt 14 nhìn cả khung một lần. Bản thử nhìn hai vùng mỗi khung để giữ đúng người. *(Đính chính 01/01/2027: không phải khung nào cũng hai vùng. Theo thời gian đã ghi, ba trên bốn khung chỉ có một vùng; khung thứ tư, cứ 125 ms, có thêm một vùng rộng để thấy người khác đi tới. Các con số trong bảng không đổi.)*
- **Bản Lite** không nhanh hơn rõ ở đây: 5 s mất 10,5 s, 10 s mất 20,6 s. Không đáng đổi.
- **Clip khác:** nhịp khung không đều (VFR), xoay 90°, HEVC 8-bit, hai người, một cú đá ngắn, người chạy xa đều chạy tới kết quả hoặc tới câu trả lời đúng "mất người".

## Một khung hình, 66 ms

| Khâu | ms | Phần |
|---|---:|---:|
| Mô hình pose nhìn các vùng (native) | 48,3 | 73 % |
| Chờ khung kế tiếp: giải mã, đổi màu (native) | 11,0 | 17 % |
| Lấy lưới màu phần thân (native) | 4,6 | 7 % |
| Phép theo người (Dart) | 2,2 | 3 % |

**Kênh gọi** nằm trong ba dòng native: 4 lượt mỗi khung, khoảng 37 KB số liệu, không có khung hình thô. Một lượt gọi rỗng mất trung bình 0,7 ms, tức khoảng **4 %** thời gian; tính theo lượt đóng phiên, vốn có thêm việc thật, thì tới 7 %. Mốc 5 % của [ADR-033](../../../../docs/DECISIONS.md#adr-033) nằm trong khoảng đó nên đã xem lại phương án viết bằng Kotlin: tiết kiệm nhiều nhất 7 %, đổi lấy bản thứ ba phải khớp với Python và Dart. Giữ phương án hiện nay.

## Bộ nhớ, CPU, hủy

- Bộ nhớ (RSS) trước khi đo khoảng 326 MB, **đỉnh 431 MB**, sau khi đóng về 328 MB. Clip 60 s để lại thêm khoảng 40 MB, các lượt sau trả lại dần. Đây là xu hướng, không phải bằng chứng không rò rỉ.
- CPU 1,5 đến 2 nhân. Nạp mô hình khoảng 0,4 s mỗi video.
- Từ lúc hủy tới lúc native đóng xong: **38 đến 72 ms** (12 lượt). Đo lại ngay sau đó không chậm hơn: 10,8 s so với 10,7 s.

## Hai việc sửa sau khi đo

1. **Mất người là báo ngay.** Clip lặp 60 giây mất người sau 3 giây từng chạy tới hết: 39,6 s. Nay dừng giải mã khi không còn lần chọn nào về sau: **9,8 s**. Danh sách khung vẫn đủ 1.800. QA so với cách giải mã hết trên 600 clip dựng: kết quả trùng nhau. Khác một chỗ: clip hỏng **sau** đoạn mất người nay báo là mất người, không báo là clip hỏng.
2. **Màn hình đo.** App vẽ lại khi tiến độ đổi: 12,6 s so với 10,7 s khi không có màn hình, luồng giao diện nghẽn lâu nhất 30 ms. Nếu có hình động chạy liên tục thì 37 s, chậm 3,5 lần, vì emulator vẽ bằng CPU. **Đừng thêm hình động vào màn hình đo** khi chưa đo trên điện thoại.

## Rust

**KEEP CURRENT STACK.** Bỏ hết phần Dart (theo người, tính góc) thì clip 60 giây chỉ nhanh hơn khoảng 4 %. Muốn nhanh hơn phải giảm số lần gọi mô hình hoặc dùng GPU của điện thoại, cả hai đều không liên quan tới Rust.

## Chạy lại

`uv run --no-project python tests/e2e/pose_trial_android.py --help`. Công cụ chỉ nhận emulator, từ chối điện thoại. Clip dựng hình lấy từ Synthlete ([Zenodo 25752537](https://zenodo.org/records/25752537), CC BY 4.0, nhân vật dựng bằng máy) và không nằm trong Git.
