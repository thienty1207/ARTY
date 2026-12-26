# SPEC-003 · Prompt 14: toàn vẹn dữ liệu, độ tin cậy theo FPS, công cụ gán nhãn, đội agent

Báo cáo của Prompt 14 (25/12/2026, UTC+7), nối tiếp [báo cáo Prompt 13](prompt13-report.md). Số đo cũ giữ nguyên làm lịch sử; đính chính có ngày ở [mục C](#c-xác-minh-lại-prompt-13-và-benchmark).

| Mục | Nội dung |
|---|---|
| Phiên bản | Nhánh `main`, nền `8384b0fe9fcba277b2f60d2761c82dcb09b00006` (Prompt 13.5) cộng các commit của Prompt 14 ([Handoff log](../../../docs/STATUS.md#handoff-log)) |
| Phạm vi | SPEC-003 và công cụ của đội agent: W16–W24, A1–A3, lỗi cùng loại (P14-xx), benchmark, hợp đồng Python/Dart, độ tin cậy theo FPS, công cụ gán nhãn, bộ dữ liệu, đánh giá, hiệu năng, HEVC/HDR, telemetry |
| Ngoài phạm vi | Rust, giao diện app, tích hợp pipeline vào app, điểm số, AI Coach, S004, deploy, đổi model mặc định, bật telemetry |
| Môi trường | Windows 11 Pro, AMD Ryzen 5 5500U, RAM 15,3 GB. Python 3.14.11, mediapipe 1.4.0, av 19.1.0, numpy 2.5.5. Flutter 3.50.3 / Dart 3.14.3. Claude Code 2.1.358. Emulator `Medium_Phone_API_37.0` (x86_64, tắt mạng) |
| Dữ liệu | Khung xương và video tổng hợp; video công khai có giấy phép ([fixtures](fixtures/README.md), [bộ dữ liệu](../../fixtures/football/README.md)). Không video cá nhân |
| Trạng thái SPEC | `IN_PROGRESS` |

Điện thoại Android thật, iPhone, Xcode/iOS, Safari, TalkBack/VoiceOver, nhiệt, pin, benchmark ARM64: **DEFERRED BY OWNER / NOT RUN**.

## A. Lỗi đã tái hiện và sửa

| ID | Mức | Nguyên nhân gốc | Đỏ (trước sửa) | Xanh (sau sửa) | Commit |
|---|---|---|---|---|---|
| W16 | Cao | `spike_bench.py` tin những gì lượt đo tự khai: file pose thiếu, hỏng, của phiên khác hay sai số khung vẫn qua | [167 test, 129 không đạt](logs/prompt14-w16-red.txt) (520 fail, 18 error, tính cả subtest) | [167/167; 12/12 đột biến bị bắt](logs/prompt14-w16-green.txt) | `b78cdf6` |
| A2 (thuộc W16) | Cao | Lượt được mong đợi là lỗi không bị kiểm `wall_ms`: −1, 0, `null` đều PASS | như trên | như trên | `b78cdf6` |
| A3 | Trung bình | Thống kê benchmark không có test với đáp án độc lập | đột biến như trên | trung vị, min, max, p95, nhóm, đơn vị đều có đáp án viết tay | `b78cdf6` |
| W17 | Cao | Bộ đọc chỉ kiểm cấu trúc, không kiểm giá trị, cờ, số người và thời gian có khớp nhau: gối visibility = presence = 0 ở 78/78 khung vẫn ra 170,003° `measured` | [Python 103, Dart 85 test đỏ](logs/prompt14-w17-w18-red.txt) (gồm W18) | Python 931, Dart 319 đạt; cùng mã lỗi hai ngôn ngữ | `e74b3e2` |
| W18 | Cao | Một ID hoặc một mốc chạm bóng tới được cả hai clip của phiên; isolate không kiểm phiên | như trên | như trên | `e74b3e2` |
| P14-01 | Trung bình | Tài liệu kết quả ghép được `pose` với `motion`, phép đo hoặc pha của clip khác | 12 test đỏ | như trên | `e74b3e2` |
| W19 | Cao | Nhãn và dự đoán gắn với mục bằng tên file và vị trí: nhãn tổng hợp trên video có giấy phép cho `video.status = EVALUATED` | [log](logs/prompt14-w19-w20-p14-02-red.txt) | hợp đồng `arty.evaluation_dataset` v2 và `arty.prediction_set` v1, gắn bằng checksum | `9277399` |
| W20 | Trung bình | Phép đo trùng khóa: lấy bản đầu, `total_differences` = 0 | [21 test đỏ](logs/prompt14-w19-w20-p14-02-red.txt) | so sánh thành `valid: false`, tổng `null`, mã thoát 1 | `9277399` |
| P14-02 | Trung bình | `motion` trong tài liệu tự mâu thuẫn được (`measured` không có giá trị, coverage sai mẫu số, pha lặp…) | [54 test đỏ](logs/prompt14-w19-w20-p14-02-red.txt) | 1.125 test backend đạt; QA còn tìm thấy P14-07, sửa ở dưới | `9277399` |
| A1, P14-03 | Trung bình | `.dockerignore` chỉ bỏ rác ở gốc build context, nên cache và `.env` trong thư mục con lọt vào image; phép kiểm nguồn image bỏ qua đúng những file đó ở cả hai phía nên không thấy | [45 file rác trong context](logs/prompt14-a1-context.txt) | 0 file rác, context 142 file theo dõi; QA dựng 171 file bẫy bằng Docker thật, 34/34 đột biến bị bắt | `f0ae5b6` |

### Lỗi cùng loại tìm thấy khi rà soát (Phase B12)

QA rà `spike_bench.py`, các công cụ trong `backend/app/tools/`, ba module pose/motion/analysis, engine Dart và mã Kotlin của spike. Mọi lỗi dưới đây đều tái hiện được trước khi sửa.

| ID | Mức | Lỗi | Kết quả sau sửa |
|---|---|---|---|
| P14-04 | Cao | `spike_bench.py` nhận file pose mà bộ đọc từ chối (0 người, kích thước âm, ngưỡng 7, thời gian lùi, cờ sai…) | từ chối, nêu file và trường; 60.000 tài liệu fuzz: không tài liệu nào bộ đọc từ chối mà script nhận |
| P14-05 | Cao | Các lượt của cùng clip và model được gộp dù khác checksum model, ngưỡng, cỡ hình | mọi lượt phải khớp model, ngưỡng, số người, cỡ hình, decoder, mốc khung |
| P14-06 | Cao | So sánh parity khớp 0 khung, hoặc hai clip không có người, vẫn `valid: true` | `valid: false` với `no_matched_frames` hoặc `no_landmark_compared` |
| P14-07 | Cao | `motion` mâu thuẫn với `pose` cạnh nó: thời điểm ngoài clip, coverage 100000/100000 trên 78 khung, giá trị ở khung không có người, thiếu chuỗi | bộ đọc tính lại khung, số đếm và trung vị từ pose; 7.500 tài liệu engine Python và 4.000 tài liệu Dart hợp lệ đều được nhận |
| P14-08 | Nhỏ | Độ nghiêng thân −179° và 179° báo lệch 358° | 2° |
| P14-09, P14-11 | Nhỏ | Lượt bị từ chối vẫn để lại báo cáo cũ nói đạt; đường dẫn sai gây traceback | từ chối rõ ràng, mã thoát 2, không còn báo cáo cũ |
| P14-10 | Nhỏ | Một video khai thành hai mục với nhãn trái nhau được tính hai lần | từ chối |
| P14-12 | Nhỏ | Lượt đo plan/2 thiếu `coverage` vẫn qua | bắt buộc |
| P14-13 | Nhỏ | Khung dump của lượt trước có thể xác minh cho bản build sau | xem [mục I](#i-hiệu-năng) |
| P14-14 | Nhỏ | Độ trễ khi làm mượt đo ở chân phải kể cả khi sút chân trái hoặc đứng yên | đo ở chân sút, không sút thì `null` |
| P14-15 | Nhỏ | Thư mục có tên như file rác bị Docker bỏ nhưng phép kiểm nguồn vẫn đếm | hai bên khớp nhau |
| P14-16 | Nhỏ | Số vượt 64 bit và nửa ký tự Unicode: Python và Dart phán khác nhau | cùng phán quyết; Dart còn hết lỗi tràn số khi trừ hai mốc thời gian |
| P14-17 | Cao | Do bản sửa P14-11 gây ra, QA bắt được trước khi push: gõ nhầm `--out` xóa mất file nhãn hoặc video | chỉ thay file đọc được là báo cáo cũ của đúng công cụ đó |

Đỏ/xanh của đợt này: Python 74 test đỏ rồi xanh, Dart 13, harness 138 lỗi rồi xanh. Lượt chạy cuối: backend 1.258 đạt, 16 bỏ qua (cần av/cv2/mediapipe); Dart `test/motion` 338 đạt; harness Python 233 đạt.

**CI đỏ một lần** (run 51802292906 trên `3bc64c7`): test JSON lồng 100.000 cấp chờ đúng một câu báo lỗi, nhưng Linux có stack C lớn hơn nên đọc được file rồi từ chối bằng câu khác. Lỗi ở test, không ở sản phẩm; test giờ nhận cả hai câu và có ca riêng ép `RecursionError`.

Quy tắc và mã lỗi: [hợp đồng](contracts/README.md); ca dùng chung cho hai ngôn ngữ: [120 ca](../../contract/pose_input_cases.v1.json) (81 từ chối, 39 nhận).

## C. Xác minh lại Prompt 13 và benchmark

### C1. Bằng chứng Prompt 13

Tính lại từ dữ liệu từng lượt: 168 lượt ghi nhận = **156 lượt thành công + 12 lượt HEVC Main10 bị từ chối đúng như dự kiến**. Không phải 168 lần suy luận thành công. Mọi trung vị, min, max và n trong bảng tổng hợp khớp dữ liệu từng lượt.

| Nhóm bằng chứng | Có | Thiếu | Phân loại |
|---|---|---|---|
| Benchmark Android release | kế hoạch, 168 lượt, tổng hợp, SHA-256 APK/model/clip | file pose của từng lượt (`plan/1` không ghi) | xác minh một phần: validator mới trả `UNVERIFIED`, không phải `PASS` |
| Benchmark Python, engine Dart | tổng hợp | dữ liệu từng lượt | chỉ có tổng hợp |
| Parity pose và khung hình | số so sánh, chạy lại ra kết quả y hệt | – | đủ để lặp lại |
| Độ tin cậy, làm mượt | kết quả, mã sinh có hạt giống | – | đủ để lặp lại |

**Đính chính 26/12/2026** (file cũ giữ nguyên):

- `prompt13-android-release-verdict.json` ghi `PASS` do script cũ. Với quy tắc hiện tại (`b78cdf6`, `plan/2`), phiên đó là `UNVERIFIED` vì không có file pose để đối chiếu. Số đo thời gian không đổi.
- `prompt13-stabilization.json` đo độ trễ ở chân phải cả khi đứng yên. Đo đúng chân sút (`2b86f4e`) thì độ trễ của baseline, median và Hampel là 0 ms, One Euro 42 ms, EMA 68 ms. Lý do giữ landmark gốc không đổi vì không dựa vào cột này.

### C2. Benchmark release mới

168/168 lượt hợp lệ, 56 dòng, 0 vấn đề, `PASS` theo `plan/2`: 156 lượt thành công, 12 lượt Main10 bị từ chối như dự kiến. Kế hoạch được ghi trước khi đo. Mỗi file pose có SHA-256 khớp `bench.json`. Khác Prompt 13: APK mặc định, **không đăng ký backend telemetry** (Prompt 13 bật backend đối chứng khi đã tắt mạng). [Kế hoạch](benchmarks/prompt14-android-release-plan.json) · [từng lượt](benchmarks/prompt14-android-release-runs.json) · [tổng hợp](benchmarks/prompt14-android-release.csv) · [kết luận](benchmarks/prompt14-android-release-verdict.json).

Lite + libyuv, giây, trung vị [min–max] của 3 lượt:

| Clip | Prompt 12 | Prompt 13 | Prompt 14 | Lệch Prompt 13 | Ngưỡng | Mức đạt |
|---|---:|---:|---:|---:|---:|---|
| 3,2 s | 4,546 | 4,699 | **4,593** [4,575–4,606] | -0,107 (-2,3 %) | ≤5 / ≤3 | cơ bản |
| 12 s | 15,641 | 15,835 | **16,023** [15,971–16,261] | +0,187 (+1,2 %) | ≤18 / ≤12 | cơ bản |
| 30 s | 38,346 | 39,108 | **39,146** [37,697–39,230] | +0,038 (+0,1 %) | ≤45 / ≤30 | cơ bản |
| 60 s | 77,124 | 80,191 | **77,043** [76,214–77,367] | -3,148 (-3,9 %) | ≤90 / ≤60 | cơ bản |

Clip 60 s còn lại: Lite + Kotlin 104,234 s, Full + libyuv 82,435 s, Full + Kotlin 109,190 s. Chênh giữa lượt nhanh và chậm nhất của cùng một tổ hợp: trung vị 4.1 %, cao nhất 66.5 %. Mức chênh với Prompt 13 nằm trong khoảng dao động này nên **không kết luận nhanh hơn hay chậm hơn**. Emulator x86_64 không nói gì về điện thoại ARM64.

## D. Python và Dart

Bảng quy tắc và mã lỗi chung: [hợp đồng](contracts/README.md). Hai ngôn ngữ chạy cùng 135 ca đầu vào sai/đúng và 41 ca chuyển động; góc lệch lớn nhất 0,0° trên 17.368 số. Các tài liệu cũ không bị sinh lại để che khác biệt: chỉ thêm ca mới, ca cũ so sánh bằng nhau.

## E. Độ tin cậy theo FPS

Chi tiết: [prompt14-fps.md](reliability/prompt14-fps.md). Tiêu chí viết và khoá bằng SHA-256 **trước** khi có kết quả.

- **Vì sao 60 fps bị loại nhiều hơn 30 fps:** luật v0 dịch thử mỗi khung một cách độc lập 0,02 chiều dài thân. Ở 60 fps, cú dịch đó tạo ra tốc độ hông giả 2,4 thân/giây, gần bằng tốc độ chạy đà thật (2,0), nên cắt đứt pha chạy đà và cả 7 giá trị của pha đó thành "không rõ". Lỗi không tăng đều theo FPS: 120 fps không mất.
- **Ba phương pháp mới đều không đạt đủ tiêu chí**, nên giữ v0:

| Trên 92 clip giữ riêng | v0 | A: nhiễu theo ms | B: cửa sổ thời gian | C: thống kê bền |
|---|---:|---:|---:|---:|
| Loại dù đúng | 21,4 % | 28,6 % | 14,8 % | 10,0 % |
| Giữ dù sai trên 10° (giới hạn 11,25) | 9 | 30 | 19 | 18 |
| Chênh giữa các FPS (giới hạn 4,8 điểm) | 9,6 | 3,9 | 4,3 | 8,9 |
| Giữ đúng ở cú vung nhanh | 81 | 84 | 75 | 95 |

- **Khoảng lệch 23,037° giữa Lite và Full ở gối phải:** hai model đặt gối và cổ chân ở chỗ khác nhau trong cùng hai khung hình (lệch 10,8° và 35,3°). Ranh giới pha không gây ra. Chưa biết model nào đúng: cần người gán nhãn ở 2433–2533 ms.
- **P14-18:** góc nghiêng thân trừ nhau không quấn qua 180° trong luật tin cậy; đã sửa ở Python và Dart. Kết quả v0 trên mọi dữ liệu cũ không đổi.
- Sai lệch với kế hoạch: phần giữ riêng chạy hai lần, vì lần đầu lộ lỗi ở mã tính đáp án (thiếu ngưỡng chạy đà 300 ms). Lựa chọn tham số không đổi và không phương pháp nào đạt ở cả hai lần.

## F. Công cụ gán nhãn

Công cụ nội bộ, không thuộc app: mở clip, xem từng khung theo PTS thật, phát/dừng, đánh dấu pha và chạm bóng, đặt điểm khớp, tính 7 góc 2D, hoàn tác, lưu nháp, kiểm trước khi xuất. File xuất nhập thẳng được vào bộ dữ liệu v2. Security rà soát: trang web khác hay máy khác không điều khiển được server; bốn lỗi nhỏ quanh tên file, thư mục và container đã sửa. Chạy:

```
uv run --no-project python scripts/prepare_annotation.py <mã clip> --annotator annotator-a
```

- Giải mã trong container không mạng; server chỉ nghe `127.0.0.1`, có mã phiên, kiểm Host/Origin, CSP. Nhãn nằm ở `.annotations/` (Git bỏ qua).
- Hai người gán nhãn độc lập: chế độ gán nhãn không hiện kết quả model hay đáp án người kia. Lệnh `compare` báo lệch mốc và góc, ghi `disputed` khi vượt ngưỡng thử nghiệm.
- **Chưa có người thật nào gán nhãn.** Nhãn thử khi kiểm công cụ đã xoá.

## G. Bộ dữ liệu

| | Prompt 13 | Prompt 14 |
|---|---:|---:|
| Mục tổng hợp | 13 | 13 |
| Clip có giấy phép | 5 | 5 |
| Nhóm cú đá độc lập từ video (bóng đá) | 3 (2) | 3 (2) |
| Clip có nhãn của người / HLV | 0 / 0 | 0 / 0 |

**Mục tiêu 20–30 cú sút độc lập: chưa đạt.** Đã khảo sát khoảng 40 clip trên Wikimedia Commons (CC0, CC BY-SA, public domain); đa số quay từ khán đài, người sút chỉ cao 20–60 điểm ảnh. Năm clip đủ gần đã được cắt và chạy thử, nhưng quay cầu thủ chuyên nghiệp có tên, trái quy tắc "không dùng video người nổi tiếng" của dự án (Security S1), nên **chưa đăng ký**, chờ owner quyết. Một clip khác có điểm ảnh không vuông (720×576): `cut_clip` trước đây cắt ra hình méo mà không báo, giờ từ chối (P14-21).

Cách hợp lý để đủ số: người lớn đồng ý cho quay, đúng góc máy app hướng dẫn. Công cụ ở mục F đã sẵn sàng để gán nhãn.

## H. Đánh giá

- Tính số đúng (tổng hợp): 1.128 góc, MAE 0,002°, giữ nguyên như commit nền.
- Độ chính xác ngoài đời: **NOT EVALUATED** cho cả nhóm `human` và `coach`, vì chưa có nhãn.
- **P14-22 (mới, chưa sửa):** model có thể bám nhầm người. Chạy Lite trên 5 clip trận đấu nói ở mục G, không clip nào ra pha hay chân sút; ở một clip 50 fps, 70 % khung có "một người" nhưng đó là khán giả. App nên có bước chọn người sút hoặc cảnh báo clip quá xa. Đây là việc của SPEC sau, không làm trong Prompt 14. [Số liệu](benchmarks/prompt14-dataset-pose-coverage.json).

## I. Hiệu năng

Thử trên emulator x86_64, `real_punt` 97 khung, 5 lượt mỗi loại, tổng ms trung vị. **Không thay gì ở mặc định.** Phiên bản khoá là tasks-vision 1.4.0: chỉnh được số luồng, XNNPACK và delegate.

| Thử | Lite | Full | Kết luận |
|---|---:|---:|---|
| Mặc định | 4782 | 4789 | khởi tạo 202/226 ms, suy luận ấm 29 ms/khung |
| 1 / 2 / 4 / 8 luồng | 6196 / 4894 / 4487 / 5366 | 6689 / 5415 / 4789 / 5695 | bỏ: 4 luồng nằm trong dao động của mặc định |
| Tắt / bật XNNPACK | 4544 / 4581 | 4944 / 4956 | bỏ: công tắc không có tác dụng thấy được |
| Chỉ dò một người | 3763 | 4182 | bỏ: mất phát hiện nhiều người, pha lệch tới 333 ms |
| Giải mã đẩy sớm | 4581 | 4907 | bỏ: không nhanh hơn |
| Bộ giải mã phần mềm | 3742 | 4253 | bỏ: chỉ nhanh hơn bộ giải mã của chính emulator |
| GPU delegate | 6856 | 7307 | bỏ ở đây: chạy thật trên GPU ảo của emulator, chậm hơn, lệch tới 32 px. Điện thoại: NOT RUN |

P14-13: khung dump giờ phải ghi đúng build và đúng số khung, thư mục được xoá trước mỗi lượt. [Số liệu](benchmarks/prompt14-android-trials.json).

## J. HEVC, HDR, telemetry, độ ổn định

- Ma trận 33 file: Python và Android cùng loại câu trả lời ở 28. Hai bên cùng từ chối BT.2020, PQ, HLG (P14-23: trước đó Python giải mã chúng với màu sai mà không báo). Khác biệt còn lại, đã ghi: Python đọc được Main10 SDR, MJPEG, ProRes; Android từ chối. [Ma trận](benchmarks/prompt14-input-matrix.json).
- Độ ổn định: mỗi converter một tiến trình, 20 lần mở/đóng, 10 lần lặp, 5 lần xen hai clip, 20 lần huỷ, 5 lần quá hạn. PSS 44,9 → 40,4 MB (Kotlin), 45,1 → 41,2 MB (libyuv); heap Java tăng khoảng 0,3 MB. Một lượt mỗi bên chỉ cho thấy xu hướng, **không chứng minh không rò rỉ bộ nhớ**.
- Telemetry: APK mặc định không có backend và không có quyền `INTERNET`. Cổng riêng tư của ADR-010 vẫn mở, chờ anh quyết.
