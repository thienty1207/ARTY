# SPEC-003 · Prompt 12: đúng đắn, hybrid trên máy, tối ưu native

Báo cáo của Prompt 12 (23/12/2026, UTC+7), nối tiếp [báo cáo Prompt 11](README.md). Số đo và kết luận của Prompt 11 giữ nguyên làm lịch sử.

| Mục | Nội dung |
|---|---|
| Phiên bản | Nhánh `main`, nền `c8ff106fb42f802e4b053ab59e526dad4da307c5` cộng thay đổi của Prompt 12; commit ghi trong [Handoff log](../../../docs/STATUS.md#handoff-log) |
| Phạm vi | SPEC-003: W8–W12 (từ audit), ADR-010 phương án C, libyuv thử nghiệm trong spike Android, đo lại hiệu năng và độ đúng |
| Môi trường | Windows 11 Pro, AMD Ryzen 5 5500U, RAM 15,3 GB. Python 3.14.11 trong image test ARTY (mediapipe 1.4.0, av 19.1.0, numpy 2.5.5, pydantic 2.14.4). Flutter 3.50.3. Android: emulator `Medium_Phone_API_37.0` (x86_64, 4 nhân, 2 GB RAM, chạy ẩn, tắt mạng) |
| Dữ liệu | Video tổng hợp và hai nguồn công khai có giấy phép ([fixtures](fixtures/README.md)). Không video cá nhân |
| Trạng thái SPEC | `IN_PROGRESS` |

## A. Sửa W8–W12 (trước khi tối ưu)

Cách làm: tái hiện trên `c8ff106` → viết test hỏng → sửa → chạy lại. Ngoài W8–W12, khi tái hiện phát hiện thêm hai lỗi (P12-01, P12-02) và cũng sửa.

| ID | Mức | Nguyên nhân gốc | Tái hiện | Trước sửa | Sau sửa | Hồi quy | Trạng thái |
|---|---|---|---|---|---|---|---|
| W8 | Cao | Python chỉ đọc một phần quy tắc v1 (không kiểu chặt, không nhất quán) và không so file thật với manifest | [before](logs/prompt12-w8-w12-before.txt): file 64×64 dài 60.400 ms được nhận cho manifest 28.428 byte, 12 s | [RED](logs/prompt12-w8-w12-red.txt) | [GREEN](logs/prompt12-w8-w12-green.txt) | 80 ca hợp đồng chạy cả Dart và Python | PASS |
| W9 | Cao | Thiếu điểm kiểm hủy giữa các bước motion, giữa hai clip và trước khi trả kết quả hoặc ghi file | before: hủy trong motion của clip mẫu vẫn trả 2 clip | RED | GREEN; Android: hủy ở 6 giai đoạn đều dừng ngay ([Android](logs/prompt12-android-green.json)) | Vòng đời, hủy 8 lần rồi chạy lại | PASS (bản Android gốc không có hook nên chỉ đọc mã, không chạy tái hiện) |
| W10 | Cao | Mốc chạm bóng mâu thuẫn chuyển động vẫn dùng để cắt giai đoạn | before: mốc 1200, 1350 đè lên `preparation` | RED | GREEN; `ClipMotion` tự kiểm thứ tự và không chồng lấn | Bất biến áp cho mọi kết quả trong suite | PASS |
| W11 | Vừa | Xét `no_person` trước `multiple_people` | before: 100% hai người → `no_person` | RED | GREEN: phân loại không timestamp → không người → nhiều người → thiếu coverage | Coverage gốc giữ nguyên | PASS |
| W12 | Vừa | Ngưỡng cho dư 500–1000 ms, không kiểm mốc cuối của frame cuối; clip lặp của benchmark dài hơn mức ghi | before: 60.001–60.500 ms được nhận; [Android gốc](logs/prompt12-android-baseline-red.txt) nhận 60.001, 60.027, 60.400 và clip phân mảnh 61.000 ms | RED, Android RED | GREEN cả Python và Android (đúng 60.000 ms được nhận) | Cỡ file 99.999.999 / 100.000.000 / 100.000.001 byte | PASS |
| P12-01 | Cao | FFmpeg và MediaExtractor đọc file bị cắt cụt một phần mà không báo lỗi, rồi trả clip ngắn hơn như bản đầy đủ | 80% file: Python 2/20 frame, Android 1 frame, đều "hợp lệ" | [RED](logs/prompt12-truncation-red.txt), Android RED | Từ chối `decode_failed` khi box `moov`/`mdat`/`moof` khai dài hơn file | File nguyên vẹn có byte thừa phía sau vẫn được nhận | PASS; giới hạn: `mdat` không ghi cỡ (size 0) bị cắt thì không phát hiện được |
| P12-02 | Vừa | Độ dài track của Android cộng cả đoạn trống đầu (edit list), FFmpeg thì không | Clip 59.999 ms lệch đầu 5 s: Android đọc 64.999 ms, spike gốc từ chối nhầm; kiểm file W8 sẽ báo `file_mismatch` nhầm | Android RED, test `late_first_frame` hỏng | Spike đo từ frame đầu; kiểm file chấp nhận thêm `start + duration` | [Đối chiếu Android/PyAV](logs/prompt12-android-pyav-facts.json) | PASS |

Phạm vi mỗi lỗi trên Android: spike đã áp cùng quy tắc W9, W12, P12-01, P12-02. W8, W10, W11 thuộc phần Python (spike chỉ trích xuất pose).

Lưu ý không sửa: bước kiểm video của app (SPEC-002, `DONE`) đọc cùng độ dài Android nên một clip có đoạn trống đầu dài có thể bị coi là quá 60 s. Đây là từ chối an toàn, không nhận sai, chưa gặp trên video thật; không mở lại SPEC-002.

### Checkpoint A6

| Kiểm tra | Kết quả |
|---|---|
| Unit test backend trong image test, `--network none` | 691 pass, 16 skip (script và workflow CI không nằm trong image) |
| Unit test trên host như job CI (không có thư viện worker) | 285 pass, 21 skip, 20 deselected |
| Ruff (lint, format, cả `scripts/`), Pyright strict | PASS |
| Flutter analyze / test | Không lỗi / 1337 pass, 1 skip. Lần chạy đầu 3 test "did not complete" khi chạy song song với analyze và emulator đang tắt; chạy riêng PASS cả suite |
| Android instrumentation | OK (8 tests): giới hạn 60 s, 100 MB, file lỗi, hủy 6 giai đoạn, timeout, model hỏng 4 kiểu, giải phóng |

## Fixtures

`cut_clip` chỉ lặp frame kết thúc trong mức yêu cầu và ghi thời lượng từng gói; `prepare_pose_fixtures.py` ghi số đọc lại và báo lỗi nếu clip lặp dài hơn yêu cầu. Số đo: [`benchmarks/prompt12-fixtures.json`](benchmarks/prompt12-fixtures.json).

| Clip | Prompt 11 (ms) | Prompt 12 (ms) | Frame |
|---|---:|---:|---:|
| `real_punt_loop_06s` | 6000 | 6000,0 | 180 |
| `real_punt_loop_12s` | 12032,3 | 11999,0 | 360 |
| `real_punt_loop_30s` | 30030,3 | 29997,0 | 900 |
| `real_punt_loop_60s` | 60027,3 | 59994,0 | 1800 |

Sáu clip không lặp trùng từng byte với bản Prompt 11 (cùng SHA-256). Video biên và file lỗi dùng chung cho Python và Android: `backend/tests/support/device_clips.py`.
