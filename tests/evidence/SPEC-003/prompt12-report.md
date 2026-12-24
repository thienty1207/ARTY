# SPEC-003 · Prompt 12: đúng đắn, hybrid trên máy, tối ưu native

Báo cáo của Prompt 12 (23–24/12/2026, UTC+7), nối tiếp [báo cáo Prompt 11](README.md). Số đo và kết luận của Prompt 11 giữ nguyên làm lịch sử.

> **Có đính chính** (Prompt 13): [cuối báo cáo](#prompt13-errata).

| Mục | Nội dung |
|---|---|
| Phiên bản | Nhánh `main`, nền `c8ff106fb42f802e4b053ab59e526dad4da307c5` cộng thay đổi của Prompt 12; commit ghi trong [Handoff log](../../../docs/STATUS.md#handoff-log) |
| Phạm vi | SPEC-003: W8–W12 (từ audit), ADR-010 phương án C, libyuv thử nghiệm trong spike Android, đo lại hiệu năng và độ đúng |
| Môi trường | Windows 11 Pro, AMD Ryzen 5 5500U, RAM 15,3 GB. Python 3.14.11 trong image test ARTY (mediapipe 1.4.0, av 19.1.0, numpy 2.5.5, pydantic 2.14.4). Flutter 3.50.3. Android: emulator `Medium_Phone_API_37.0` (x86_64; cấu hình AVD 6 nhân, `hw.ramSize=2048`, máy khách thấy 3,8 GiB; chạy ẩn, tắt mạng; Prompt 11 ghi 4 nhân, 2 GB) |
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

Ba lỗi phát hiện thêm khi làm phần B, cũng đã sửa:

| ID | Mức | Lỗi | Sửa | Kiểm tra |
|---|---|---|---|---|
| P12-03 | Thấp | Vòng đổi màu Kotlin dùng hệ số BT.601 cho video BT.709 full-range | Dùng hệ số BT.709 full (403, 48, 120, 475) | `PixelConversionTest` so cả 4 ma trận với công thức; phát hiện khi đọc mã, không có test đỏ riêng. Clip thử đều BT.601 limited nên số đo cũ không đổi |
| P12-04 | Vừa | Python nhận video đổi kích thước hình giữa chừng (PyAV giải mã 320×240 rồi 160×120 không báo lỗi) | Từ chối `unsupported_size_change` ở cả Python và spike | [RED](logs/prompt12-aspect-size-red.txt) → [GREEN](logs/prompt12-aspect-size-green.txt), Android `bad_unsupported_size_change__half` |
| P12-05 | Vừa | Pixel không vuông chỉ khai một chỗ vẫn lọt: Python bỏ qua hộp `pasp`; Android chỉ đọc `pasp`, bỏ qua VUI trong SPS | Python kiểm cả hai; spike đọc thêm SPS H.264/HEVC bằng `media3-container` | RED → GREEN; Android `bad_unsupported_pixel_aspect__pasp` và `__vui`. Đóng giới hạn "chưa từ chối pixel không vuông" của Prompt 11 |

## B. libyuv trong spike Android ([ADR-028](../../../docs/DECISIONS.md#adr-028))

- Mã nguồn chính thức, commit `1e2e3a35993609da1d89ac170b907719d555f4b3` (LIBYUV_VERSION 1974, BSD-3-Clause + PATENTS), tải bằng `scripts/prepare_libyuv.py` vào `third_party/` (Git bỏ qua) và kiểm SHA-256 `d19aa17e…` trên các file build đọc; đã đối chiếu độc lập với một bản clone khác. Không commit mã bên thứ ba hay binary.
- Build NDK 28.2, CMake 3.22.1, `-O3 -DNDEBUG -DLIBYUV_UNLIMITED_DATA`, liên kết tĩnh vào `arty_yuv.so`; chỉ có trong `:pose_spike` (`-Party.poseSpike=true`).
- Kotlin tham chiếu và libyuv chung interface `FrameConverter`; chọn bằng tham số `converter`. libyuv chuyển thẳng từ buffer của codec khi không xoay; khi xoay thì xoay I420 rồi đổi màu. Trường hợp libyuv không làm được (crop lẻ, ảnh lẻ cỡ có xoay, bố cục chroma tổng quát khi xoay) dùng Kotlin và được đếm (`converter_fallback_frames`).
- Trên emulator, mọi clip giải mã thật đều chạy bằng libyuv (`converter_used=libyuv`, 0 khung fallback), bộ giải mã `c2.goldfish.h264.decoder` trả lớp I420, `libyuv` báo CPU `ssse3 avx2`. Đường NEON trên điện thoại ARM chưa đo.
- Vòng đời (B4): bitmap và buffer làm việc dùng lại cho cả clip; không giữ khung thô. Lỗi khi đổi màu vẫn đóng `Image` và trả buffer; lỗi giải mã, model, timeout, hủy, đổi kích thước hình đều giải phóng (có test). Nhánh `configure`/`start` của bộ giải mã thất bại có giải phóng trong mã nhưng **chưa có test kích hoạt**.

## C. Độ đúng

### Đổi màu

Ngưỡng đặt trước lần chạy đầu: so công thức BT.601/709 số thực, trung bình ≤ 1,0 và lớn nhất ≤ 3; giữa hai bộ đổi màu lớn nhất ≤ 4. Số đo: [prompt12-pixel-conversion.json](benchmarks/prompt12-pixel-conversion.json).

| So sánh | Phạm vi | Trung bình lệch | Lớn nhất |
|---|---|---:|---:|
| Kotlin ↔ công thức | 1.536 ca tổng hợp (4 bố cục chroma, crop, 4 ma trận, 4 góc xoay; 848 ca lẻ do Kotlin xử lý) | 0,10–0,14 | ≤ 0,94 |
| libyuv ↔ công thức | cùng bộ (ca do libyuv làm) | 0,15–0,17 | ≤ 1,42 |
| Kotlin ↔ libyuv | cùng bộ | — | 1 |
| Kotlin ↔ libyuv | 3 clip thật (97 + 97 + 65 khung), mọi điểm ảnh | ≤ 0,024 | 1 |
| Mỗi bộ ↔ công thức | 3 clip thật, mỗi điểm thứ 13 | ≈ 0,25 | < 0,7 |

Số điểm ảnh đã so: 3,5 triệu (Kotlin) và 1,5 triệu (libyuv, giữa hai bộ) ở ca tổng hợp; 89 triệu mỗi clip thật giữa hai bộ. Tỷ lệ điểm lệch quá 2 mức: 0% ở mọi phép so; không có lỗi đổi kênh, crop hay góc xoay (0 ca hỏng trong 1.536). Ca tổng hợp dùng vạch màu (trắng, vàng, lục lam, lá, hồng, đỏ, dương, đen, xám) và nhiễu, kích thước 64×48, 65×47, 48×64, 2×2.

Đối chiếu với FFmpeg trên khung 0 và 48 đã dump từ máy (`app.tools.frame_parity`, 6 khung 1280×720):

- Mặt phẳng Y, U, V **trùng từng byte** với FFmpeg ở cả 6 khung (giải mã H.264 chính xác từng bit).
- Kotlin và libyuv lệch công thức tối đa 1 mức.
- RGB của PyAV/swscale (đầu vào của bản tham chiếu Python) tối hơn công thức đồng đều khoảng 1,0 (R), 1,5 (G), 1,0 (B), tối đa 3 mức; `interpolation=POINT` cho cùng kết quả. Vì vậy Android và Python lệch nhau 1–1,5 mức ngay từ đầu vào model.

### Pose: Python, Android Kotlin, Android libyuv

Cùng 5 clip có giấy phép, cùng file model (SHA-256), `num_poses=2`, VIDEO mode, ngưỡng và phiên bản MediaPipe 1.4.0; engine chuyển động Python tính cho cả ba (Android chỉ trích pose). Đủ 30 cặp: [prompt12-pose-parity.json](benchmarks/prompt12-pose-parity.json) (`app.tools.pose_parity`).

- PTS gốc và PTS tương đối, kích thước dựng thẳng, góc xoay, trạng thái từng khung (một người/nhiều người): **trùng 30/30 cặp**.
- MediaPipe trên emulator tất định: chạy lại ở tiến trình khác cho đúng từng số landmark (libyuv lần 1 ↔ lần 3, và Kotlin sau refactor ↔ Kotlin Phase A, 10/10 file).
- Độ lệch khớp (12 khớp thân) trung vị 0,001–0,012 chiều dài thân giữa mọi cặp. p95 theo clip: tối đa 0,05 (Kotlin ↔ libyuv), 0,41 (Python ↔ Android).
- Góc từng khung, p95 theo clip và khớp: tối đa 7° (Kotlin ↔ libyuv), 13° (Python ↔ Android).
- **Giá trị theo giai đoạn** (số sẽ hiện cho người dùng): phần lớn lệch dưới vài độ, nhưng tối đa 53° (Kotlin ↔ libyuv, Lite, clip xoay) và 77° (Python ↔ Android, Full, VFR; một giá trị khuỷu tay đo được ở một bên mà bên kia không).
- Mốc giai đoạn lệch tối đa 367 ms (Kotlin ↔ libyuv), 700 ms (Python ↔ Android). Clip thử không có mốc chạm bóng do người dùng đánh dấu, nên `contact` là `unknown` ở cả ba.
- **Nhưng từng khung không ổn định.** Kotlin ↔ libyuv (đầu vào chỉ lệch ≤ 1 mức) vẫn có: góc lệch tới 60,9° ở một khung (lite, VFR), landmark lệch tới 0,87 chiều dài thân, mốc kết thúc follow-through đổi 367 ms (lite, rotated), một pha quan sát được ở một bên mà bên kia không. Python ↔ Android: góc lệch tới 137° ở một khung (khuỷu tay), mốc bắt đầu approach lệch tới 700 ms, một giá trị đo được ở bên này nhưng unknown ở bên kia. Visibility ở các khung đó vẫn cao (0,6–1,0), tức visibility không báo được sự bất ổn.
- Kết luận: parity tuyệt đối giữa hai nền tảng không đạt được với model này; so sánh phải theo thống kê, và **chưa được hiện số góc/giai đoạn cho người dùng khi chưa có quy tắc độ bất định** (điều kiện 5 của ADR-010).

### Vì sao Lite và Full lệch ~23° ở gối phải (real_punt)

Số theo từng khung: [prompt12-lite-full-frames.txt](logs/prompt12-lite-full-frames.txt).

- Pha swing chỉ dài 1–2 bước khung: Lite `[2433, 2500]` ms (3 khung, khung 2500 ms có visibility gối 0,48 < 0,5 nên bỏ), Full `[2433, 2467]` ms. Cả hai model thực ra dùng **đúng 2 khung giống nhau** (2433, 2467 ms); "trung vị" của 2 mẫu là trung bình.
- Hai model lệch nhau 11° ở khung 2433 và 35° ở khung 2467, đúng lúc chân đá nhanh nhất và nhòe (Lite 83,8° → 131,6°; Full 94,6° → 166,9°). Kotlin, libyuv và Python cho khác biệt cùng chiều (trung vị lệch 23°, 32°, 23°), nên đó là khác biệt của model, không phải của pipeline hay mốc giai đoạn.
- Đã xét thêm: `presence` của cả hai ở khung 2433 và 2467 đều ≈ 1,0 nên không giải thích được (visibility gối 0,67–0,99); engine không làm mượt, chỉ lấy trung vị khung dùng được; cả hai đọc cùng khung, cùng thời điểm; chỉ có một góc máy nên chưa tách được ảnh hưởng của góc nhìn hay che khuất.
- Quỹ đạo gối của cả hai dao động phi vật lý quanh lúc chạm (Full: 166,9° rồi 97,2° sau 33 ms), nên không kết luận model nào đúng; chưa có nhãn tham chiếu.
- `coverage 2/2` **không** đồng nghĩa đáng tin. Đề xuất (thử nghiệm, chưa được HLV duyệt, chưa đổi code): giá trị theo giai đoạn cần ≥ 3 khung dùng được, thiếu thì `unknown`/`too_few_frames`; quay ≥ 60 fps cho động tác nhanh. Không chọn model mặc định theo tốc độ, không chỉnh ngưỡng cho khớp.

### HEVC 10-bit và pixel không vuông

- Fixture `real_punt_hevc10` là HEVC Main 10 `yuv420p10le` (SDR, không có metadata HDR). Python/FFmpeg giải mã được; spike trên emulator trả `decode_failed`, không crash, không sinh pose từ khung sai màu, không tự tải lên. Bộ đổi màu từ chối BT.2020 bằng `unsupported_pixel_format`. Video HDR của iPhone chưa thử được.
- Bộ giải mã được chọn là `c2.goldfish.hevc.decoder` (profile Main10 = 2 trong luồng). Cả bộ này và `c2.android.hevc.decoder` chỉ khai profile Main và MainStill, không khai Main10, nên không bộ nào của emulator đọc được; `configure` vẫn nhận và lỗi chỉ hiện ở header. Cải tiến chưa làm: kiểm khả năng của bộ giải mã trước và trả `decode_unsupported`. Lỗi chạy: `failed to call decoder function for header` → `UNKNOWN_ERROR` → `decode_failed`; không có metadata HDR (color-standard và transfer = 0). [Bằng chứng](logs/prompt12-codec-audit.txt).
- Pixel không vuông: Python và Android cùng từ chối `unsupported_pixel_aspect` (dù khai ở `pasp` hay SPS), không kéo giãn rồi đo.

## D. Hiệu năng (emulator x86_64, không phải điện thoại)

Cách đo: `scripts/spike_bench.py` với APK **release** (không debuggable). Mỗi bộ đổi màu chạy 3 tiến trình, đảo thứ tự mỗi vòng; mỗi tiến trình có một lượt đầu riêng (cold), rồi mỗi clip một lần cho mỗi model, rồi cặp 12 s + 3,2 s. `total_ms` tính từ lúc mở file đến khung cuối, gồm nạp model; tiền xử lý gồm cả lấy mặt phẳng ảnh và trả buffer cho bộ giải mã. Tổng cũng gồm việc bài đo lấy mẫu bộ nhớ mỗi 30 khung (`Debug.getMemoryInfo`), áp dụng như nhau cho hai bộ. Mọi lượt đúng kết quả mong đợi, đúng bộ đổi màu, không khung fallback, pose giống hệt giữa các lượt. Số đo: [prompt12-android-release.json](benchmarks/prompt12-android-release.json) ([CSV](benchmarks/prompt12-android-release.csv)).

Máy ngủ lúc 03:05 (gập nắp hoặc nút nguồn) khi còn thiếu một tiến trình libyuv; tiến trình đó chạy lại lúc 07:49 cùng APK. Lượt đo debug đầu tiên bị bỏ vì vòng Kotlin gọi getter ở mỗi điểm ảnh, làm bản tham chiếu chậm hơn khoảng 30% so với đúng; đã sửa rồi đo lại toàn bộ.

### Tổng thời gian, Lite

| Clip | Kotlin, giây (min–max) | libyuv, giây (min–max) | Tiết kiệm | Nhanh hơn | Speedup |
|---|---:|---:|---:|---:|---:|
| 3,2 s (97 khung) | 5,9 (5,9–6,1) | 4,5 (4,5–4,5) | 1,4 s | 23,4% | 1,30× |
| 12 s (360) | 21,2 (20,9–21,2) | 15,6 (14,9–15,8) | 5,6 s | 26,3% | 1,36× |
| 30 s (900) | 52,6 (52,5–52,7) | 38,3 (38,2–39,2) | 14,2 s | 27,1% | 1,37× |
| 60 s (1800) | 105,8 (104,8–106,3) | 77,1 (76,7–77,6) | 28,6 s | 27,1% | 1,37× |
| VFR 3,2 s (65) | 4,3 (4,2–4,4) | 3,2 (3,1–3,3) | 1,1 s | 24,9% | 1,33× |
| xoay 90° (97) | 6,2 (5,9–6,4) | 4,5 (4,5–4,5) | 1,7 s | 26,8% | 1,37× |
| hai người (18) | 2,0 (2,0–2,0) | 1,3 (1,2–1,4) | 0,6 s | 32,6% | 1,48× |
| không người (90) | 3,9 (3,9–3,9) | 2,4 (2,4–2,5) | 1,4 s | 37,0% | 1,59× |

### Tổng thời gian, Full

| Clip | Kotlin, giây (min–max) | libyuv, giây (min–max) | Tiết kiệm | Nhanh hơn | Speedup |
|---|---:|---:|---:|---:|---:|
| 3,2 s (97 khung) | 6,4 (6,2–6,4) | 4,8 (4,6–5,0) | 1,6 s | 24,8% | 1,33× |
| 12 s (360) | 22,3 (21,8–22,6) | 16,6 (16,5–17,2) | 5,7 s | 25,5% | 1,34× |
| 30 s (900) | 55,3 (54,8–55,4) | 41,2 (40,4–41,2) | 14,2 s | 25,6% | 1,34× |
| 60 s (1800) | 110,7 (110,0–110,8) | 82,6 (81,0–82,9) | 28,0 s | 25,3% | 1,34× |
| VFR 3,2 s (65) | 4,4 (4,4–4,5) | 3,4 (3,4–3,7) | 1,0 s | 23,6% | 1,31× |
| xoay 90° (97) | 6,4 (6,2–6,4) | 4,8 (4,7–5,0) | 1,5 s | 24,2% | 1,32× |
| hai người (18) | 2,1 (2,0–2,1) | 1,5 (1,3–1,5) | 0,6 s | 27,0% | 1,37× |
| không người (90) | 3,9 (3,8–4,0) | 2,4 (2,3–2,6) | 1,4 s | 36,6% | 1,58× |

HEVC 10-bit: cả hai từ chối `decode_failed` sau khoảng 0,6 s.

### Mục tiêu thử nghiệm (đặt trước khi đo, Lite, không phải SLA)

| Clip | Mục tiêu / mở rộng | Kotlin | libyuv | Đạt mục tiêu | Đạt mở rộng |
|---|---|---:|---:|---|---|
| 3,2 s | ≤ 5 / ≤ 3 s | 5,9 s | 4,5 s | libyuv | không |
| 12 s | ≤ 18 / ≤ 12 s | 21,2 s | 15,6 s | libyuv | không |
| 30 s | ≤ 45 / ≤ 30 s | 52,6 s | 38,3 s | libyuv | không |
| 60 s | ≤ 90 / ≤ 60 s | 105,8 s | 77,1 s | libyuv | không |

Lịch sử Prompt 11 (APK debug, mã cũ: 12 s 23,1 s; 60 s 115,6 s) không so trực tiếp; mốc trước/sau là cột Kotlin và libyuv cùng lượt đo.

### Từng bước, Lite (ms, trung vị)

| Bước | 3,2 s Kotlin | 3,2 s libyuv | 60 s Kotlin | 60 s libyuv |
|---|---:|---:|---:|---:|
| mở file | 180 | 159 | 178 | 158 |
| nạp model | 155 | 147 | 162 | 155 |
| chờ giải mã | 1 141 | 1 125 | 21 758 | 21 233 |
| copy buffer | 34 | 0 | 842 | 0 |
| xoay | 0 | 0 | 0 | 0 |
| đổi màu YUV→RGB | 1 417 | 72 | 26 194 | 1 558 |
| ghi Bitmap | 69 | 0 | 1 290 | 0 |
| tiền xử lý (gồm 4 dòng trên, lấy mặt phẳng, trả buffer) | 1 653 | 195 | 30 498 | 3 919 |
| MediaPipe inference | 2 694 | 2 701 | 50 848 | 49 493 |
| chuyển landmark | 6 | 6 | 102 | 99 |
| tạo JSON | 6 | 6 | 125 | 123 |
| tổng (mở → khung cuối) | 5 932 | 4 546 | 105 755 | 77 124 |
| số khung giải mã / phân tích | 97 / 97 | 97 / 97 | 1 800 / 1 800 | 1 800 / 1 800 |
| inference khung đầu | 49 | 55 | 49 | 48 |
| inference khi đã ổn định, trung vị / p95 mỗi khung | 29 / 35 | 28 / 36 | 29 / 37 | 27 / 36 |

libyuv đổi màu thẳng từ buffer của codec vào Bitmap nên không có bước copy và ghi Bitmap. Riêng phần copy + đổi màu + ghi Bitmap của clip 60 s giảm từ 28,3 s xuống 1,6 s (khoảng 18×).

Clip 60 s, chênh lệch từng bước (ms; Δ = libyuv − Kotlin; cải thiện = (Kotlin − libyuv)/Kotlin; speedup = Kotlin/libyuv):

| Bước | Lite: Δ | Lite: cải thiện | Lite: speedup | Full: Kotlin → libyuv | Full: Δ | Full: cải thiện | Full: speedup |
|---|---:|---:|---:|---:|---:|---:|---:|
| mở file | −20 | 11% | 1,13× | 158 → 181 | +23 | −14% | 0,87× |
| nạp model | −8 | 5% | 1,05× | 184 → 182 | −2 | 1% | 1,01× |
| chờ giải mã | −525 | 2% | 1,02× | 21 836 → 21 404 | −432 | 2% | 1,02× |
| copy buffer | −842 | 100% | – | 688 → 0 | −688 | 100% | – |
| xoay | 0 | – | – | 0 → 0 | 0 | – | – |
| đổi màu | −24 636 | 94% | **16,8×** | 26 207 → 1 540 | −24 667 | 94% | **17,0×** |
| ghi Bitmap | −1 290 | 100% | – | 1 313 → 0 | −1 313 | 100% | – |
| tiền xử lý (gộp) | −26 579 | 87% | 7,8× | 30 404 → 3 703 | −26 701 | 88% | 8,2× |
| inference | −1 355 | 3% | 1,03× | 55 720 → 54 744 | −976 | 2% | 1,02× |
| chuyển landmark | −3 | 3% | 1,03× | 100 → 97 | −4 | 4% | 1,04× |
| tạo JSON | −2 | 2% | 1,02× | 109 → 126 | +17 | −15% | 0,87× |
| **tổng (end-to-end)** | **−28 631** | **27%** | **1,37×** | **110 655 → 82 632** | **−28 022** | **25%** | **1,34×** |
| PSS đỉnh, MiB (Lite 132 → 127) | −4 | 3% | – | 143 → 138 | −5 | 3% | – |

Mở file và tạo JSON dao động vài chục ms giữa các lượt, không phải do bộ đổi màu. Tạo `MPImage` nằm trong thời gian inference, tạo đối tượng kết quả nằm trong bước chuyển landmark. Engine chuyển động không chạy trên Android (chỉ Python), nên không có cột đó. Clip 60 s không cần xoay. Ở `real_punt_rotated` (Lite), libyuv xoay 102 ms rồi đổi màu 68 ms; Kotlin xoay ngay trong vòng đổi màu (1463 ms).

### Lần đầu trong tiến trình và hai clip liên tiếp

| Lượt | Model | Kotlin, giây (min–max, n) | libyuv, giây (min–max, n) |
|---|---|---:|---:|
| lần đầu (clip 3,2 s) | lite | 6,5 (6,4–7,6, 3) | 5,3 (4,9–5,7, 3) |
| lần đầu (clip 3,2 s) | full | 6,4 (6,4–6,6, 3) | 5,0 (4,9–5,2, 3) |
| 12 s rồi 3,2 s | lite | 27,5 (27,4–27,7, 3) | 20,2 (20,0–20,3, 3) |
| 12 s rồi 3,2 s | full | 28,9 (28,7–29,1, 3) | 21,7 (21,4–22,0, 3) |

### Bộ nhớ (đỉnh, lấy mẫu trong tiến trình)

| Lượt | Model | PSS MiB (Kotlin / libyuv) | Native heap MiB | Java heap MiB | GC (lần, ms) |
|---|---|---:|---:|---:|---:|
| 3,2 s | lite | 117 / 112 | 77 / 77 | 14 / 9 | 3, 46 / 4, 63 |
| 3,2 s | full | 128 / 123 | 85 / 85 | 18 / 13 | 4, 60 / 4, 63 |
| 60 s | lite | 132 / 127 | 77 / 77 | 27 / 21 | 12, 350 / 16, 500 |
| 60 s | full | 143 / 138 | 85 / 85 | 30 / 24 | 12, 340 / 14, 463 |
| 12 s trong cặp | lite | 126 / 122 | 86 / 86 | 16 / 11 | 5, 97 / 7, 153 |
| 12 s trong cặp | full | 132 / 127 | 85 / 85 | 20 / 15 | 6, 119 / 6, 125 |

libyuv giảm khoảng 5 MiB PSS và 6 MiB Java heap. Số lần GC nhiều hơn một chút (heap đỉnh thấp hơn), vẫn dưới 1% thời gian.

Bản debug (cùng ma trận, mã đã sửa) cho cùng kết luận: 60 s Lite 111,4 → 78,2 s (−29,8%): [prompt12-android-debug.json](benchmarks/prompt12-android-debug.json).

Đã thử nạp hết buffer đầu vào cho bộ giải mã mỗi vòng để nó giải mã trước trong lúc chạy model: thời gian chờ giải mã không giảm (một lượt mỗi bộ, [số đo](benchmarks/prompt12-decode-feeding-probe.json)), pose giống hệt; bỏ thay đổi.

### Bản tham chiếu Python (Docker, `--network none`)

`app.tools.pose_spike --repeat 2`, ba tiến trình cho mỗi clip và model; "lạnh" là lượt đầu trong tiến trình (nạp model khoảng 1,9 s), "ấm" là lượt thứ hai (khoảng 0,2 s). Không lượt nào lỗi. Chạy trên CPU máy tính (Docker dùng nhiều nhân hơn emulator), nên không so trực tiếp với bảng Android. Số đo: [prompt12-python.json](benchmarks/prompt12-python.json) ([CSV](benchmarks/prompt12-python.csv)).

| Clip | Lite ấm (lạnh), giây | Full ấm (lạnh), giây |
|---|---:|---:|
| 3,2 s | 3,2 (5,1) | 3,8 (5,7) |
| 12 s | 11,5 (13,4) | 13,4 (15,6) |
| 30 s | 27,7 (30,5) | 32,9 (36,0) |
| 60 s | 55,5 (59,2) | 66,4 (69,7) |
| VFR 3,2 s | 2,2 (4,1) | 2,7 (4,6) |
| xoay 90° | 3,7 (5,6) | 4,4 (6,2) |
| hai người | 0,9 (2,7) | 1,1 (3,0) |
| không người | 1,6 (3,5) | 1,7 (3,6) |
| HEVC 10-bit (Python đọc được) | 3,5 (5,4) | 4,1 (6,0) |
| 12 s rồi 3,2 s | 14,3 (16,5) | 17,0 (19,3) |

Clip 60 s, Lite, ấm: inference 48,4 s; giải mã 6,0 s (trong đó đổi màu và xoay 1,0 s); chuyển landmark 0,4 s; engine chuyển động (góc và giai đoạn) 0,4 s. Đỉnh RSS khoảng 310 MiB (cả tiến trình Python).

### Phân tích và kết luận

Clip 60 s, Lite, libyuv (77,1 s): inference của MediaPipe 49,5 s (64%), chờ giải mã 21,2 s (28%), tiền xử lý 3,9 s (5%, trong đó đổi màu 1,6 s), phần mã ARTY (chuyển landmark, JSON) 0,2 s (0,3%), còn lại là vòng lặp và lấy mẫu của bài đo.

| Nếu | T = tổng − bước + bước/speedup | 60 s Lite |
|---|---|---:|
| đổi màu nhanh thêm 2× | 77,1 − 1,6 + 0,8 | 76,3 s |
| inference nhanh 2× (ví dụ GPU, phải đo lại parity) | 77,1 − 49,5 + 24,7 | 52,3 s |
| chờ giải mã chồng hoàn toàn lên inference | 77,1 − 21,2 | 55,9 s |
| mã ARTY nhanh 10× | 77,1 − 0,2 + 0,02 | 76,9 s |

- Đổi màu: **KEEP EXISTING NATIVE LIBRARY** (libyuv).
- Mốc mở rộng: **FURTHER NATIVE OPTIMIZATION NEEDED** (giải mã ở luồng riêng có hàng đợi, hoặc GPU delegate), đo trên điện thoại thật trước; Prompt 12 chưa làm.
- Không giảm sampling, độ phân giải, `num_poses`, model hay ngưỡng để đạt số.

## E. Quyền riêng tư: số liệu MediaPipe gửi về Google

### Điều đã biết trước khi thử

- [Thông báo của Google](https://developers.google.com/edge/mediapipe/solutions/privacy) (cập nhật 05/06/2026): dữ liệu đầu vào được xử lý trên máy và không gửi cho Google; MediaPipe Tasks gửi số liệu về hiệu năng và mức dùng API; nhà phát triển phải xin người dùng đồng ý (informed consent); trang không nêu cách tắt, thời gian lưu hay hành vi khi mất mạng.
- Đường đi trong app: `tasks-vision` 1.4.0 → `tasks-core` 1.4.0 → `com.google.android.datatransport` (`transport-api` 3.0.0, `transport-runtime` 3.1.0, `transport-backend-cct` 3.1.0). Sự kiện nằm trong cơ sở dữ liệu của app: tối đa 10 MiB, xóa sau 7 ngày, gửi theo lô 200 (mặc định `EventStoreConfig` của `transport-runtime` 3.1.0).
- Manifest đã trộn của APK spike: service `TransportBackendDiscovery` đăng ký `backend:com.google.android.datatransport.cct.CctBackendFactory`, `JobInfoSchedulerService`, `AlarmManagerSchedulerBroadcastReceiver`, quyền `ACCESS_NETWORK_STATE`. `INTERNET` do thư viện thêm, spike gỡ. APK test chỉ còn `ACCESS_NETWORK_STATE` và `REORDER_TASKS`.

### Thử trên emulator (24/12)

Hai APK từ cùng mã, cả hai không có `INTERNET`: bản thường, và bản `-Party.spikeNoBackend=true` (chỉ xóa meta-data `backend:…CctBackendFactory`, giữ nguyên thư viện). Mỗi bước trích một clip `real_punt` bằng Lite, rồi chép cơ sở dữ liệu `com.google.android.datatransport.events` của gói test qua `run-as` để đếm. Bước "bật mạng" mở Wi-Fi của emulator (mạng `VALIDATED`) và ép chạy job gửi.

| Bước | Mạng | Sự kiện đang chờ | Log |
|---|---|---:|---|
| 1. Bản thường, cài sạch | tắt | 6 (tổng 364 byte) | `Storing event … name=COREML_ON_DEVICE_SOLUTIONS for destination cct`, hẹn job gửi |
| 2. Bản thường, bật mạng, ép job | bật | 6 | job chỉ hẹn lại (lần 2, 3), không có yêu cầu HTTP; không gửi, không xóa |
| 3. Cài đè bản bỏ backend (giữ dữ liệu) | tắt | 6, không thêm | `Transport backend 'cct' is not registered` (6 lần) |
| 4. Bản bỏ backend, bật mạng, ép job | bật | 6 | job chỉ hẹn lại (lần 4) |
| 5. Cài sạch bản bỏ backend | tắt | 0 | `not registered` (6 lần) |

Bỏ đăng ký backend không làm đổi kết quả: chạy lại bài đo libyuv trên 5 clip ngắn, Lite và Full, pose giống hệt bản thường từng byte (10/10 file), hàng đợi trống.

Sự kiện được gửi tới `https://firebaselogging.googleapis.com/v0cc/log/batch` (đọc từ đích của sự kiện trong log). Đây là kênh đo lường của chính MediaPipe, không phải ARTY dùng Firebase. 364 byte cho 6 sự kiện quá nhỏ để chứa video hay landmark.

Vì sao hàng đợi không đổi ở bước 2 và 4: `Uploader` của `transport-runtime` 3.1.0 (đọc bytecode) chỉ xử lý khi `getActiveNetworkInfo()` báo có mạng, nếu không thì hẹn lại; gói không có `INTERNET` luôn rơi vào nhánh này. Khi một bản sau có `INTERNET`:

- bản còn backend sẽ gửi các sự kiện đang chờ (thư viện xóa sự kiện cũ hơn 7 ngày trước khi gửi);
- bản đã bỏ backend sẽ xóa chúng mà không gửi (`Unknown backend for …, deleting event batch`). Nhánh này mới đọc trong mã, **chưa chạy** vì cần cấp `INTERNET`, điều bài thử cố ý không làm.

Kết quả trên dùng `run-as` và log, không bắt gói tin; chưa kiểm luồng mạng trên bản release có `INTERNET`.

### Đề xuất (Owner quyết định, chưa áp vào app)

1. Khi đưa MediaPipe vào app: bỏ đăng ký backend bằng `tools:node="remove"` trong manifest, giữ thư viện (bỏ cả thư viện làm inference hỏng, [Prompt 11](README.md)). Sự kiện mới bị từ chối trước khi lưu. Thêm kiểm tra manifest đã trộn vào cổng release.
2. Trước khi phát hành: chạy bản release có `INTERNET` trên điện thoại thật và bắt lưu lượng theo UID; kiểm lại sau mỗi lần nâng MediaPipe hoặc datatransport.
3. Trang quyền riêng tư của Google vẫn yêu cầu thông báo và xin đồng ý; việc tắt số liệu có bỏ được yêu cầu đó hay không là câu hỏi pháp lý, chưa trả lời.
4. Không dùng Network Security Config làm biện pháp (chưa thử). Đổi sang LiteRT trực tiếp là việc khác, ngoài Prompt 12.

Số đếm và log: [prompt12-telemetry.txt](logs/prompt12-telemetry.txt).

Đến khi các mục trên xong, đây vẫn là **điều kiện quyền riêng tư đang mở** (điều kiện 1 của ADR-010); không coi việc thiếu `INTERNET` là giải pháp.

## F. Hồi quy (24/12, mã cuối)

| Bộ kiểm tra | Kết quả |
|---|---|
| Ruff lint và format (`backend/`, `scripts/`), Pyright strict | PASS; lượt đầu báo một dòng test mới quá dài, đã format rồi chạy lại |
| pytest trên host (không dịch vụ) | 285 pass, 21 skip (host không có PyAV/NumPy) |
| pytest trong image test, `--network none` | 708 pass, 16 skip (kiểm tra cần `scripts/` và workflow CI, đã chạy trên host) |
| `scripts/test_backend.py` (stack Compose tạm, gồm integration) | 728 pass, 16 skip; kiểm tra image worker 19 PASS, 0 FAIL |
| `smoke_backend_stack.py` / `verify_test_isolation.py` | 13/13 / 17/17; `arty_db-data`, `arty_redis-data` còn nguyên |
| Suy luận thật Lite và Full trong image worker, không mạng | PASS (đúng SHA-256 model) |
| Nhóm test của S003-T01/T02/T03 cùng giới hạn thời lượng và parity | 263 pass |
| `tests/harness` (Node, Python) | 13/13, 46/46 |
| `flutter pub get --enforce-lockfile`, format, analyze | PASS (lockfile không đổi, 0 file phải format, không lỗi) |
| `flutter test` / `verify_runtime_validation` | 1337 pass, 1 skip / PASS |
| Build web debug và release, `check_release_build.py` | PASS |
| `tests/e2e/prompt09_run.py --parts history` | 18/18 ca |
| `tests/e2e/s002_android_release.py` trên emulator (APK release) | Điều hướng 18/18, quyền PASS (không `INTERNET`), dọn PASS |
| Test tích hợp SPEC-002 trên emulator (`flutter drive`) | `android_probe` 22/22, `android_cancel` 8/8, `video_input_flow` 13/13 |
| Dọn đĩa (`cleanup_disk.ps1 -ReportOnly` rồi chạy) | C: trống 87,0 → 95,0 GB; không cần `-CompactDocker`; `arty_db-data`, `arty_redis-data` còn |
| Release APK x64 (`sha256 a2e8d38b…`) | Không có lớp spike, `libarty_yuv`, MediaPipe, datatransport, model `.task`, video, gallery hay toolbar; quyền chỉ `ACCESS_NETWORK_STATE`, `WAKE_LOCK`, quyền nội bộ của receiver; không `INTERNET`. Trong `libapp.so` còn một URI thư viện `package:device_preview/src/binding/binding.dart` (mã app không đổi trong đợt này) |

Bằng chứng: [kiểm tra đúng đắn và log HEVC](logs/prompt12-android-final.txt), [ổn định và bộ nhớ](benchmarks/prompt12-stability.json), [APK release](logs/prompt12-release-apk.txt).

## G. Có cần Rust không (chỉ phân tích)

**Prompt 12 không triển khai Rust** (quyết định của Owner; [ADR-022](../../../docs/DECISIONS.md#adr-022) giữ nguyên).

Trên clip 60 s, Lite, libyuv: phần mã ARTY viết trong pipeline (chuyển landmark, tạo JSON) là 0,2 s trên 77,1 s (0,3%); 92% là inference của MediaPipe và chờ bộ giải mã, đều là mã native của thư viện/hệ điều hành mà viết lại bằng Rust không chạm tới. Nếu phần 0,2 s đó nhanh hơn 2×, 5×, 10× thì tổng là 77,0 / 76,9 / 76,9 s. Phần đổi màu đã nằm trong libyuv (SIMD); không có vòng lặp ARTY nào còn đủ lớn để đáng viết lại.

Engine chuyển động ở bản tham chiếu Python tốn 0,4 s cho clip 60 s (0,7% của lượt Python, mục D). Engine Dart cho app chưa viết nên chưa đo được. **Kết luận: không có module ứng viên Rust**; chỉ xét lại nếu engine Dart đo trên điện thoại thật không đạt, hoặc cần chung một lõi Android/iOS mà Dart không đáp ứng, theo quyết định riêng của Owner.

## H. Chạy lại

Chạy từ gốc repo. `<CLIPS>` là thư mục ngoài Git chứa clip cần đóng vào APK. Với `PoseSpikeTest`, mọi video không bắt đầu bằng `bad_`/`limit_` phải giải mã được: gồm các clip có giấy phép (trừ `real_punt_hevc10`) và file của `device_clips`. Bộ đo dùng clip không người, các clip có giấy phép, kể cả bản lặp và HEVC.

```powershell
uv run --no-project python scripts/prepare_libyuv.py          # libyuv đúng revision, kiểm SHA-256
uv run --no-project python scripts/prepare_pose_models.py     # model Lite/Full, kiểm SHA-256
uv run --no-project python scripts/prepare_pose_fixtures.py   # video có giấy phép
docker run --rm --network none -v "${PWD}/backend:/src:ro" -v "<CLIPS>:/out" -w /src arty-test-check:local python -m tests.support.device_clips /out          # clip biên và file lỗi
docker run --rm --network none -v "${PWD}/backend:/src:ro" -v "<CLIPS>:/out" -w /src arty-test-check:local python -m tests.support.device_clips /out --bench  # clip không người

cd frontend/android
.\gradlew.bat "-Party.poseSpike=true" "-Party.spikeFixtures=<CLIPS>" :pose_spike:assembleDebugAndroidTest
.\gradlew.bat "-Party.poseSpike=true" "-Party.spikeRelease=true" "-Party.spikeFixtures=<CLIPS>" :pose_spike:assembleReleaseAndroidTest
# APK: frontend/build/pose_spike/outputs/apk/androidTest/{debug,release}/
# -Party.spikeNoBackend=true: bản thí nghiệm không đăng ký backend gửi số liệu (mục E)
```

Đúng đắn trên emulator đã tắt mạng (`adb shell svc wifi disable`, `svc data disable`):

```powershell
adb install -r -t <APK debug>
adb shell am instrument -w -e converter kotlin -e class app.arty.posespike.PoseSpikeTest app.arty.posespike.test/androidx.test.runner.AndroidJUnitRunner
adb shell am instrument -w -e converter libyuv -e dumpFrames true app.arty.posespike.test/androidx.test.runner.AndroidJUnitRunner
adb pull /sdcard/Android/data/app.arty.posespike.test/files/results <OUT>
docker run ... python -m app.tools.frame_parity --dumps /results/frames --clips /clips --out /out/frames.json
docker run ... python -m app.tools.pose_parity --reference /out/python.json --other /results/kotlin/lite__real_punt.json --dominant-foot right
```

Benchmark (script từ chối máy thật hoặc emulator còn mạng):

```powershell
uv run --no-project python scripts/spike_bench.py --apk <APK> --out <OUT> --label debug|release --clips <danh sách> --pairs real_punt_loop_12s.mp4+real_punt.mp4
```

Python (mỗi clip, mỗi model; `--manifest` và hai `--clip` cho cặp):

```powershell
docker run --rm --network none -v "${PWD}/backend:/src:ro" -v "${PWD}/models/pose:/models:ro" -v "<CLIPS>:/fx:ro" -v "<OUT>:/out" -w /src arty-test-check:local python -m app.tools.pose_spike --single /fx/real_punt.mp4 --i-have-rights --dominant-foot right --variant lite --models /models --repeat 2 --out /out/a.json --timings /out/a.timings.json
```

Thử số liệu MediaPipe (mục E): cài APK thường rồi APK `-Party.spikeNoBackend=true` trên emulator đã tắt mạng; sau mỗi lượt chép `databases/com.google.android.datatransport.events*` bằng `adb exec-out run-as app.arty.posespike.test cat …` và đếm bảng `events`.

## I. Giới hạn còn lại

- Chỉ emulator x86_64: chưa đo điện thoại thật, arm64 (biên dịch được, chưa chạy), nhiệt, pin, iOS.
- Bộ nhớ lấy mẫu trong tiến trình mỗi 30 khung, có thể bỏ lỡ đỉnh ngắn. 20 lần hủy, 5 timeout rồi 10 lượt chạy đều thành công với cả hai bộ đổi màu, đỉnh PSS không tăng dần; đo trực tiếp bằng `dumpsys media.resource_manager` (110 mẫu) thì tiến trình test không lúc nào giữ quá 1 bộ giải mã ([codec-audit](logs/prompt12-codec-audit.txt)). Vẫn không kết luận hết rò rỉ bộ nhớ từ vài chục lượt trên emulator.
- Pose từng khung không ổn định (mục C): chưa được hiện số góc/giai đoạn cho người dùng.
- HEVC 10-bit: emulator trả `decode_failed`; chưa thử trên điện thoại, chưa thử HDR của iPhone.
- Số liệu MediaPipe: điều kiện mở (mục E); nhánh xóa sự kiện cũ chưa chạy, chưa bắt gói tin.
- File cắt cụt có `mdat` không ghi cỡ (size 0) không phát hiện được (P12-01).
- Bước kiểm video của app (SPEC-002) có thể từ chối clip có đoạn trống đầu dài (từ chối an toàn, không mở lại S002).
- Chưa có video có nhãn tham chiếu để đo độ chính xác.
- Build spike cảnh báo `:pose_spike` còn áp Kotlin Gradle Plugin; Flutter bản sau có thể không chấp nhận (chỉ ảnh hưởng spike).

## <a name="prompt13-errata"></a>Đính chính (Prompt 13, 24/12/2026)

Đọc lại dữ liệu thô của Prompt 12 (cùng clip, cùng file model; không chạy lại thiết bị) bằng công cụ đã sửa ở commit `80d1a43` (W13–W15). Phần trên giữ nguyên làm lịch sử. Số đủ 30 cặp: [prompt13-pose-parity.json](benchmarks/prompt13-pose-parity.json).

1. **Góc từng khung, Python ↔ Android.** Mục C ghi “tới 137°”. Đúng là **tới 138,7°** (Python ↔ libyuv, Full, clip VFR); 137,2° chỉ là Python ↔ Kotlin, câu trên lấy số lớn nhất của một cặp. Kotlin ↔ libyuv 60,9° và các số theo giai đoạn (53,5° Kotlin ↔ libyuv, 74,8° Python ↔ Kotlin, 76,7° Python ↔ libyuv) đúng.
2. **Quan sát theo giai đoạn bị bỏ sót (W15).** Công cụ cũ chỉ duyệt quan sát của bên tham chiếu. Ở clip VFR với model Lite, bản libyuv nhận ra giai đoạn swing trong khi Kotlin và Python để `unknown`: **7 quan sát swing chỉ có ở libyuv** đã không được đếm (ở cả cặp Kotlin ↔ libyuv và Python ↔ libyuv). Như vậy đầu vào chỉ lệch tối đa 1 mức có thể làm có hoặc không có hẳn một giai đoạn.
3. **Ghép khung (W14):** không đổi gì trên dữ liệu này: mỗi cặp pipeline ghép đủ 590 khung của 10 cặp clip × model, không thiếu hay trùng thời điểm.
4. **Benchmark (W13):** validator mới đọc lại 52 dòng × 3 lượt của cả bản release và debug: không thấy lượt thiếu, trùng hay số không hợp lệ, trung vị tính lại khớp đúng file đã commit. Trạng thái vẫn là **UNVERIFIED** vì lần đó không ghi kế hoạch trước khi đo. Trung vị và p95 suy luận mỗi khung của lần đó lấy phần tử giữa trên và làm tròn chỉ số xuống (P13-02), lệch nhẹ so với định nghĩa chuẩn; file commit không có số từng khung nên không tính lại.
