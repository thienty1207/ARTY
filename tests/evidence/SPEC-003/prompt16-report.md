# Prompt 16 · báo cáo

Prompt 16 chia ba phiên theo mục 12 của yêu cầu. Yêu cầu còn phải làm, nguyên văn: [phạm vi đã duyệt](prompt16-scope.md). Tiến độ chung: [STATUS](../../../docs/STATUS.md).

| Phiên | Phạm vi | Trạng thái |
|---|---|---|
| **16A** | Bảo vệ dữ liệu người thật, quyền của agent | xong 28/12/2026 ([chi tiết](#phiên-16a)); **chưa đủ điều kiện nhận clip người thật**, chờ Owner |
| **16B** | Nhãn người thực hiện, bộ đánh giá (P14-22, ADR-031 a) | chưa bắt đầu |
| **16C** | Prototype chọn người, benchmark, chuẩn bị pilot, kiểm thử cuối | chưa bắt đầu |

SPEC-003 giữ `IN_PROGRESS`. 16A không đổi engine, hợp đồng, ngưỡng, model hay giao diện app.

# Phiên 16A

| Mục | Nội dung |
|---|---|
| Ngày | 28/12/2026 (UTC+7) |
| Nền | `9fdff2a`, cây sạch, trùng `origin/main`, CI `52079001277` xanh; stash của Owner còn nguyên |
| Môi trường | Windows 11 Pro, RAM 15,3 GB, Claude Code 2.1.358, Python 3.14, Docker 29.10.2; emulator và Gradle không bật |
| Kiểm hook | `guard/check` từ chối đúng; phiên chính chạy `claude-opus-5-6` · `xhigh` như cấu hình |
| Graphify | index ở `9fdff2a`, trùng HEAD |
| PostgreSQL MCP | không kết nối được (`CONNECTION_CLOSED`); 16A không cần |

## Kết quả

Trước 16A, mọi agent mở được thư mục nhãn và video: đo bằng phiên thật với file giả, hầu hết các đường đều đọc được, kể cả ảnh và `@file`. Sau 16A, mọi công cụ đọc file, tìm kiếm, ghi, `@file`, shell có nhắc tên thư mục, Docker và MCP đều bị từ chối ở phiên chính, chuyên gia, và phiên mở ở `backend\` hay `frontend\`.

**Còn hở ba ca**, cùng một nguyên nhân: lệnh không nhắc tên thư mục (quét đệ quy, script tự ghép tên) vẫn đọc được, vì agent chạy bằng tài khoản Windows của Owner. Chỉ hệ điều hành chặn được, và việc đó cần Owner quyết ([ADR-032](../../../docs/DECISIONS.md#adr-032)).

- Số đo từng lớp, từng đường, và 13 lỗi P16-01…13: [prompt16-privacy](privacy/prompt16-privacy.md).
- Danh mục dữ liệu, khoảng hở, điều kiện trước clip thật đầu tiên: [data-privacy](../../../docs/agents/data-privacy.md).
- Quy tắc cho mọi agent: [AGENTS §9](../../../AGENTS.md#9-dữ-liệu-người-thật).

## Đã làm

| Việc | Ở đâu |
|---|---|
| Quy tắc quyền chặn bốn nhóm thư mục ở mọi ổ đĩa; chặn công cụ điều khiển trình duyệt và màn hình | `.claude/settings.json`, bản sao ở `backend/`, `frontend/` |
| Hook riêng cho mọi công cụ, mọi agent; hỏng thì shell và MCP dừng | `.claude/hooks/arty-privacy.mjs`, `arty-privacy-rules.mjs` |
| Dữ liệu người thật chuyển ra thư mục `arty-private` ngoài repo; công cụ từ chối nơi khác, từ chối phiên của agent, hỏi từ `signed` tại bàn phím | `backend/app/tools/private_data.py` và 8 công cụ; `scripts/prepare_annotation.py`, `scripts/predict_clips.py` |
| Không vào Git, image, CI | `.gitignore`, `backend/.dockerignore`, ba bộ test |
| Phép đo runtime chạy lại được | `tests/harness/privacy_probe.mjs` |
| Quyết định | [ADR-031](../../../docs/DECISIONS.md#adr-031) duyệt một phần; [ADR-032](../../../docs/DECISIONS.md#adr-032) `Proposed` |
| Hướng dẫn pilot, mẫu đồng ý (vẫn là nháp), mẫu báo cáo theo quy định mới | `tests/fixtures/football/` |

**Đổi cách dùng với Owner:** clip riêng phải nằm trong `arty-private` ngoài repo. `.annotations` chỉ còn cho clip có giấy phép. Công cụ không tự chuyển dữ liệu cũ; nếu Owner đã có nhãn riêng trong `.annotations` thì tự chuyển bằng tay.

Ba test cũ đổi kỳ vọng vì quy định đổi, không phải để qua test: `test_labels_are_not_kept_where_git_would_see_them`, `test_labels_of_registered_clips_may_be_kept_in_the_ignored_folder_or_outside`, `test_labels_of_private_clips_stay_in_the_private_folder` (hai test sau đổi cả tên).

## Kiểm thử

| Kiểm tra | Kết quả |
|---|---|
| Backend trong stack Linux như CI (`scripts/test_backend.py`, có PostgreSQL và Redis): Ruff, format, Pyright, pytest | PASS: 2.524 PASS, 111 SKIP; Pyright 0 lỗi |
| Backend trên Windows, không NumPy, bỏ test tích hợp | PASS: 1.477 PASS, 125 SKIP |
| Backend trên Windows, có NumPy, bỏ test tích hợp | PASS: 2.436 PASS, 31 SKIP |
| Harness Node, Python | PASS: 67, 272 |
| Phép đo runtime của Claude Code | PASS ở các ca phải chặn; 3 ca HỞ đã biết ([bảng](privacy/prompt16-privacy.md#test-runtime-của-claude-code)) |
| Chuẩn bị clip tổng hợp và clip có giấy phép trong container thật; clip lạ trong phiên agent | PASS: hai clip đầu chạy được, clip lạ bị từ chối |
| Engine trên năm clip có giấy phép qua `predict_clips.py` | PASS: chạy đủ, 36 giây |
| Script tấn công của QA chạy lại trên bản đã sửa | 48 ca phải chặn: 45 chặn, 3 lọt theo thiết kế (hai ca là văn bản, một ca mẫu tìm vô nghĩa); 57 lệnh thường: 0 chặn nhầm |
| Tài liệu, `git diff --check` | PASS: 22/22 |
| Flutter | NOT RUN trên máy (không đổi mã Dart); CI chạy |
| Android | NOT RUN (không đổi Kotlin) |
| Tách quyền ở mức hệ điều hành | NOT RUN: cần Owner cho phép |
| Gõ từ `signed` tại bàn phím thật | NOT RUN: cần người ngồi trước máy; nhánh từ chối (không có bàn phím, gõ qua ống dẫn) đã chạy |

## Mức dùng

Đo bằng `scripts/agent_usage.py` tới lúc viết phần này (khoảng 08:35); nghìn token, "mới" gồm cả ghi cache.

| Lượt chạy | Lượt gọi model | Token mới | Trong đó nạp lại | Đỉnh ngữ cảnh | Tóm tắt | Phút |
|---|---:|---:|---:|---:|---:|---:|
| Orchestrator (Opus 5.6 `xhigh`) | 88 | 634 | 88 (14 %) | 360 | 1 | 60 |
| Security: soát thiết kế | 7 | 131 | 0 | 131 | 0 | 3 |
| AI & CV: công cụ từ chối agent | 20 | 239 | 59 | 167 | 1 | 15 |
| Security: soát bản đã làm | 12 | 225 | 42 | 165 | 1 | 4 |
| QA: tấn công độc lập (Sonnet 5.6) | 27 | 152 | 0 | 151 | 0 | 9 |
| **Tổng** | **154** | **1.381** | **189 (14 %)** | | **3** | |

- Đọc từ cache 26,9 triệu token. Chưa tính các phiên `claude -p` của phép đo runtime.
- Không lượt nào nạp lại vì chờ quá 5 phút: Orchestrator chạy các lệnh dài. Tỷ lệ nạp lại 14 %, so với 32–33 % ở 15B và 15C.
- **Mục tiêu dưới 100 nghìn token mỗi gói: không đạt gói nào** (131–167 nghìn). Hai gói bị tóm tắt.
- Không so được đội rẻ hay nhanh hơn với 15B, 15C: khối lượng khác nhau.

**Đối chiếu số liệu Prompt 15** (mục 3 của yêu cầu), tính lại từ bản ghi phiên bằng cùng công cụ:

| Số | Nguồn | Kiểm lại |
|---|---|---|
| 15A: 636 nghìn token mới | có trong Git | giữ nguyên; phiên đó nằm trong một bản ghi cũ hơn, không tính lại |
| 15B: 2,242 triệu, 32 % nạp lại | có trong Git | 2,271 triệu, 32 %: lệch vì báo cáo viết trước khi phiên kết thúc |
| 15C: 2,006 triệu, 33 %, 7 lần tóm tắt | có trong Git | 2,009 triệu, 33 %, 7 lần: khớp |
| "9/11 lượt chuyên gia chạm khoảng 165 nghìn token rồi bị tóm tắt" | chỉ có trong lời báo cáo trên chat | suy ra được từ ba bảng trong Git: 11 lượt chuyên gia có việc thật, 9 lượt bị tóm tắt, đỉnh 160–167 nghìn |

## Giới hạn và việc còn mở

- Phiên chính của 16A mở từ trước 15A nên chạy lời dẫn `arty-orchestrator` **cũ**; em đọc file hiện hành và làm theo. `/clear` không nạp lại lời dẫn: cần thoát hẳn và mở lại `claude`.
- `test_an_owners_clip_exports_to_a_valid_dataset` hỏng một lần (WinError 5 khi đổi tên thư mục tạm) rồi không lặp lại. Chưa rõ nguyên nhân; nghi phần mềm quét file giữ thư mục, chưa kiểm.
- Clip tổng hợp gán nhãn được, nhưng `dataset check` và `compare` chưa nhận loại nguồn này (`synthetic_mismatch`). Quyết ở 16B cùng hợp đồng mới.
- Công cụ trình duyệt của bên thứ ba khác hai công cụ đã chặn thì không có quy tắc theo tên.

## Chờ Owner

1. **Cách ly ở mức hệ điều hành** ([ADR-032](../../../docs/DECISIONS.md#adr-032)). Đề xuất: tài khoản Windows thứ hai, không cài AI.
2. **Chép quy tắc chặn vào cấu hình Claude Code của máy**, để phiên mở ở thư mục hay dự án khác cũng bị chặn.
3. **[Mẫu đồng ý](../../fixtures/football/CONSENT-FORM.md)**: năm câu hỏi ở đầu mẫu và phần chữ trong ngoặc vuông.

Không mục nào chặn 16B và 16C: hai phiên này dùng dữ liệu tổng hợp và clip có giấy phép.

## Ổ đĩa của 16A

| | Đầu phiên | Cuối phiên |
|---|---:|---:|
| Ổ C trống | 94,9 GB | 94,9 GB |
| Ổ D trống | 74,2 GB | 74,2 GB |
| `docker_data.vhdx` | 23,0 GB | 23,0 GB |

Đã chạy `cleanup_disk.ps1 -ReportOnly` rồi `cleanup_disk.ps1`: không có gì phải xóa. Đã xóa bản sao cây mã, clip và kết quả thử trong thư mục tạm của phiên. Nén `docker_data.vhdx`: `BLOCKED`, cần Owner bấm UAC; ổ C còn nhiều nên chưa gấp. Volume có tên, database phát triển, fixture và stash không đụng tới.

## Git và CI của 16A

| Commit | Nội dung |
|---|---|
| `11bd47e` | quy tắc quyền, hook, test và phép đo runtime |
| `fb41ba8` | `private_data.py`, công cụ và script, danh sách bỏ qua, test |
| `0d2e22d` | tài liệu, bằng chứng, STATUS |

CI của `0d2e22d` (ba commit trên): **xanh**, run [`52205061144`](https://github.com/thienty1207/ARTY/actions/runs/52205061144). Backend 1.478 PASS + 124 SKIP (không NumPy) và 2.524 PASS + 111 SKIP (stack Linux); harness Python 272, Node 66 PASS + 1 SKIP (ca chỉ có trên Windows). Commit ghi phần này nằm ngay sau.

## Bàn giao cho 16B

- Đọc [phạm vi](prompt16-scope.md) mục 0, 2, 3, 5, 15.
- Quyết trước: hợp đồng `arty.evaluation_dataset` mở rộng tương thích hay lên phiên bản 3, và cho phép nguồn `synthetic_generator`.
- Thử công cụ gán nhãn bằng `tests/fixtures/video/generated/bright_h264_10s.mp4` hoặc `lic-single-kick`, luôn thêm `--work-dir` là một thư mục tạm.
- Khi thêm lệnh hay công cụ mở video hoặc nhãn: gọi `refuse_agent` và `keep_private` trước khi đọc, thêm vào `test_private_data.py`.
