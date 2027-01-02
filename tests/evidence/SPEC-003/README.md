# SPEC-003 · Pose Motion

Đợt mới nhất: [báo cáo Prompt 19](prompt19-report.md) (01–02/01/2027), kèm [cú sút](phases/prompt19-kicks.md), [độ chính xác](accuracy/prompt19-accuracy.md), [tốc độ](benchmarks/prompt19-speed.md), [Rust](benchmarks/prompt19-rust.md), [iOS](prompt19-ios-readiness.md), [giao diện](ui/prompt19-person-screens.md).

Trước đó: [báo cáo Prompt 18](prompt18-report.md) (31/12/2026). Prompt 17 (30–31/12/2026): [báo cáo](prompt17-report.md), [chọn người thực hiện, phiên bản 3](subject/prompt17-selection.md), [số liệu MediaPipe gửi đi](privacy/prompt17-usage-reports.json), [màn hình đề xuất](ui/prompt17-person-screens.md).

Trước đó (Prompt 16, chia ba phiên, từ 28/12/2026): [báo cáo Prompt 16](prompt16-report.md), [phạm vi đã duyệt](prompt16-scope.md), [phép đo bảo vệ dữ liệu](privacy/prompt16-privacy.md), [hợp đồng nhãn người thực hiện](subject/prompt16-performer-contract.md), [số nền đếm lại](subject/prompt16-baseline.md), [phép chấm phiên bản 2](subject/prompt16c-evaluation.md) và [thử nghiệm chọn người](subject/prompt16c-selection.md). Đợt trước (Prompt 15, chia ba phiên, 27/12/2026): [báo cáo Prompt 15](prompt15-report.md) và [phạm vi đã duyệt](prompt15-scope.md). Đợt trước (Prompt 14, 25–26/12/2026): [báo cáo Prompt 14](prompt14-report.md). Đợt trước (Prompt 13, 24–25/12/2026): [báo cáo Prompt 13](prompt13-report.md). Đợt trước (Prompt 12, 23–24/12/2026): [báo cáo Prompt 12](prompt12-report.md) và [đính chính](prompt12-report.md#prompt13-errata). Owner đã chọn phương án C của ADR-010. Nội dung bên dưới là báo cáo Prompt 11, giữ nguyên làm lịch sử.

| Mục | Nội dung |
|---|---|
| Ngày | 23/12/2026 (UTC+7) |
| Phiên bản | Nhánh `main`, nền `16af55c` (S002 `DONE`) cộng thay đổi của Prompt 11 phần II; commit ghi trong [Handoff log](../../../docs/STATUS.md#handoff-log) |
| Phạm vi | F13, F15, F18, F26; skill `shooting_basic`; spike [ADR-010](../../../docs/DECISIONS.md#adr-010). Phụ thuộc: SPEC-002 `DONE` |
| Môi trường | Windows 11 Pro, AMD Ryzen 5 5500U (6 nhân, 12 luồng), RAM 15,3 GB. Python trong Docker 29.10.2 (WSL2: 12 CPU, 7,4 GiB), image test ARTY: CPython 3.14.11, mediapipe 1.4.0, av 19.1.0, numpy 2.5.5, pydantic 2.14.4. Android: emulator `Medium_Phone_API_37.0` (x86_64, 4 nhân, 2 GB RAM, chạy ẩn, tắt mạng), `tasks-vision` 1.4.0 |
| Dữ liệu và dịch vụ | Landmark tổng hợp, video tổng hợp và [hai nguồn video công khai có giấy phép](fixtures/README.md). Inference thật bằng MediaPipe; adapter giả chỉ trong unit test. Không gọi AI trả phí, không gửi video đi đâu |
| Trạng thái SPEC | `IN_PROGRESS`: engine và hai spike đã chạy. Tích hợp vào app chờ Owner quyết ADR-010 |

## Kết luận ngắn

- MediaPipe Pose Landmarker chạy **thật** trên video người thật, cả bản Python và spike Android native: 33 landmark, nhận ra khi có hai người.
- So Python với Android: PTS và khung dựng thẳng trùng, khớp lệch khoảng 1% chiều dài thân. So sánh này lộ ra lỗi chọn cú đá trong engine; đã sửa, có test.
- Góc khớp: sai số số học lớn nhất 0,002° trên hình học tổng hợp (S003-T01). Đây là độ đúng của phép tính, không phải độ chính xác trên video.
- Giai đoạn: tìm được đủ bốn giai đoạn ở clip punt thật khi biết chân thuận. Clip đá nhẹ nhìn từ phía trước trả `unknown` (tốc độ cổ chân dưới ngưỡng). Chưa có nhãn chuẩn nên **chưa biết độ chính xác giai đoạn**.
- MediaPipe ghi số liệu sử dụng để gửi về Google và không tắt được: cần Owner quyết trước khi tích hợp.
- Chưa tích hợp vào app, chưa đổi giao diện. Thiết bị thật: `DEFERRED BY OWNER / NOT RUN`.

## Kết quả từng tiêu chí

| ID | Cách kiểm (từ `backend/`, trong image test, `--network none`) | Mong đợi | Thực tế | Kết quả |
|---|---|---|---|---|
| S003-T01 | `pytest tests/unit/test_motion_numerics.py`: 6 góc khớp × khung 16:9, 9:16, 1:1 × 1°, 45°, 90°, 135°, 179°, 180°; bất biến tịnh tiến, co giãn, xoay; độ nghiêng thân | Sai số ≤ 0,1° | Lớn nhất 0,002° (ở 1° và 179°), 0° ở 90° và 180° | **PASS** |
| S003-T02 | `test_motion_numerics.py::test_s003_t02_*`, `test_pose_extract.py` | Không crash, giữ khoảng trống, giảm coverage | Frame mất landmark giữ nguyên chỗ; góc là `null` kèm lý do; dưới 50% coverage thì `unknown`, không bao giờ là 0 | **PASS** |
| S003-T03 | `test_pyav_source.py` (VFR, PTS lệch gốc, xoay 0/90/180/270), `test_motion_phases.py` (24/30/60 fps và VFR); clip thật VFR và xoay, cả Python và Android | PTS tăng, overlay đúng hướng, mốc thiếu bằng chứng là `unknown` | PTS giữ đúng bản ghi; bản xoay cho cùng khung dựng thẳng ở cả hai; thiếu bằng chứng trả `unknown` kèm lý do | **PASS** (mốc chạm bóng: chỉ do người dùng đánh dấu) |

Hồi quy thêm theo Prompt 11:

| Trường hợp | Test | Kết quả |
|---|---|---|
| Model thiếu, rỗng, cụt, sai checksum, variant lạ, lỗi nạp, quá thời gian khởi tạo | `test_pose_model_files.py` | PASS |
| Inference lỗi giữa chừng trả mã `inference_failed` | `test_pose_model_files.py::test_a_failing_inference_gets_a_stable_code` | PASS (Python; Android dùng cùng mã, chưa gây được lỗi thật để thử) |
| Manifest chưa sẵn sàng, rút đồng ý, clip bị từ chối, thiếu chân thuận, metadata sai | `test_analysis_session.py` | PASS |
| Hai clip độc lập (không lẫn identity, chân thuận, landmark), một clip đơn (S028) | `test_analysis_session.py` | PASS |
| Hủy giữa chừng, lỗi nạp model, đóng decoder và model | `test_analysis_session.py`, Android `cancellationTimeoutAndUnknownModelReleaseEverything` | PASS |
| Vector 0, điểm trùng, NaN/Inf, JSON không có NaN | `test_motion_numerics.py` | PASS |
| PTS thiếu, trùng, lùi | `test_pose_extract.py` | PASS |
| File rỗng, giả, cụt, chỉ có âm thanh, quá 60 s, quá 100 MB, AVI, 3GP | `test_pyav_source.py`; Android `badInputsGetStableCodes` (không có ca quá 100 MB và AVI) | PASS |
| Codec máy không giải mã được (HEVC 10-bit trên emulator) | Android `badInputsGetStableCodes` | PASS: `decode_failed`, không crash |
| Nhiều người | `test_motion_phases.py`; clip thật hai người ở cả hai nền tảng | PASS |
| Hợp đồng: schema khớp bản commit, ví dụ đọc và ghi lại được | `test_pose_contract.py` | PASS |
| So sánh Python và Android | `test_pose_parity.py`; [kết quả đo](#python-và-android) | PASS (số đo bên dưới) |

## Inference thật (Python reference)

Số liệu đầy đủ: [`logs/python-real-inference.json`](logs/python-real-inference.json). "Đủ" là tỷ lệ frame có đúng một người trên tổng số frame.

| Clip (nguồn) | Model | Frame | Đủ | Frame nhiều người | Chân đá | Giai đoạn (ms) |
|---|---|---:|---:|---:|---|---|
| `real_single_kick` (U.S. Army, một người, đá nhẹ, nhìn từ trước) | Lite, Full | 18 | 100% | 0 | không xác định | cả bốn `unknown: no_kick_motion` |
| `real_punt` (Commons, đá punt, nhìn ngang) | Lite | 97 | 100% | 0 | phải, suy từ chuyển động | approach 1667–2300 · prep 2300–2433 · swing 2433–2500 · follow 2500–3000 |
| `real_punt` | Full, không biết chân thuận | 97 | 100% | 0 | `unknown: kicking_side_ambiguous` | cả bốn `unknown` |
| `real_punt` | Full, chân thuận phải | 97 | 100% | 0 | phải | approach 1833–2300 · prep 2300–2433 · swing 2433–2467 · follow 2467–2800 |
| `real_punt_vfr` (bỏ 1/3 số frame, giữ PTS) | Lite / Full | 65 | 100% | 0 | phải | Lite: swing `unknown: insufficient_coverage`; Full: swing 2433–2533 |
| `real_punt_rotated` (lưu nằm ngang, metadata xoay 90°) | Lite / Full | 97 | 100% | 0 | phải | khung dựng 1280×720; prep 2300–2433, swing 2433–2467 ở cả hai |
| `real_punt_hevc10` (mã hóa lại HEVC 10-bit) | Lite / Full | 97 | 100% | 0 | phải | đủ bốn; swing 2433–2467 / 2433–2500 |
| `real_two_people` (U.S. Army, hai người gần máy) | Lite, Full | 18 | 11% | 16 | không xác định | cả bốn `unknown: multiple_people` |
| `synthetic_hevc_portrait` (không có người) | Lite, Full | 250 | 0% | 0 | không xác định | cả bốn `unknown: no_person` |

Phân biệt rõ: đã kiểm chứng **model khởi tạo, chạy inference thật và thấy người**. **Chưa** kiểm chứng phân đoạn cú sút (chỉ một clip punt, không có nhãn) và **chưa** biết độ chính xác.

Overlay từ kết quả thật (mặt đã làm mờ; ảnh thu nhỏ còn 540×960): [`overlays/`](overlays/). Credit: U.S. Army video by Staff Sgt. Olivia Lauer, public domain; việc dùng không ngụ ý Bộ Quốc phòng Mỹ xác nhận. Ảnh punt không commit vì nền có người khác.

![Overlay 233 ms](overlays/army-tour_lite_000233ms.jpg)

## Góc khớp

Góc 2D trong mặt phẳng ảnh (thử nghiệm): gối, hông, khuỷu trái và phải; độ nghiêng thân so với phương dọc của ảnh. Chiều rộng và cao được nhân lại đúng tỷ lệ khung trước khi tính. Không phải số đo 3D, không chấm điểm.

| Mong đợi (tổng hợp) | Số ca | Đo được | Sai số lớn nhất |
|---:|---:|---|---:|
| 1° | 18 | 0,998–0,999° | 0,002° |
| 45° | 18 | 45,0° | 0° |
| 90° | 18 | 90,0° | 0° |
| 135° | 18 | 135,0° | 0° |
| 179° | 18 | 179,001–179,002° | 0,002° |
| 180° | 18 | 180,0° | 0° |

Trung vị góc trên clip thật nằm trong log JSON. Không có góc đo tham chiếu nên không kết luận độ chính xác.

## Giai đoạn

Phương pháp `kick_leg_speed` v0 (ngưỡng chọn tay, chưa kiểm định):

- Tốc độ cổ chân so với hông cùng bên, đơn vị chiều dài thân mỗi giây, dùng PTS thật. Trước đó bỏ bước nhảy đúng một frame của gối và cổ chân (chân bắt chéo làm model đổi nhãn).
- Các đợt chuyển động nhanh (từ 70% đỉnh) là ứng viên. Cú đá là đợt có gập gối ngay trước và đưa bàn chân lên cao nhất sau đỉnh; ngang nhau thì lấy đợt đầu. Đợt khác cách từ 1 s mà bàn chân cũng lên gần bằng được coi là `multiple_actions`.
- Approach là lúc hông di chuyển trước khi gối bắt đầu gập; preparation tới lúc gối gập nhiều nhất; swing tới lúc cổ chân nhanh nhất (hoặc mốc chạm bóng người dùng đánh dấu); follow-through tới khi cổ chân chậm lại.
- Không chia đều, không phát hiện bóng, không coi duỗi chân hết cỡ là chạm bóng.

Ba lỗi chọn cú đá tìm thấy khi so hai nền tảng và hai bản mã hóa của cùng clip, mỗi lỗi có test fail trước khi sửa:

1. Một bước chạy đà nhanh bị coi là cú đá (`test_a_fast_running_step_before_the_kick_is_not_the_strike`).
2. Chuyển động nhanh hơn sau cú đá, như lúc tiếp đất, kéo mốc swing đi (`test_a_faster_jump_after_the_strike_does_not_move_it`).
3. Nhiễu làm gối trông như gập lại đúng frame nhanh nhất nên mất swing (`test_a_knee_bent_again_on_the_fastest_frame_keeps_its_backswing`).

Giới hạn quan sát được:

- Ở khoảnh khắc chân đá đi qua chân trụ (nhòe chuyển động), Lite và Full lệch nhau: trên `real_punt`, mốc bắt đầu approach lệch 166 ms, cuối follow-through 200 ms, cuối swing 33 ms. Mốc chạm bóng cần người dùng đánh dấu.
- **Góc theo giai đoạn chưa ổn định.** Trên `real_punt` (chân thuận phải), trung vị góc gối phải trong swing là 108° (Lite, 2 frame) và 131° (Full, 2 frame); góc hông trong approach là 152° và 131° (hai khoảng approach cũng khác nhau). Trung vị cả clip chỉ lệch không quá 5°. Ở 30 fps swing chỉ dài 2–3 frame: chưa dùng số theo giai đoạn để so sánh hay chấm điểm.
- Đá nhẹ nhìn từ phía trước: chuyển động chủ yếu theo chiều sâu, 2D chỉ thấy khoảng 8 lần chiều dài thân mỗi giây (ngưỡng 10) → `no_kick_motion`.
- Clip lặp nhiều cú (đo thời gian) trả `multiple_actions`.

## Python và Android

Spike Android nằm ở [`frontend/android/pose_spike`](../../../frontend/android/pose_spike): chỉ là test instrumentation, không nằm trong app. `MediaExtractor` + `MediaCodec` giải mã ra YUV (không dùng surface), tự chuyển sang ARGB và xoay đúng một lần, model nạp từ buffer đã kiểm SHA-256, một decoder và một model cho mỗi clip, đóng sau mỗi clip. Không có frame nào đi qua platform channel. Góc và giai đoạn do engine Python tính trên landmark của cả hai bên.

Lượt cuối (23/12/2026): **3/3 test PASS** trong 359 s: trích xuất 8 video bằng Lite và Full; 7 đầu vào xấu trả đúng mã; hủy ở frame 5, timeout, model lạ, 8 lần hủy liên tiếp rồi chạy lại được. Số liệu: [`logs/android-parity.json`](logs/android-parity.json).

| Clip | PTS và khung dựng | Frame khác trạng thái (Lite / Full) | Lệch khớp trung vị, p95 (% chiều dài thân), Lite / Full | Lệch góc gối phải trung vị, p95 (°), Lite / Full | Giai đoạn giống (Lite / Full) |
|---|---|---|---|---|---|
| `real_punt` | trùng | 0 / 0 | 1,1; 7,0 / 0,9; 4,8 | 1,4; 11,4 / 1,0; 5,9 | không / có |
| `real_punt_vfr` | trùng | 0 / 0 | 0,9; 5,5 / 0,9; 6,4 | 1,2; 7,3 / 1,2; 7,2 | không / không |
| `real_punt_rotated` | trùng | 0 / 0 | 1,1; 7,1 / 0,8; 5,1 | 1,5; 10,3 / 1,1; 7,7 | không / không |
| `real_punt_loop_12s` | trùng | 1 / 0 | 1,0; 6,9 / 0,8; 5,6 | 1,1; 12,0 / 1,0; 8,7 | có / có |
| `real_punt_loop_60s` | trùng | 16 / 0 | 1,0; 7,5 / 0,9; 5,7 | 1,2; 14,3 / 0,8; 5,6 | có / có |
| `real_single_kick` | trùng | 0 / 0 | 0,3; 1,4 / 0,3; 1,5 | 0,2; 1,0 / 0,3; 1,1 | có / có |
| `real_two_people` (chỉ 2 frame một người) | trùng | 0 / 0 | 0,8; 1,9 / 1,2; 41 | 1,0; 1,7 / 0,4; 0,4 | có / có |
| `synthetic_hevc_portrait` | trùng | 0 / 0 | không có người | không có người | có / có |

Khi giai đoạn khác nhau: preparation và swing lệch tối đa 67 ms; follow-through tối đa 433 ms; approach tối đa 700 ms. Phần lệch lớn nằm ở approach và cuối follow-through, là hai mốc yếu nhất.

Khác biệt về định dạng: HEVC 10-bit đọc được bằng Python, còn spike trên emulator trả `decode_failed`.

## Hiệu năng

### Python reference (Docker trên laptop, CPU, `num_poses=2`)

Mỗi ca một container mới, `--network none`, lặp 2 lần (3 lần với clip 3,2 s); cột "lần cuối" là lần đã nóng. Dữ liệu: [`benchmarks/python-benchmark.json`](benchmarks/python-benchmark.json). **Không phải tốc độ trên điện thoại.**

| Clip | Model | Frame | Init model: lần đầu → lần sau (ms) | ms/frame inference (median, p95) | Giải mã (ms) | Tiền xử lý (ms) | Góc + giai đoạn (ms) | Tổng lần cuối (s) | RSS đỉnh (MiB) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 3,2 s | Lite | 97 | 2128 → 179 | 27,7 / 31,5 | 302 | 59 | 26 | 3,3 | 286 |
| 3,2 s | Full | 97 | 2095 → 231 | 32,5 / 38,2 | 298 | 56 | 28 | 3,9 | 299 |
| 12 s | Lite | 361 | 1911 → 176 | 26,9 / 32,5 | 1135 | 221 | 84 | 11,5 | 299 |
| 12 s | Full | 361 | 1985 → 267 | 34,8 / 41,4 | 1147 | 227 | 97 | 14,5 | 296 |
| 30 s | Lite | 901 | 1934 → 205 | 26,8 / 31,4 | 2880 | 536 | 210 | 28,4 | 313 |
| 30 s | Full | 901 | 2193 → 274 | 32,7 / 38,0 | 2848 | 520 | 216 | 33,9 | 309 |
| 60 s | Lite | 1801 | 1915 → 169 | 27,0 / 30,1 | 5770 | 1047 | 417 | 56,1 | 317 |
| 60 s | Full | 1801 | 1969 → 241 | 32,6 / 36,5 | 5757 | 1038 | 423 | 66,9 | 344 |
| 12 s, `num_poses=1` | Lite | 361 | 2111 → 186 | 15,3 / 19,4 | 1137 | 225 | 86 | 7,2 | 288 |
| 12 s, `num_poses=1` | Full | 361 | 2235 → 236 | 19,9 / 24,5 | 1156 | 220 | 85 | 9,1 | 306 |

Không frame nào bị bỏ qua (`sampling: all_frames`). Chuyển landmark sang kiểu ARTY khoảng 0,24 ms/frame; mở file khoảng 40 ms; RSS trước khi nạp model khoảng 51 MiB. Để phát hiện người thứ hai, `num_poses=2` bắt model tìm người ở mọi frame, tốn thêm khoảng 75% thời gian inference. Lần khởi tạo đầu gồm nạp thư viện native. Điểm nghẽn là inference (khoảng 85–90% tổng thời gian); phần NumPy của ARTY dưới 1%, chưa có lý do dùng Rust ([ADR-022](../../../docs/DECISIONS.md#adr-022)).

### Spike Android (emulator, `num_poses=2`)

Một lượt mỗi clip trong một tiến trình, sau khi khởi động nguội. Dữ liệu: [`benchmarks/android-emulator-timings.json`](benchmarks/android-emulator-timings.json). **Emulator x86_64 không phải điện thoại; không so với cột laptop như tốc độ máy.**

| Clip | Model | Frame | Init model (ms) | ms/frame inference (median nóng) | Giải mã (ms) | YUV→ARGB (ms) | Inference (ms) | Tổng (s) | PSS trước → đỉnh (MiB) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 3,2 s | Lite | 97 | 168 | 32,4 | 1042 | 1988 | 3139 | 6,5 | 83 → 134 |
| 3,2 s | Full | 97 | 205 | 36,6 | 1154 | 1957 | 3611 | 7,1 | 72 → 163 |
| 12 s | Lite | 361 | 160 | 31,1 | 4028 | 7225 | 11396 | 23,1 | 81 → 137 |
| 12 s | Full | 361 | 184 | 36,6 | 3927 | 7239 | 13064 | 24,8 | 92 → 163 |
| 60 s | Lite | 1801 | 169 | 32,5 | 19878 | 36423 | 58002 | 115,6 | 85 → 151 |
| 60 s | Full | 1801 | 182 | 35,4 | 19915 | 35573 | 63394 | 120,2 | 59 → 163 |

Giải mã và chuyển màu (viết tay, chưa tối ưu) chiếm gần một nửa thời gian.

## Model

[Registry](../../../backend/app/modules/pose/model_registry.json) là nguồn duy nhất; app và công cụ chỉ nạp đúng file khớp dung lượng và SHA-256. Weights không commit. Chuẩn bị: `uv run --no-project python scripts/prepare_pose_models.py`.

| Variant | Phiên bản | Dung lượng (byte) | SHA-256 | Giấy phép model / SDK | Nguồn |
|---|---|---:|---|---|---|
| Lite | `float16/1` | 5 777 746 | `59929e1d1ee95287735ddd833b19cf4ac46d29bc7afddbbf6753c459690d574a` | Apache-2.0 / Apache-2.0 | [litert-community](https://huggingface.co/litert-community/MediaPipe-PoseLandmarker-Lite) (ghim revision), bản gốc Google trùng từng byte |
| Full | `float16/1` | 9 398 198 | `4eaa5eb7a98365221087693fcc286334cf0858e2eb6e15b506aa4a7ecdcec4ad` | Apache-2.0 / Apache-2.0 | [litert-community](https://huggingface.co/litert-community/MediaPipe-PoseLandmarker-Full) (ghim revision); bản Google cùng hai `.tflite` |

Giấy phép theo model card BlazePose GHUM 3D ([liên kết](https://storage.googleapis.com/mediapipe-assets/Model%20Card%20BlazePose%20GHUM%203D.pdf)). Chưa chọn model mặc định cho sản phẩm. Lỗi nạp, file sai và quá thời gian khởi tạo đều có mã lỗi; hủy và giải phóng được test ở cả hai bản.

## Quyền riêng tư: MediaPipe gửi số liệu sử dụng

MediaPipe Tasks 1.4.0 có bộ ghi số liệu sử dụng gửi về Google ([thông báo của Google](https://developers.google.com/edge/mediapipe/solutions/privacy)), API không có tùy chọn tắt.

Quan sát trên spike Android (emulator tắt mạng, APK test đã gỡ quyền `INTERNET`):

- Mỗi lượt chạy lưu sự kiện vào cơ sở dữ liệu `com.google.android.datatransport.events` của app và lên lịch gửi tới `firebaselogging.googleapis.com` (thấy trong logcat). Lượt này không gửi được vì không có quyền và mạng.
- Đã xem 90 sự kiện (5,4 KB, giải mã protobuf không có schema): tên package, phiên bản thư viện, loại solution và số đo thời gian, số frame. Không thấy ảnh, landmark hay tên file.
- Bỏ thư viện gửi (`-Party.spikeNoTelemetry=true`) làm inference lỗi: `NoClassDefFoundError: CCTDestination`.
- App sẽ cần `INTERNET` cho các tính năng sau, khi đó số liệu này được gửi đi. Cách xử lý nằm trong [ADR-010](../../../docs/DECISIONS.md#adr-010).

Python: CLI từ chối chạy khi máy còn đường mạng mặc định (`--network none`). Nếu sau này chạy trên server thì worker phải bị chặn đường ra Internet.

## ADR-010: khuyến nghị (chờ Owner quyết, vẫn `Proposed`)

Khuyến nghị **C (hybrid, ưu tiên trên máy)**: pose trên máy bằng MediaPipe Tasks, engine chuyển động viết bằng Dart và kiểm parity với Python, Python giữ làm bản tham chiếu và fallback server về sau khi có consent. Bảng so sánh A/B/C, điều kiện và điểm Owner cần quyết: [ADR-010](../../../docs/DECISIONS.md#adr-010).

## Lỗi, cảnh báo và giới hạn

- **Chưa có video sút bóng đá mạnh, có nhãn.** Clip punt là bóng bầu dục Úc (đá vào bóng đang rơi), clip bóng đá là đá nhẹ. Phân đoạn cho `shooting_basic` chưa được kiểm chứng.
- Không có góc hay mốc giai đoạn tham chiếu, nên chưa biết độ chính xác trên video.
- Một pose trả về không chứng minh chỉ có một người: nền clip punt có người khác nhỏ, model vẫn trả một người.
- Chỉ 2D: góc phụ thuộc hướng máy; chuyển động theo chiều sâu gần như không đo được. Không đo lực, tốc độ thật hay khoảng cách.
- Video quay chậm (slow motion) có PTS giãn nên tốc độ thấp hơn thật và có thể rơi vào `no_kick_motion`.
- Không phát hiện mirrored (quay gương); không suy chân thuận của clip mẫu từ người dùng.
- Phân đoạn là heuristic thử nghiệm, chưa được HLV duyệt; không dùng để chấm điểm.
- Spike Android: chưa đọc HEVC 10-bit; chưa từ chối pixel không vuông như Python (`unsupported_pixel_aspect`); chuyển YUV→ARGB chưa so từng pixel với FFmpeg (chỉ so qua landmark).
- Thiết bị thật, nhiệt, pin, iOS: `DEFERRED BY OWNER / NOT RUN`. Số đo emulator không phải tốc độ điện thoại.

## Chạy lại

Từ thư mục gốc repo (PowerShell). Image test có sẵn sau `uv run --no-project python scripts/test_backend.py`.

```powershell
uv run --no-project python scripts/prepare_pose_models.py
uv run --no-project python scripts/prepare_pose_fixtures.py

# Test SPEC-003, không mạng
docker run --rm --network none -v "${PWD}/backend:/src:ro" -v "${PWD}/tests/contract:/contract:ro" -e ARTY_OPENAPI_CONTRACT=/contract/openapi.json -w /src arty-test-check:local pytest -p no:cacheprovider -m "not integration" tests/unit

# Inference thật và overlay, kết quả ra <out>
docker run --rm --network none -v "${PWD}/backend:/src:ro" -v "${PWD}/models/pose:/models:ro" -v "${PWD}/tests/fixtures/pose/generated:/fx:ro" -v "<out>:/out" -w /src arty-test-check:local python -m app.tools.pose_spike --single /fx/real_punt.mp4 --i-have-rights --dominant-foot right --variant lite --models /models --out /out/python.json --timings /out/timings.json --overlay /out/overlay

# Spike Android: <videos> là thư mục video đưa vào APK test; file bad_<mã>__tên phải bị từ chối đúng mã
# (trên emulator đặt real_punt_hevc10.mp4 thành bad_decode_failed__hevc10_main10.mp4)
cd frontend/android
./gradlew.bat -Party.poseSpike=true "-Party.spikeFixtures=<videos>" :pose_spike:assembleDebugAndroidTest
adb shell "svc wifi disable; svc data disable"
adb install -r -t ../build/pose_spike/outputs/apk/androidTest/debug/pose_spike-debug-androidTest.apk
adb shell am instrument -w -e class app.arty.posespike.PoseSpikeTest app.arty.posespike.test/androidx.test.runner.AndroidJUnitRunner
adb exec-out run-as app.arty.posespike.test tar -cf - files/results > <out>/android.tar
adb uninstall app.arty.posespike.test
cd ../..

# So sánh Python với Android
docker run --rm --network none -v "${PWD}/backend:/src:ro" -v "<out>:/out" -w /src arty-test-check:local python -m app.tools.pose_parity --reference /out/python.json --other /out/lite__real_punt.json --dominant-foot right
```

## Bàn giao

Danh sách từng file, commit và kết quả kiểm nằm ở dòng `claude-prompt11-s003-20261223` trong [Handoff log](../../../docs/STATUS.md#handoff-log). File chính: `backend/app/modules/{pose,motion,analysis}`, `backend/app/tools/pose_*.py`, `frontend/android/pose_spike`, `tests/contract/pose_motion.v1.*`, thư mục này.
