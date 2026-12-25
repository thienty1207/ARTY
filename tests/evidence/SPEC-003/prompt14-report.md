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
| P14-02 | Trung bình | `motion` trong tài liệu tự mâu thuẫn được (`measured` không có giá trị, coverage sai mẫu số, pha lặp…) | [54 test đỏ](logs/prompt14-w19-w20-p14-02-red.txt) | 1.125 test backend đạt; QA còn tìm thấy P14-07 | `9277399` |
| A1, P14-03 | Trung bình | `.dockerignore` chỉ bỏ rác ở gốc build context, nên cache và `.env` trong thư mục con lọt vào image; phép kiểm nguồn image bỏ qua đúng những file đó ở cả hai phía nên không thấy | [45 file rác trong context](logs/prompt14-a1-context.txt) | 0 file rác, context 142 file theo dõi; QA dựng 171 file bẫy bằng Docker thật, 34/34 đột biến bị bắt | commit này |

Quy tắc và mã lỗi: [hợp đồng](contracts/README.md); ca dùng chung cho hai ngôn ngữ: [120 ca](../../contract/pose_input_cases.v1.json) (81 từ chối, 39 nhận).
