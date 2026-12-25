# SPEC-003 · Prompt 13: toàn vẹn benchmark, độ tin cậy, engine chuyển động Dart

Báo cáo của Prompt 13 (24–25/12/2026, UTC+7), nối tiếp [báo cáo Prompt 12](prompt12-report.md) và [đính chính](prompt12-report.md#prompt13-errata). Số đo và kết luận cũ giữ nguyên làm lịch sử.

| Mục | Nội dung |
|---|---|
| Phiên bản | Nhánh `main`, nền `7346c106e061ba142a5f6985f52e460969d61cd1` cộng các commit của Prompt 13 ([Handoff log](../../../docs/STATUS.md#claude-prompt13-s003-20261224)) |
| Phạm vi | SPEC-003: W13–W15; chạy lại benchmark; HEVC 10-bit và vòng đời decoder; số liệu MediaPipe; độ tin cậy; làm mượt landmark; bộ dữ liệu đánh giá; engine Dart độc lập ([ADR-029](../../../docs/DECISIONS.md#adr-029)) |
| Ngoài phạm vi | Rust, giao diện, pipeline trong app, điểm số, S004, deploy, model mặc định |
| Môi trường | Windows 11 Pro, AMD Ryzen 5 5500U, RAM 15,3 GB. Python 3.14.11 trong image test ARTY (mediapipe 1.4.0, av 19.1.0, numpy 2.5.5). Flutter 3.50.3 / Dart 3.14.3. Android: emulator `Medium_Phone_API_37.0` (x86_64, chạy ẩn, tắt mạng) |
| Dữ liệu | Khung xương và video tổng hợp; hai nguồn công khai có giấy phép ([fixtures](fixtures/README.md)); PoseSequence đã lưu của Prompt 12. Không video cá nhân |
| Trạng thái SPEC | `IN_PROGRESS` |

Điện thoại Android thật, iPhone, Xcode/iOS, Safari, TalkBack/VoiceOver, nhiệt, pin, benchmark ARM64: **DEFERRED BY OWNER / NOT RUN**.

## A. Lỗi đã tái hiện và sửa

| ID | Mức | Nguyên nhân gốc | Tái hiện (đỏ) | Sau sửa (xanh) | Trạng thái |
|---|---|---|---|---|---|
| W13 | Cao | `spike_bench.py` chỉ kiểm những gì tìm thấy, không biết phải có gì | [thư mục rỗng, thiếu converter, thiếu timing, NaN, số âm đều ra “0 problems”](logs/prompt13-w13-red.txt) (5/5) | [29/29](logs/prompt13-w13-green.txt) | Đã sửa |
| W14 | Trung bình | Parity ghép khung theo thời điểm, khung trùng thời điểm bị ghép chéo | [tự so với chính mình vẫn báo lệch](logs/prompt13-w14-w15-red.txt) | [17/17](logs/prompt13-w14-w15-green.txt) | Đã sửa |
| W15 | Trung bình | Chỉ duyệt quan sát của bên tham chiếu; đổi vai hai bên ra tổng khác (28 so với 0); quan sát thiếu bị coi như `unknown` | như trên | như trên | Đã sửa |
| P13-01 | Trung bình | `PoseSequence` không kiểm coverage, chỉ số, thời điểm so với chính khung của nó; engine tin coverage sai | [9 test đỏ](logs/prompt13-p13-01-03-red.txt) | [11/11](logs/prompt13-p13-01-03-green.txt) | Đã sửa |
| P13-02 | Thấp | Trung vị/p95 lấy sai định nghĩa (phần tử giữa trên, làm tròn chỉ số xuống), cả Python và Kotlin | như trên | như trên | Đã sửa |
| P13-03 | Thấp | `frame_parity` không biết phải có những khung nào: thiếu khung vẫn “đạt” | như trên | như trên (mã thoát 3 `UNVERIFIED`) | Đã sửa |
| P13-04 | Trung bình | Android chỉ kiểm hạn đầu vòng giải mã: inference cuối quá hạn vẫn trả thành công | [đỏ](logs/prompt13-android-lifecycle-red.txt): `publish` → `accepted` | [xanh](logs/prompt13-android-lifecycle-green.txt) | Đã sửa |
| P13-05 | Thấp | Lấy `Image` lỗi thì output buffer không được trả lại | đỏ: `output.dequeued` 5, `released` 4 | xanh | Đã sửa |
| P13-06 | Thấp | Đóng `Image` lỗi (khi dọn) thay mất kết quả hoặc lỗi gốc bằng `decode_failed` | đỏ: `image.closed` → `decode_failed` | xanh | Đã sửa |
| P13-07 | Thấp | Lỗi đổi màu thoát ra ngoài không có mã | đọc mã; test chèn lỗi | xanh (`convert_failed`) | Đã sửa |
| P13-08 | Thấp | `MediaExtractor` ẩn hẳn track của codec lạ (ProRes, MJPEG) nên spike báo `no_video_track` dù file có video | file thật: `no_video_track` | `decode_unsupported`, đọc hộp `hdlr` của container ([xanh](logs/prompt13-android-final-green.txt)) | Đã sửa |

W8–W12 và P12-01…05: các test của Prompt 12 vẫn đạt (mục J).

## B. Toàn vẹn benchmark

Trước sửa, `spike_bench.py` báo “0 problems” cho thư mục rỗng, thiếu một converter, thiếu timing, giá trị NaN hoặc âm. Sau sửa: `plan.json` được ghi **trước** khi đo (phiên, biến thể, SHA-256 APK và từng clip, converter, model, vòng, kết quả mong đợi), rồi mọi lượt được đối chiếu với nó; thiếu, trùng, ngoài kế hoạch, lẫn phiên, sai converter, fallback, khung khác nhau, pose thiếu hay khác nhau đều làm mã thoát khác 0. Thư mục cũ không có kế hoạch chỉ có thể `UNVERIFIED` (mã 3). Kết quả mong đợi của clip 10-bit là `decode_unsupported` vì spike chỉ đọc ảnh 8 bit ([D](#d-hevc-và-vòng-đời-bộ-giải-mã)), không viết cứng `decode_failed`.

Đọc lại dữ liệu Prompt 12 bằng validator mới: release và debug đều 52 dòng × 3 lượt, không có lượt thiếu hay sai, trung vị tính lại khớp file đã commit; trạng thái `UNVERIFIED` (không có kế hoạch). Đính chính số parity: [Prompt 12, mục đính chính](prompt12-report.md#prompt13-errata) (tối đa 138,7° chứ không phải 137°; 7 quan sát swing chỉ có ở libyuv từng bị bỏ sót), số đủ 30 cặp: [prompt13-pose-parity.json](benchmarks/prompt13-pose-parity.json).

## C. Hiệu năng (emulator x86_64, không phải điện thoại)

Đo bằng `scripts/spike_bench.py` đã sửa (mục B) với APK **release** build từ mã cuối của spike (`dc912f4`), cùng cấu hình Prompt 12: libyuv ghim, giữ backend số liệu (`-Party.spikeBackend=true`), model và clip cùng checksum, thêm `real_punt_hevc8`. Kế hoạch ghi trước khi đo ([plan](benchmarks/prompt13-android-release-plan.json)); kết quả **PASS: 56 dòng, 168/168 lượt hợp lệ, 0 lỗi** ([verdict](benchmarks/prompt13-android-release-verdict.json), [từng lượt](benchmarks/prompt13-android-release-runs.json), tổng hợp [JSON](benchmarks/prompt13-android-release.json) / [CSV](benchmarks/prompt13-android-release.csv)).

Một lượt đo trước đó (bắt đầu 12:37) bị hủy và không dùng: hai phiên trình duyệt headless không thuộc phiên này chiếm khoảng 3 nhân CPU từ 12:42. Lượt tính ở đây chạy 13:42–14:27; chương trình khác dùng trung vị 0,5 nhân, cao nhất 1,5 ([tải nền](logs/prompt13-benchmark-load.txt)).

Python reference: cùng máy, image test, Docker `--network none`, 3 tiến trình, mỗi tiến trình một lượt đầu và một lượt sau, 14:31–15:04 ([JSON](benchmarks/prompt13-python.json) / [CSV](benchmarks/prompt13-python.csv)); tải nền lượt này không lấy mẫu.

**Đọc số:**
- So với Prompt 12, 24/36 dòng lệch trong ±4%. Trong 12 dòng còn lại, 11 là clip ngắn (1,3–6,4 s), chênh 0,07–0,6 s. Dòng đáng chú ý là 30 s Full libyuv +8,8%: dải 3 lượt của Prompt 13 (41,9–45,2 s) nằm ngoài dải Prompt 12 (40,4–41,2 s). Phần tăng chủ yếu ở inference của MediaPipe (+3,0 s; thư viện, model và pose không đổi) và không lặp lại ở 60 s Full (+1,0%), nên nhiều khả năng là dao động của máy đo, nhưng chưa chứng minh được.
- libyuv nhanh hơn Kotlin khoảng 1,3× từ clip 3,2 s đến 60 s (Lite: 4,7/6,0 · 15,8/21,0 · 39,1/52,3 · 80,2/105,5 s).
- Mục tiêu thử nghiệm của Lite + libyuv (≤ 5, ≤ 18, ≤ 45, ≤ 90 s) đều **đạt**; mốc mở rộng (≤ 3, ≤ 12, ≤ 30, ≤ 60 s) **chưa đạt**, như Prompt 12.
- Clip 60 s Lite + libyuv: inference 64%, giải mã 28%, tiền xử lý 5% (trong đó đổi màu khoảng 2%); mở, nạp model, landmark và ghi JSON cộng lại dưới 1%; khoảng 3% còn lại là vòng lặp không đo riêng.
- Spike Android không tính góc hay pha, nên không có cột thời gian chuyển động; engine Dart đo riêng ở [mục I](#i-engine-chuyển-động-dart-adr-029). Số này là emulator, không phải điện thoại.

### Android spike, APK release, tổng thời gian (giây, trung vị 3 tiến trình)

| Clip | Model | Bộ đổi màu | Prompt 12 | Prompt 13 (min–max) | Δ | Δ % | Mục tiêu Lite libyuv |
|---|---|---|---:|---:|---:|---:|---|
| 3,2 s (97 khung) | lite | kotlin | 5,9 | 6,0 (5,8–6,1) | 0,1 | 1,5 |  |
| 3,2 s (97 khung) | lite | libyuv | 4,5 | 4,7 (4,5–4,7) | 0,2 | 3,4 | ≤ 5: đạt; ≤ 3: chưa |
| 3,2 s (97 khung) | full | kotlin | 6,4 | 6,2 (6,1–6,3) | -0,3 | -4,4 |  |
| 3,2 s (97 khung) | full | libyuv | 4,8 | 4,8 (4,7–4,8) | -0,1 | -1,5 |  |
| 12 s | lite | kotlin | 21,2 | 21,0 (20,6–22,4) | -0,2 | -1,1 |  |
| 12 s | lite | libyuv | 15,6 | 15,8 (15,6–16,5) | 0,2 | 1,2 | ≤ 18: đạt; ≤ 12: chưa |
| 12 s | full | kotlin | 22,3 | 22,5 (21,5–23,3) | 0,2 | 0,8 |  |
| 12 s | full | libyuv | 16,6 | 17,2 (17,2–17,3) | 0,6 | 3,6 |  |
| 30 s | lite | kotlin | 52,6 | 52,3 (51,4–54,5) | -0,2 | -0,4 |  |
| 30 s | lite | libyuv | 38,3 | 39,1 (38,2–41,3) | 0,8 | 2,0 | ≤ 45: đạt; ≤ 30: chưa |
| 30 s | full | kotlin | 55,3 | 55,8 (55,7–57,5) | 0,4 | 0,7 |  |
| 30 s | full | libyuv | 41,2 | 44,8 (41,9–45,2) | 3,6 | 8,8 |  |
| 60 s | lite | kotlin | 105,8 | 105,5 (102,7–107,0) | -0,2 | -0,2 |  |
| 60 s | lite | libyuv | 77,1 | 80,2 (78,1–81,8) | 3,1 | 4,0 | ≤ 90: đạt; ≤ 60: chưa |
| 60 s | full | kotlin | 110,7 | 110,3 (107,0–113,7) | -0,4 | -0,3 |  |
| 60 s | full | libyuv | 82,6 | 83,4 (82,4–83,6) | 0,8 | 1,0 |  |
| xoay 90° | lite | kotlin | 6,2 | 5,9 (5,8–6,1) | -0,3 | -4,3 |  |
| xoay 90° | lite | libyuv | 4,5 | 4,6 (4,5–4,7) | 0,0 | 0,8 |  |
| xoay 90° | full | kotlin | 6,4 | 6,0 (6,0–6,5) | -0,4 | -5,6 |  |
| xoay 90° | full | libyuv | 4,8 | 5,0 (4,9–6,0) | 0,2 | 3,5 |  |
| VFR | lite | kotlin | 4,3 | 4,0 (4,0–4,3) | -0,2 | -5,6 |  |
| VFR | lite | libyuv | 3,2 | 3,4 (3,2–3,4) | 0,2 | 5,1 |  |
| VFR | full | kotlin | 4,4 | 4,4 (4,3–5,0) | -0,1 | -1,3 |  |
| VFR | full | libyuv | 3,4 | 3,9 (3,4–4,3) | 0,5 | 14,3 |  |
| không người | lite | kotlin | 3,9 | 3,8 (3,6–3,9) | -0,1 | -3,0 |  |
| không người | lite | libyuv | 2,4 | 3,0 (2,4–3,3) | 0,6 | 23,2 |  |
| không người | full | kotlin | 3,9 | 3,7 (3,6–3,9) | -0,2 | -4,3 |  |
| không người | full | libyuv | 2,4 | 2,9 (2,5–3,3) | 0,5 | 19,2 |  |
| hai người | lite | kotlin | 2,0 | 2,0 (1,9–2,1) | 0,0 | 1,0 |  |
| hai người | lite | libyuv | 1,3 | 1,4 (1,4–1,5) | 0,1 | 5,3 |  |
| hai người | full | kotlin | 2,1 | 2,1 (2,0–2,1) | 0,0 | 0,4 |  |
| hai người | full | libyuv | 1,5 | 1,6 (1,5–1,6) | 0,1 | 4,5 |  |
| HEVC 8-bit (mới) | lite | kotlin | – | 5,7 (5,5–5,7) | – | – |  |
| HEVC 8-bit (mới) | lite | libyuv | – | 4,2 (4,0–4,5) | – | – |  |
| HEVC 8-bit (mới) | full | kotlin | – | 6,4 (5,7–6,8) | – | – |  |
| HEVC 8-bit (mới) | full | libyuv | – | 4,5 (4,4–4,5) | – | – |  |
| cặp 12 s + 3,2 s | lite | kotlin | 27,5 | 27,8 (26,8–28,3) | 0,3 | 1,2 |  |
| cặp 12 s + 3,2 s | lite | libyuv | 20,2 | 20,9 (20,1–21,9) | 0,6 | 3,1 |  |
| cặp 12 s + 3,2 s | full | kotlin | 28,9 | 29,4 (28,9–30,0) | 0,5 | 1,8 |  |
| cặp 12 s + 3,2 s | full | libyuv | 21,7 | 21,6 (21,3–21,9) | -0,1 | -0,4 |  |

HEVC 10-bit bị từ chối `decode_unsupported` trước khi tạo bộ giải mã và model: kotlin/full 119 ms, kotlin/lite 123 ms, libyuv/full 124 ms, libyuv/lite 131 ms.

### Từng bước, Lite, clip 60 s (ms)

| Bước | Kotlin P12 | Kotlin P13 | libyuv P12 | libyuv P13 |
|---|---:|---:|---:|---:|
| Mở | 178 | 164 | 158 | 161 |
| Nạp model | 162 | 159 | 155 | 162 |
| Giải mã | 21758 | 21636 | 21233 | 22067 |
| Tiền xử lý | 30498 | 28550 | 3919 | 3854 |
| · sao chép | 842 | 645 | 0 | 0 |
| · xoay | 0 | 0 | 0 | 0 |
| · đổi màu | 26194 | 24361 | 1558 | 1733 |
| · bitmap | 1290 | 1342 | 0 | 0 |
| Inference | 50848 | 50572 | 49493 | 51549 |
| Landmark | 102 | 102 | 99 | 103 |
| Ghi JSON | 125 | 115 | 123 | 122 |
| PSS đỉnh (MiB) | 132 | 133 | 127 | 128 |
| Native heap đỉnh (MiB) | 77 | 77 | 77 | 77 |
| Java heap đỉnh (MiB) | 27 | 27 | 21 | 21 |
| Số lần GC | 12 | 12 | 16 | 16 |
| Thời gian GC (ms) | 350 | 320 | 500 | 513 |

Lượt đầu (cold) so với lượt sau, clip 3,2 s Lite: Kotlin 6,8 s / 6,0 s; libyuv 4,7 s / 4,7 s. Số khung đúng kế hoạch, không khung nào dùng fallback (validator bắt buộc).

### Python reference (image test, `--network none`), tổng thời gian lượt sau (giây)

| Clip | Lite P12 | Lite P13 | Δ % | Full P12 | Full P13 | Δ % |
|---|---:|---:|---:|---:|---:|---:|
| 3,2 s (97 khung) | 3,2 | 3,1 | -1,4 | 3,8 | 3,9 | 2,6 |
| 12 s | 11,5 | 11,2 | -2,9 | 13,4 | 13,3 | -1,2 |
| 30 s | 27,7 | 27,9 | 0,8 | 32,9 | 33,1 | 0,6 |
| 60 s | 55,5 | 54,4 | -2,1 | 66,4 | 65,6 | -1,2 |
| xoay 90° | 3,7 | 3,7 | 0,1 | 4,4 | 4,3 | -1,5 |
| VFR | 2,2 | 2,2 | -1,5 | 2,7 | 2,6 | -0,4 |
| không người | 1,6 | 1,6 | -1,1 | 1,7 | 1,7 | -1,6 |
| hai người | 0,9 | 0,9 | -0,9 | 1,1 | 1,2 | 0,8 |
| HEVC 8-bit (mới) | – | 3,5 | – | – | 4,2 | – |
| cặp 12 s + 3,2 s | 14,3 | 14,4 | 0,7 | 17,0 | 17,0 | -0,1 |
| HEVC 10-bit (đọc được) | 3,5 | 3,5 | -1,5 | 4,1 | 4,1 | -0,9 |

## D. HEVC và vòng đời bộ giải mã

- Codec lạ (ProRes, MJPEG): `MediaExtractor` ẩn track; spike đọc hộp `hdlr` của container và trả `decode_unsupported` thay vì `no_video_track` (P13-08). File chỉ có âm thanh vẫn là `no_video_track`, file không đọc được vẫn là `not_a_video`.
- Trước tạo bộ giải mã và model, spike đọc SPS (H.264 và HEVC): sâu hơn 8 bit → `decode_unsupported`; truyền HDR (PQ, HLG) từ SPS hoặc hộp `colr` → `unsupported_pixel_format` (BT.2020 ở định dạng đầu ra cũng bị từ chối như trước). Luồng 10-bit không bao giờ vào đường 8-bit, kể cả khi máy có bộ giải mã Main10 có thể tự hạ xuống 8 bit. HEVC Main 8-bit vẫn đọc (`real_punt_hevc8`, mới). Bộ giải mã HEVC của emulator chỉ khai Main/MainStill. Bản Python/FFmpeg vẫn đọc 10-bit như trước; chưa đổi hành vi server với HDR (không tone mapping) — việc mở.
- Chèn lỗi quanh từng lời gọi tài nguyên (`Probe`): extractor, tạo/cấu hình/khởi động bộ giải mã, lấy `Image`, đổi màu, nạp model, inference, và từng bước dọn. Mọi tài nguyên được giải phóng đúng một lần; lỗi khi dọn không che kết quả hay lỗi đầu tiên; sau mỗi lỗi chạy lại thành công; hủy ở sáu giai đoạn; quá hạn sau khung cuối là `timeout`; đổi cỡ giữa luồng là `unsupported_size_change`.
- Kết quả trên emulator (mã cuối, APK mặc định không có backend số liệu): 14/14 cho mỗi converter, 3/3 đổi màu, ổn định 20 lượt + 20 lần hủy + 5 lần timeout cho mỗi converter, PSS đỉnh không tăng dần ([log](logs/prompt13-android-final-green.txt)). Pose đầu ra giống từng byte Prompt 12 (20/20 file); 6 khung dump trùng FFmpeg từng byte ở Y, U, V; Kotlin và libyuv lệch công thức tối đa 1 mức ([frame parity](benchmarks/prompt13-frame-parity.json)). Các lượt trước đó: [vòng đời](logs/prompt13-android-lifecycle-green.txt), [không backend](logs/prompt13-android-nobackend-green.txt) (Prompt 12 bộ này 7 đạt 1 lỗi).

## E. Số liệu MediaPipe (quyền riêng tư)

APK test của spike mặc định **bỏ** đăng ký backend `CctBackendFactory` (`-Party.spikeBackend=true` mới giữ). Emulator tắt mạng suốt ([log](logs/prompt13-telemetry.txt)); mỗi lượt trích Lite và Full bằng cả hai converter:

| Bước | Backend đăng ký | Sự kiện mới được tạo | Lưu trong cơ sở dữ liệu | Job gửi | Đã truyền đi |
|---|---|---:|---:|---:|---|
| Đối chứng (giữ backend), cài sạch | có (`cct`) | 24 | 24 | 1 | không thể (không `INTERNET`, mạng tắt) |
| Cài đè bản không backend | không | 0 (24 lần bị từ chối) | 24 cũ vẫn nằm lại | 1 (của bản cũ) | như trên |
| Cài sạch bản không backend, hai lượt | không | 0 (48 lần bị từ chối) | 0 | 0 | như trên |

Pose giống hệt từng byte ở mọi lượt. Quyền của APK test: chỉ `ACCESS_NETWORK_STATE`, `REORDER_TASKS`. Cây phụ thuộc: MediaPipe kéo theo `datatransport` (`transport-api`, `runtime`, `backend-cct`) và `firebase-encoders*` (thư viện mã hóa, không phải Firebase SDK; ARTY không thêm Firebase). Chưa bắt gói tin; chưa thử bản release có `INTERNET`; điều kiện (2) của ADR-010 vẫn mở. Đây chưa phải bảo đảm quyền riêng tư cho production.

## F. Độ tin cậy của giá trị theo pha (thử nghiệm, chưa được HLV duyệt)

`arty.reliability` v0 ([mã](../../../backend/app/modules/motion/reliability.py), [ADR-030](../../../docs/DECISIONS.md#adr-030), đề xuất): giá trị đo được bị chuyển thành `unknown` kèm lý do khi có ít hơn N khung dùng được (`too_few_frames`), khoảng trống > 150 ms (`insufficient_temporal_coverage`), gai một khung hoặc rung (`unstable_landmarks`), nhiều người trong cửa sổ, quá 10% khung không có thời điểm, hoặc khi đo lại với mọi landmark bị xê dịch 2% chiều dài thân (4 mẫu cố định) thì mất giá trị (`unstable_phase`) hay đổi hơn 5° (`unstable_value`). Giữ coverage và phương pháp; mã lý do mới nằm trong trường chuỗi của hợp đồng v1; pipeline mặc định không đổi. Số đo theo dạng ([JSON](benchmarks/prompt13-reliability.json), `tests.support.reliability_eval`):

Bộ tổng hợp (đáp án là khung xương không nhiễu; 22 kịch bản gồm 10–60 fps, VFR, đá nhanh, chân trái, nhiễu 3–20 px, gai, che khuất, người thứ hai, đứng yên, hai cú đá):

| Luật | Giữ | Bỏ | Sai số p95 của giá trị giữ (°) | Giữ mà sai > 10° | Bỏ dù đúng trong 5° |
|---|---:|---:|---:|---:|---:|
| Engine hiện nay | 714 | 0 | 4,88 | 9 | 0 |
| min 1 (mọi luật khác bật) | 562 | 152 (21%) | 2,28 | 2 | 134 |
| min 3 | 562 | 152 (21%) | 2,28 | 2 | 134 |
| min 5 | 547 | 167 (23%) | 2,35 | 2 | 149 |
| min 3, không đo lại khi xê dịch | 691 | 23 (3%) | 3,34 | 5 | 13 |
| min 5, không đo lại | 656 | 58 (8%) | 3,52 | 5 | 48 |

Pose thật đã lưu của Prompt 12 (không có đáp án, không dùng để đặt luật; chỉ độ lệch giữa hai pipeline/model trên giá trị cả hai còn giữ):

| Cặp | Số giá trị chung: hiện nay → min 3 | Lệch p95 (°) | Lệch lớn nhất (°) |
|---|---|---|---|
| Python ↔ Kotlin | 196 → 86 | 14,4 → 2,6 | 74,8 → 5,0 |
| Python ↔ libyuv | 196 → 89 | 14,2 → 3,5 | 76,7 → 5,2 |
| Kotlin ↔ libyuv | 196 → 103 | 4,2 → 1,5 | 53,5 → 11,0 |
| Lite ↔ Full (Python) | 94 → 36 | 21,3 → 5,5 | 71,7 → 11,6 |

- “min 1/3/5” gần như không khác nhau khi đã đo lại; không đo lại thì min 5 bỏ thêm nhiều giá trị đúng mà không giảm lỗi. Phần lớn hiệu quả đến từ phép đo lại.
- Theo fps (min 3, khung xương sạch, giữ/35): 10 fps 7, 15 fps 29, 24 fps 29, 25 fps 30, 30 fps 31, 60 fps 24, VFR 27, đá nhanh 29; không đo lại thì giữ đủ 35 ở mọi fps. 60 fps bị bỏ nhiều vì xê dịch ngược nhau giữa hai khung liền nhau tạo vận tốc giả lớn hơn khi khung dày: phép đo lại cần tính đến fps (việc mở).
- Gối phải swing `real_punt` (Lite 107,7° 2/3 khung, Full 130,7° 2/2): cả Python, Kotlin, libyuv và cả hai model giờ đều `unknown` (`too_few_frames`, `unstable_landmarks`). Luật không làm model nào đúng hơn.
- Vẫn còn lệch tới 11–12° ở giá trị được giữ; mốc pha không đổi (luật chỉ che giá trị). Không thể biết độ chính xác thật khi chưa có nhãn. Ngưỡng cần HLV/Owner: số khung tối thiểu, khoảng trống, độ xê dịch và 5°.

## G. Làm mượt landmark (thử nghiệm, không áp dụng)

Median, Hampel, EMA theo thời gian, One Euro ([mã](../../../backend/app/modules/motion/stabilize.py)): chỉ đổi x, y của landmark dùng được; không lấp chỗ thiếu; không lọc qua khoảng trống > 150 ms, khung nhiều người hay clip khác. Median/Hampel nhìn trước một cửa sổ (chỉ offline); EMA/One Euro nhân quả. Tham số chọn trên bộ tổng hợp riêng (p95 góc nhỏ nhất), đánh giá trên bộ tổng hợp khác và pose thật ([JSON](benchmarks/prompt13-stabilization.json)):

| Phương pháp | Jitter trung vị (°) | Sai góc p95 / lớn nhất (°) | Lệch mốc pha p95 (ms), pha mất | Trễ lớn nhất (ms) | Đỉnh tốc độ cổ chân, sai gập gối sâu nhất (°) | ms/1000 khung (Python host), KiB đỉnh | Giá trị theo pha giữa pipeline thật, p95 (P↔K, P↔L, K↔L) | Đề xuất |
|---|---:|---|---|---:|---|---|---|---|
| Baseline | 1,97 | 13,7 / 72,2 | 51, 1 | 33 | 0,98; 2,9 | 0 | 14,4 · 14,2 · 4,2 | Giữ |
| Median 5 | 0,98 | 9,7 / 36,6 | 42, 1 | 66 | 0,95; 3,4 | 1622; 775 | 22,2 · 22,5 · 16,3 | Không |
| Hampel | 1,88 | 13,6 / 42,3 | 41, 1 | 33 | 0,99; 2,9 | 728; 775 | 16,1 · 18,4 · 5,2 | Không |
| EMA 80 ms | 0,51 | 11,7 / 56,6 | –, **28 pha mất** | 68 | **0,70; 8,4** | 562; 776 | 21,7 · 13,2 · 16,3 | Không |
| One Euro | 0,48 | 9,2 / 62,6 | 67, 0 | **99** | 0,98; 5,7 | 625; 776 | 13,7 · 17,2 · 3,9 | Không |

Coverage và tỷ lệ `unknown` không đổi (0) với mọi phương pháp. Không phương pháp nào có lợi rõ: giảm jitter tổng hợp nhưng làm giá trị theo pha của pipeline thật lệch hơn, làm trễ hoặc làm phẳng cú đá. Giữ landmark gốc.

## H. Bộ dữ liệu đánh giá bóng đá

[`tests/fixtures/football/`](../../fixtures/football/README.md): lược đồ, manifest, validator (`app.tools.dataset`) từ chối đáp án từ model (kể cả Python), video mạng xã hội, nhãn ngoài clip; chỉ số MAE, trung vị, p95, lớn nhất, mốc pha, pha thừa/thiếu, false accept/reject, coverage, tỷ lệ đo được và `unknown` theo điều kiện; không có nhãn → `NOT EVALUATED`.

| Loại | Số |
|---|---:|
| Mục tổng hợp (đáp án giải tích, không qua engine) | 13 |
| Clip video có giấy phép, chưa gán nhãn | 5 |
| Trong đó bóng đá (Army All-Star Soccer Tour, public domain) | 2 |
| Video có người gán nhãn | 0 |
| Video HLV duyệt | 0 |

Ba clip punt là bóng bầu dục Úc (CC BY 2.5 AU). Engine khớp góc tổng hợp độc lập trong 0,1°. Video: `NOT EVALUATED`. Thiếu: ánh sáng yếu, nhòe, góc chéo, hai chân, nhiều cú sút, nhãn mốc pha/chạm bóng. Nguồn đề xuất (chưa tải, chưa kiểm giấy phép): CMU Motion Capture. Không YouTube/TikTok.

## I. Engine chuyển động Dart ([ADR-029](../../../docs/DECISIONS.md#adr-029))

- `frontend/lib/features/motion/domain/`: PoseSequence v1 (kiểm chặt, cùng luật P13-01), hình học pixel, góc, metrics và coverage, pha `kick_leg_speed` v0, độ tin cậy v0. `application/`: một clip hoặc hai clip lần lượt (chân thuận chỉ của người dùng), hủy có chốt ở từng bước, sau khung cuối và trước khi trả; chạy trong isolate, hủy giết isolate giữa phép tính (`motion_isolate.dart`, không có trên web). Đầu ra đúng `ClipMotion` và `arty.pose_motion` v1. Không widget, plugin, HTTP hay pipeline nào dùng.
- Parity ([ca dùng chung](../../contract/motion_cases.v1.json.gz), 40 ca + 2 phiên hai clip + 2 từ chối; dung sai định trước: góc ≤ 0,1°, còn lại trùng, không bỏ trường nào): **16.822 số góc, lệch lớn nhất 0,0°**, mọi ca đạt. Đột biến thử (làm tròn coverage 3 số) làm 11 ca đỏ. Dart chặt hơn Python ở chỗ không tự đổi chuỗi thành số.
- Test Dart 82/82 (parity, parsing, hủy, isolate, kiến trúc).
- Thời gian phân tích trên khung xương tổng hợp (ms, trung vị 5 lần; `tool/motion_benchmark.dart`; không phải trích pose):

Các cột ghi **JIT / AOT / emulator** (laptop `dart run` / laptop `dart compile exe` / `flutter drive --profile` trên emulator x86_64). Phân tích gồm chuyển toạ độ, góc, coverage, pha; chưa gồm đọc JSON hay độ tin cậy.

| Clip | Phân tích | Độ tin cậy | Đọc + kiểm JSON | Ghi JSON kết quả |
|---|---:|---:|---:|---:|
| 3 s @30 (90 khung) | 1,9 / 0,5 / 4,0 | 10,1 / 1,7 / 8,2 | 4,4 / 1,5 / 4,3 | 5,2 / 3,0 / 4,4 |
| 12 s @30 (360 khung) | 4,0 / 2,9 / 10,0 | 21,0 / 16,4 / 55,8 | 7,0 / 5,4 / 15,2 | 12,2 / 11,0 / 27,4 |
| 30 s @30 (900 khung) | 11,9 / 6,0 / 24,5 | 48,9 / 45,1 / 100,3 | 14,3 / 14,4 / 46,9 | 29,1 / 28,8 / 48,2 |
| 60 s @30 (1800 khung) | 49,4 / 19,2 / 77,8 | 109,8 / 67,0 / 153,5 | 68,4 / 66,3 / 128,0 | 53,3 / 54,2 / 76,4 |
| 12 s @60 (720 khung) | 8,5 / 10,2 / 10,1 | 47,3 / 27,8 / 41,0 | 9,0 / 11,0 / 17,3 | 24,1 / 20,7 / 22,7 |

Phiên 12 s + 3 s lần lượt: 3,7 / 3,3 / 4,1 ms; chạy trong isolate (gồm tạo isolate và chuyển dữ liệu): 15,9 / 10,6 / 67,1 ms. RSS đỉnh trên laptop: JIT 295,9 MiB (gồm VM), AOT 120,4 MiB; emulator không đo bộ nhớ. Số đủ: [prompt13-dart-engine.json](benchmarks/prompt13-dart-engine.json). Không so sánh giữa ngôn ngữ; đây không phải thời gian trên điện thoại.

## J. Hồi quy và kiểm thử

Chạy trên laptop ở mã cuối. Docker không gắn được ổ D: từ đợt đổi phân vùng ngày 24/12, nên các lệnh Docker chạy trên bản sao mã tạm ở ổ C: (cùng nội dung; không commit). Log đỏ/xanh ở `logs/prompt13-*`.

| Bộ kiểm tra | Lệnh | Kết quả |
|---|---|---|
| Backend: Ruff, Pyright strict, pytest unit và integration trong stack dùng một lần; thư viện worker | `scripts/test_backend.py` | 844 PASS, 16 SKIP; worker 19 PASS |
| Backend trên host (không NumPy, như CI) | `pytest -m "not integration"`, Ruff, Pyright | 302 PASS, 29 SKIP; sạch |
| Smoke stack dev, cách ly test | `smoke_backend_stack.py`, `verify_test_isolation.py` | 13/13; 17/17 (lần đầu lỗi vì test stack thiếu `tests/fixtures`, đã sửa) |
| Image khớp `uv.lock`, thư viện, mã | `verify_image_lock.py`, `audit_native_libs.py`, `verify_image_source.py` | PASS (api, worker) |
| Suy luận thật trong image worker, mạng tắt | `smoke_pose_inference.py`, Lite và Full | PASS |
| Harness | `node --test`, `unittest tests/harness` | 13 PASS; 75 PASS (gồm 29 ca validator benchmark) |
| Flutter | `analyze`, `dart format`, `test`, `tool/verify_runtime_validation.dart` | sạch; 1419 PASS, 1 SKIP (gồm 82 test engine); PASS |
| Web debug + release | `flutter build web` vào `build/web-*-p13`, `check_release_build.py` | ALL CHECKS PASSED |
| APK release của app | `flutter build apk --release`, đọc nội dung | không spike, MediaPipe, libyuv, model, video, `INTERNET`, engine motion; quyền `ACCESS_NETWORK_STATE`, `WAKE_LOCK`; còn đúng một URI thư viện `package:device_preview/src/binding/binding.dart` trong `libapp.so`, không có chữ nào của toolbar hay gallery |
| Spike instrumentation (emulator, tắt mạng) | `am instrument`, nhiều lượt | mã cuối: 14/14 Kotlin, 14/14 libyuv, 3/3 đổi màu, ổn định PASS; frame parity 6/6 |
| SPEC-002 trên emulator (APK debug) | `flutter drive` probe, hủy, luồng video | tất cả đạt (bộ đếm 24, 10, 15) |
| Engine Dart trên emulator (profile) | `motion_engine_benchmark_test.dart` | PASS |
| Tài liệu | `check_docs_consistency.py` | 22/22 |

Không chạy: điện thoại thật, iOS, ARM64, Safari, TalkBack/VoiceOver (Owner hoãn). CI trên GitHub không chạy instrumentation Android.

## K. Rust

Không có Rust trong Prompt 13 và không đề xuất thêm. Ở spike (emulator, benchmark release đã commit của Prompt 12, clip 60 s Lite + libyuv): inference MediaPipe 64%, giải mã MediaCodec 28%, tiền xử lý 5% (trong đó đổi màu libyuv khoảng 2%), các bước khác của ARTY dưới 1%, vòng lặp khoảng 3%. Hai phần lớn nằm trong thư viện C++/phần cứng; viết lại bằng Rust không đụng được. Engine chuyển động Dart chỉ tốn vài chục mili giây cho 60 s video, so với hàng chục giây của pose. Chưa có số trên ARM64 thật nên chưa thể xếp thứ tự tối ưu cho điện thoại.

**Kết luận: KEEP CURRENT STACK.** Nếu cần nhanh hơn: thử delegate GPU/số luồng của MediaPipe và đường giải mã sang Surface trên máy thật (đề xuất, chưa làm).

## L. Giới hạn còn lại

- Chỉ emulator x86_64 và laptop. Thiết bị thật, iOS, ARM64, nhiệt, pin: hoãn.
- Chưa có nhãn: không biết độ chính xác thật của góc hay pha; `arty.reliability` là thử nghiệm.
- Telemetry: chỉ spike; app chưa có MediaPipe; chưa bắt gói tin; bản có `INTERNET` chưa thử.
- HDR ở bản Python (server) chưa tone mapping, chưa từ chối.
- Bộ nhớ sau vài chục lượt không tăng, chưa đủ để kết luận không rò rỉ.

## M. Chạy lại

```powershell
# Python (trong backend/)
uv run pytest -m "not integration"; uv run --no-project python ../scripts/test_backend.py
python -m tests.support.reliability_eval --out r.json [--set tên=thư_mục_pose]   # trong image worker
python -m tests.support.stabilization_eval --out s.json [--set tên=thư_mục_pose]
python -m tests.support.motion_cases ../tests/contract/motion_cases.v1.json.gz --licensed tên=pose.json
uv run python -m app.tools.dataset check ../tests/fixtures/football/dataset.json

# Flutter (trong frontend/)
flutter test test/motion
dart run tool/motion_benchmark.dart
flutter drive --profile --driver=test_driver/integration_test.dart --target=integration_test/motion_engine_benchmark_test.dart -d emulator-5554

# Android spike (từ repo, emulator tắt mạng)
cd frontend/android; ./gradlew :pose_spike:assembleReleaseAndroidTest -Party.poseSpike=true -Party.spikeRelease=true -Party.spikeBackend=true -Party.spikeFixtures=<clip>
uv run --no-project python scripts/spike_bench.py --apk <APK> --out <thư_mục trống> --label release --clips <danh sách> --pairs real_punt_loop_12s.mp4+real_punt.mp4 --hevc-main10 real_punt_hevc10.mp4
```

Fixtures: `scripts/prepare_pose_fixtures.py` (clip có giấy phép, gồm `real_punt_hevc8` mới), `python -m tests.support.device_clips <thư mục>` (clip biên, file lỗi, 10-bit, HLG), `--bench` (clip không người).
