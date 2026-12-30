# Prompt 16 · báo cáo

Prompt 16 chia ba phiên theo mục 12 của yêu cầu. Yêu cầu còn phải làm, nguyên văn: [phạm vi đã duyệt](prompt16-scope.md). Tiến độ chung: [STATUS](../../../docs/STATUS.md).

| Phiên | Phạm vi | Trạng thái |
|---|---|---|
| **16A** | Bảo vệ dữ liệu người thật, quyền của agent | xong 28/12/2026 ([chi tiết](#phiên-16a)); **chưa đủ điều kiện nhận clip người thật**, chờ Owner |
| **16B** | Nhãn người thực hiện, bộ đánh giá (P14-22, ADR-031 a) | xong 28/12/2026 ([chi tiết](#phiên-16b)); trên người thật `NOT EVALUATED`, chờ Owner xem |
| **16C** | Phép chấm, prototype chọn người, benchmark, chuẩn bị pilot, kiểm thử cuối | xong 29/12/2026 ([chi tiết](#phiên-16c)); **PROMISING — NEEDS REAL-WORLD VALIDATION**, chỉ khi hai người mặc áo khác nhau; trên người thật `NOT EVALUATED`, chờ Owner và Codex kiểm |

SPEC-003 giữ `IN_PROGRESS`. Cả ba phiên không đổi engine, ngưỡng, model, pipeline mặc định hay giao diện app; 16B đổi hợp đồng của **bộ dữ liệu đánh giá**, không đổi hợp đồng của app.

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

Owner đã quyết cả ba mục ngày 28/12/2026 ([bảy điểm](#owner-đã-quyết-sau-16a)). Giữ nguyên bên dưới làm lịch sử.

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

# Phiên 16B

| Mục | Nội dung |
|---|---|
| Ngày | 28/12/2026 (UTC+7) |
| Nền | `204b3a3`, cây sạch, trùng `origin/main`, CI xanh; stash của Owner còn nguyên |
| Quyết định của Owner trước phiên | [bảy điểm](#owner-đã-quyết-sau-16a) |
| Kiểm hook | `guard/check` từ chối đúng; phiên chính chạy `claude-opus-5-6` · `xhigh` |
| Dữ liệu dùng | tư thế vẽ, clip vẽ của repo, số thô đã lưu của Prompt 15. **Không có dữ liệu người thật nào được mở hay tạo** |

## Kết quả của 16B

ARTY nay ghi được **ai là người thực hiện** trong từng clip và tính được engine có theo đúng người đó không. Trên một clip vẽ, quy trình đã chạy trọn: giải mã thật, gán nhãn trong trình duyệt, xuất, kiểm tra, chấm. Phần so hai người được thử bằng 1.500 cặp bản xuất do chương trình tạo, chưa có hai người thật nào gán.

**Trên người thật vẫn là `NOT EVALUATED`.** Chưa có nhãn nào trên cảnh quay thật, nên chưa có tỷ lệ bám đúng người nào để nói. P14-22 chưa được sửa: 16B làm ra thước đo, chưa làm engine bám đúng người hơn.

| Phần | Kết quả | Bằng chứng |
|---|---|---|
| B1 Đếm lại số nền | Khớp mọi số chính. Hai nhóm "73 clip" là hai nhóm khác nhau, không clip nào chung | [prompt16-baseline](subject/prompt16-baseline.md) |
| B2 Hợp đồng bộ dữ liệu | Phiên bản 3; vẫn đọc phiên bản 2, file cũ không bị sửa | [hợp đồng](subject/prompt16-performer-contract.md), viết trước khi có mã |
| B3, B4 Công cụ gán nhãn, tọa độ | Vẽ, sửa, xóa khung; bị che, ra khỏi hình, không xác định; ba câu hỏi bắt buộc; khung gợi ý giống nhau cho hai người. Server tính mọi tọa độ lưu | ảnh: [khung người](ui/prompt16-annotation-box.png), [khung gợi ý](ui/prompt16-annotation-suggested.png), [lỗi trước khi xuất](ui/prompt16-annotation-problem.png), [khung bị cắt ở mép, do QA chụp](ui/prompt16-qa-performer-cut-box.png) |
| B5 So hai người | Trạng thái, phần chung của hai khung, ba câu trả lời; thiếu dữ liệu thì `insufficient_data`, không bao giờ thành "khớp" | [mục 6 của hợp đồng](subject/prompt16-performer-contract.md#6-công-cụ-gán-nhãn-và-so-sánh) |
| B6 Chỉ số | Theo khung hình, theo clip, theo nguồn độc lập; có tử số, mẫu số, điều kiện và giới hạn trong mỗi báo cáo | [mục 5](subject/prompt16-performer-contract.md#5-chỉ-số), [tiêu chí](subject/prompt16-match-criteria.json), [số đo](subject/prompt16-match.json) |
| B7 Không trộn dữ liệu | Năm phần báo cáo tách riêng; clip ghép khai nguồn; một nguồn không nằm ở hai phía của phép chia | [mục 3](subject/prompt16-performer-contract.md#3-loại-nguồn-và-phần-của-báo-cáo) |
| `synthetic_mismatch` của 16A | Đã xử lý: nhãn người trên clip vẽ được nhận và vào phần `practice` (chỉ để tập), không bao giờ vào `human` | QA chạy trọn trên `bright_h264_10s.mp4` |

**Chọn phép so tư thế với khung người.** Ba phép đo được so trên 34 tình huống vẽ (321 dòng). Dùng riêng từng phép thì lỗi nhiều: tỷ lệ điểm nằm trong khung nhận nhầm 35 và bỏ sót 22; IoU 60 và 0; khoảng cách tâm 60 và 26. Luật kết hợp: 0 và 0, nhưng giới hạn của nó được chọn trên chính các tình huống này, nên 0 đó không phải độ chính xác. Tư thế không phân xử được thì ghi `undecided`.

**Không có tập giữ riêng.** Cả ba cảnh có giấy phép đã được dùng khi làm engine và bản kiểm tra. Muốn có `holdout` độc lập phải có cảnh mới.

## Lỗi tìm thấy trong 16B

| Mã | Mức | Lỗi | Trạng thái |
|---|---|---|---|
| P16-14 | vừa | Bản quay của Owner mà ghi giấy phép `allowed` hoặc `numbers_only` thì `dataset`, `compare` và `predict_clips` không coi là riêng tư (Security) | đã sửa; một quy tắc chung trong `private_data.py` |
| P16-15 | thấp | File so sánh chứa khung của cả hai người nhưng không ghi là riêng tư, nên test Git không nhận ra khi bị đổi tên (Security) | đã sửa |
| P16-16 | thấp | Kiểm tính hợp lệ trước khi kiểm quyền, nên lời báo lỗi có thể nêu mã clip và thời điểm (Security) | đã sửa |
| P16-17 | câu chữ | Giới hạn "0,58 lần cỡ người" ghi thiếu điều kiện: người giơ tay hoặc đang cúi thì nhỏ hơn vẫn lọt (QA) | đã sửa lời; không đổi giới hạn |
| P16-18, P16-19 | thấp | Hai cách viết của một `shot_group` che mất rò rỉ giữa `tuning` và `holdout` (QA) | đã sửa; chữ cái của bảng chữ khác, dấu câu và vài ký tự ẩn hiếm thì chưa nhận ra |
| P16-20 | thấp | `Ctrl+Shift+Z` và AltGr+Z lùi thêm một bước thay vì không làm gì (QA) | đã sửa |
| P16-21 | vừa | Mẫu đồng ý hứa nhiều hơn quy trình giữ được: đồng bộ ảnh trên điện thoại, không ai nhắc hạn 6 tháng, "số gộp" của một người, ô dùng hình ảnh, chỗ để bản ký (Security) | hướng dẫn và mẫu báo cáo đã bổ sung; ba điểm của mẫu [chờ Owner](#chờ-owner-sau-16b) |

Mỗi lỗi mã có test thấy hỏng trước khi sửa. AI & CV sửa P16-14 tới P16-18, Orchestrator sửa P16-19 và P16-20; QA kiểm lại tất cả trừ P16-17 (chỉ đổi lời, Orchestrator đọc lại). Sau lượt QA cuối chỉ còn một sửa một dòng cho AltGr+Z, có test đỏ rồi xanh. Security không đọc lại bản sửa.

**Kỳ vọng cũ được đổi vì quy định đổi:** nhãn người trên clip vẽ nay được nhận; `combine` ghi phiên bản 3; ba test chạy `compare` trên bản xuất cũ nay chạy với vai Owner; ba file mẫu phiên bản 1 (chưa từng push) được mã của phiên bản 1 xuất lại với nguồn khác, vì bản đầu tự nhận là bản quay của Owner và làm `test_private_files` báo lỗi.

## Kiểm chứng độc lập

| Việc | Ai | Kết quả |
|---|---|---|
| Bộ đếm thứ hai, viết từ trang hợp đồng trước khi đọc mã | QA | 3.000 bộ dữ liệu ngẫu nhiên, 7.961 clip, 24.881 nhãn: mọi số bằng nhau |
| Tư thế của người khác, câu `overlapped` trả lời đúng | QA | 0/120.000 bị chấm là đúng người; 25.121 `wrong`, 94.879 `undecided` |
| Như trên, trả lời sai là "không có ai khác" | QA | 5.546/120.000 bị chấm là đúng: **đây là điểm yếu của phép so** |
| Tư thế của đúng người | QA | 23/60.000 bị chấm nhầm, đều có nhiều nhất một điểm khớp thấy được trong hình |
| Bộ cũ phiên bản 2: mã cũ so với mã mới | QA | 350–948 số mỗi lần chạy, không số nào khác |
| Kéo khung trên trình duyệt thật so với tọa độ đã lưu | QA | 300 lần kéo, ngang và dọc, có phóng to: lệch nhiều nhất 0,0002 px |
| So hai người, viết lại từ mục 6 | QA | 1.500 cặp khớp hoàn toàn, kể cả khi đổi A và B |
| Sửa trộm bản xuất | QA | 732 kiểu: 707 bị từ chối, 25 là khác biệt thật, 0 lọt im lặng |
| Nháp, hoàn tác, mở lại | QA | 500 chuỗi thao tác, 1.739 lần hoàn tác: đúng trạng thái |
| Bản quay của Owner trong phiên agent, 5 kiểu giấy phép × 5 lệnh | QA | 25/25 bị từ chối, không lộ mã, thời điểm hay đường dẫn |
| Tên `shot_group`: 2.000 biến thể chỉ khác ở chỗ không nhìn thấy; 2.000 cặp khác nhau thật | QA | 2.000 bị từ chối; 0 bị từ chối nhầm |
| Báo cáo so sánh ghi đúng mức riêng tư chặt hơn, 900 cặp giấy phép và nguồn | QA | 0 sai |
| Soát bảo mật nhãn người, trang và mẫu đồng ý | Security | không có lỗi nghiêm trọng hay cao |

Dữ liệu vẽ hoặc tự đặt; không số nào nói về video thật.

## Kiểm thử của 16B

| Kiểm tra | Kết quả |
|---|---|
| Backend trong stack Linux như CI, ở `70bc7cd` (trước hai sửa cuối) | PASS: 3.198 PASS, 112 SKIP; Ruff, format, Pyright sạch |
| Backend trên Windows, không NumPy, bỏ test tích hợp, ở `30bcb6e` | PASS: 2.165 PASS, 126 SKIP |
| Backend trên Windows, có NumPy 2.5.5, bỏ test tích hợp, ở `30bcb6e` | PASS: 3.125 PASS, 31 SKIP |
| Chạy lại phần liên quan sau sửa cuối (`test_dataset`, server của trang, phím) | PASS: 481 PASS, 2 SKIP; Node 2 |
| Harness Node, Python | PASS: 69, 272 |
| Bộ sinh dữ liệu và phép đo của `performer_eval` chạy lại | PASS: file giống từng byte |
| Trọn quy trình trên clip vẽ, giải mã thật trong container | PASS |
| Tài liệu, `git diff --check` | PASS: 22/22 |
| Trình duyệt | PASS trên Chromium; trình duyệt khác, cảm ứng, màn hình mật độ cao thật: NOT RUN |
| Flutter | NOT RUN trên máy (không đổi mã Dart); CI chạy |
| Android, thiết bị thật | NOT RUN (Owner hoãn) |
| Bám đúng người trên video thật | NOT EVALUATED: chưa có nhãn |

## Mức dùng của 16B

Đo bằng `scripts/agent_usage.py` tới lúc viết phần này; nghìn token. Phiên chính nối tiếp 16A, nên dòng Orchestrator là phần tăng thêm sau 16A.

| Lượt chạy | Lượt gọi model | Token mới | Trong đó nạp lại | Đỉnh ngữ cảnh | Tóm tắt | Phút |
|---|---:|---:|---:|---:|---:|---:|
| Orchestrator (Opus 5.6 `xhigh`) | 67 | 602 | 178 (30 %) | 364 | 2 | |
| AI & CV: hợp đồng phiên bản 3 | 23 | 199 | 48 | 163 | 1 | 16 |
| AI & CV: phép so và chỉ số | 25 | 265 | 50 | 159 | 1 | 17 |
| AI & CV: nháp và bản xuất | 20 | 200 | 49 | 166 | 1 | 13 |
| AI & CV: trang gán nhãn | 17 | 218 | 57 | 154 | 1 | 10 |
| AI & CV: so hai người | 14 | 99 | 0 | 114 | 0 | 7 |
| AI & CV: sửa lỗi sau soát | 19 | 247 | 53 | 164 | 1 | 13 |
| Security: soát chỉ đọc | 9 | 147 | 0 | 147 | 0 | 3 |
| QA 1: hợp đồng và chỉ số (Sonnet 5.6) | 51 | 239 | 50 | 159 | 1 | 13 |
| QA 2: công cụ và so sánh (Sonnet 5.6) | 47 | 506 | 328 (65 %) | 166 | 1 | 29 |
| QA 3: kiểm lại ba sửa nhỏ (Sonnet 5.6) | 15 | 82 | 0 | 82 | 0 | 3 |
| **Tổng** | **311** | **2.816** | **813 (29 %)** | | **9** | |

- Đọc từ cache khoảng 37 triệu token.
- **Mục tiêu dưới 100 nghìn token mỗi gói: chỉ gói kiểm cuối đạt.** Các gói khác lên tới 114–166 nghìn, bảy gói bị tóm tắt một lần.
- Phần lãng phí lớn nhất là QA 2: 280 nghìn token phải nạp lại vì cache hết hạn trong lúc chờ các lần chạy dài trong trình duyệt (14 phút). Gói có trình duyệt nên tách riêng và để Orchestrator chạy phần dài.
- Không so được với 15B, 15C hay 16A: khối lượng khác nhau.

## Owner đã quyết sau 16A

28/12/2026: (1) ADR-032 theo phương án B, chưa làm, chưa kiểm chứng; (2) không đổi cấu hình Claude Code của máy; (3) định hướng của mẫu đồng ý, mẫu vẫn là nháp; (4) hoãn pilot, thiết bị thật và việc cần Owner chuẩn bị dữ liệu; (5) làm 16B gồm cả `synthetic_mismatch`; (6) giữ yêu cầu về đội agent, test, QA, tài liệu, Git, CI; (7) chưa Rust, chưa đổi giao diện app, chưa mở SPEC-004. Đã ghi vào [ADR-032](../../../docs/DECISIONS.md#adr-032), [data-privacy](../../../docs/agents/data-privacy.md#owner-đã-quyết) và [mẫu đồng ý](../../fixtures/football/CONSENT-FORM.md).

## Chờ Owner sau 16B

1. **Xem 16B rồi cho phép bắt đầu 16C.**
2. Ba điểm của [mẫu đồng ý](../../fixtures/football/CONSENT-FORM.md), chỉ cần trước khi thu thập dữ liệu: bỏ ô dùng hình ảnh trong pilot (đề xuất: bỏ); số người tối thiểu để công bố số gộp (đề xuất: 5); giữ bản ký và bảng nối mã bao lâu.

Không mục nào khác chặn 16C.

## Giới hạn của 16B

- Mọi giới hạn của `arty.performer_match` và ba ngưỡng của `compare` là thử nghiệm, chưa ai duyệt.
- Người khác nằm trong khung mà người gán không đánh dấu `overlapped` có thể bị chấm là đúng người. Vì vậy câu hỏi đó bắt buộc phải trả lời.
- Người thực hiện bị che, engine đoán hẳn ra ngoài khung thì bị chấm là nhầm người.
- Số lần đổi người là mức tối thiểu: giữa hai nhãn có thể đổi nhiều lần.
- Báo cáo của `dataset check` và `evaluate` không tự ghi là riêng tư. Với clip riêng chúng vẫn chỉ được ghi trong `arty-private`.
- Quy tắc kéo khung có ở hai nơi (`app.js` vẽ trước, `geometry.py` tính bản lưu). Test trong repo chỉ kiểm phía server; phép so hai phía đã chạy bằng trình duyệt nhưng không nằm trong CI.
- Đánh dấu "cả ba câu: không" là ba bước hoàn tác.
- Tên `shot_group` chỉ gồm dấu cách vẫn được nhận.

## Ổ đĩa của 16B

| | Đầu 16B | Sau khi dọn |
|---|---:|---:|
| Ổ C trống | 94,8 GB | 94,6 GB |
| Ổ D trống | 74,2 GB | 74,2 GB |
| `docker_data.vhdx` | 23,0 GB | 23,0 GB |

Đã chạy `cleanup_disk.ps1 -ReportOnly` rồi `cleanup_disk.ps1`: không có gì phải xóa. Đã xóa hai bản sao cây mã trong thư mục tạm và tắt Docker Desktop do phiên này bật. Nén `docker_data.vhdx`: `BLOCKED`, cần Owner bấm UAC; chưa gấp. Volume có tên, database phát triển, fixture và stash không đụng tới.

## Git và CI của 16B

| Commit | Nội dung |
|---|---|
| `57a4216` | quyết định của Owner; hợp đồng và định nghĩa, viết trước khi có mã |
| `4f6d6cb` | bộ dữ liệu phiên bản 3 |
| `13206f5` | phép so và chỉ số theo dõi đúng người |
| `dde77a5` | công cụ gán nhãn |
| `e6ff3e0` | so hai người |
| `e923abd` | bộ đếm thứ hai của QA |
| `70bc7cd` | sửa P16-14 tới P16-18 |
| `46c8fc7` | kiểm chứng độc lập công cụ và so sánh |
| `30bcb6e` | sửa P16-19, P16-20 |
| `380e07d` | sửa AltGr+Z |
| `94a4a4b` | báo cáo, tài liệu, STATUS |

Các commit từ `dde77a5` tới `e923abd` đứng riêng thì `test_private_files` báo lỗi (file mẫu tự nhận là bản quay của Owner); `70bc7cd` đã sửa trước khi push.

CI của `94a4a4b` (mười một commit trên): **xanh**, run [`52244670157`](https://github.com/thienty1207/ARTY/actions/runs/52244670157), cả ba job. Backend 2.166 PASS + 125 SKIP (không NumPy) và 3.212 PASS + 112 SKIP (stack Linux); harness Python 272, Node 68 PASS + 1 SKIP (ca chỉ có trên Windows); Flutter 1.722 PASS. Commit ghi phần này nằm ngay sau.

## Bàn giao cho 16C

- Đọc [phạm vi](prompt16-scope.md) mục 0, 2, 3, 6, 7, 15 và [hợp đồng nhãn](subject/prompt16-performer-contract.md). Viết tiêu chí trước khi chạy.
- Prototype đứng riêng, không gắn vào app hay pipeline mặc định. So với [số nền](subject/prompt16-baseline.md) bằng `performer.py`; clip ghép có sẵn vị trí thật của từng người nên dùng phần `composed`, ghi `made_from` và lấy giấy phép chặt nhất của các cảnh.
- Phép so mới là thử nghiệm và có điểm yếu ở người khác nằm trong khung. Với clip ghép, đặt `overlapped` theo vị trí thật.
- Không có tập giữ riêng: mọi kết quả của 16C trên ba cảnh này là kết quả lúc phát triển.
- Công cụ hoặc lệnh mới mở video, nhãn hay kết quả: gọi `refuse_agent`, `keep_private`, `keep_recordings_private` trước khi đọc, thêm vào `test_private_data.py`.

# Phiên 16C

| Mục | Nội dung |
|---|---|
| Ngày | 28–29/12/2026 (UTC+7) |
| Nền | `8a64c00`, cây sạch, trùng `origin/main`; stash của Owner còn nguyên |
| Môi trường | Windows 11 Pro, AMD Ryzen 5 5500U (6 nhân, 12 luồng), RAM 15,3 GB, Docker 29.10.2, image `arty-p3-dev:local` |
| Kiểm hook | `guard/check` từ chối đúng; phiên chính `claude-opus-5-6` · `xhigh` |
| Graphify | index ở `8a64c00`, trùng HEAD lúc bắt đầu |
| Dữ liệu | chỉ clip repo tự vẽ và ba cảnh có giấy phép đã đăng ký; không mở dữ liệu người thật |

## Kết quả

**Kết luận: PROMISING — NEEDS REAL-WORLD VALIDATION**, cho phiên bản 2 của prototype, với một điều kiện phải nói ngay: **chỉ khi hai người mặc áo khác nhau**.

- Cho người dùng chỉ ra người thực hiện thì engine theo đúng người đó. Clip nhầm người mà vẫn đưa số: 49 → 0 trên 152 clip của Prompt 15, 23 → 0 trên 64 clip mới. Clip đúng người được đưa số: 4 → 129 và 9 → 43 (bản đầu ghi 10, [đính chính 30/12/2026](subject/prompt16c-selection.md#9-kết-quả-phiên-bản-2)).
- **Con số 0 dựa vào màu áo.** Bỏ phép so áo thì nhầm người trở lại 26/152 và 19/64. Đồng đội mặc cùng màu chưa được thử.
- Phiên bản 1 ra **INCONCLUSIVE** theo tiêu chí viết trước. Phiên bản 2 sửa đúng một luật sau khi thấy kết quả đó, rồi chạy một lần trên bộ clip vẽ mới.
- Mọi clip đều ghép từ **ba cảnh** có giấy phép. Không có tập giữ riêng độc lập; trên người thật vẫn `NOT EVALUATED`. P14-22 chưa sửa trong sản phẩm.
- Rust: **KEEP CURRENT STACK**.

Không đổi engine, model, ngưỡng, hợp đồng của app, giao diện hay pipeline mặc định. SPEC-003 giữ `IN_PROGRESS`.

### Mười câu hỏi của mục 19

Số của Lite, A là cách hiện nay, D là prototype phiên bản 2.

| Câu hỏi | Trả lời |
|---|---|
| Giảm bao nhiêu clip nhầm người mà vẫn được nhận? | 49 → 0 (152 clip), 23 → 0 (64 clip); Full 7 → 0 (20), 11 → 0 (32) |
| Giữ được bao nhiêu clip đúng người? | 129/152 và 43/64; A 4/152 và 9/64. Clip một người: D 46/60, A 43/60 |
| Từ chối oan bao nhiêu? | 18/61 clip đúng người ở bộ mới, 19/148 ở `p15`, 14/60 clip một người. A: 10/19, 2/6, 13/56 |
| Mất dấu bao nhiêu? | 692/4.680 khung (15 %) hai người, 991/5.626 (18 %) `p15`, 409/4.624 (9 %) một người |
| Phát hiện được bám ổn định nhầm người không? | 37 clip mà A bám nhầm suốt: D nhận 0. Nhưng nếu chính người dùng chọn nhầm người thì D nhận **8/8** |
| Có làm hại góc và điểm khớp không? | Không, trên cùng các khung: lệch góc gối trung vị 3,3° (A) và 2,6° (D) so với video gốc |
| Quay xa thì sao? | Khung bám đúng 850 → 2.081/2.408, clip được nhận 6 → 41/46; P95 góc gối vẫn lệch 19° |
| Còn hỏng ở đâu? | Bị che hoặc ra ngoài quá 500 ms, người đi ngang sát trước mặt, áo trơn trắng/xám/đen (P16-23), chỉ thấy phần thân (P16-24), hai người cùng áo |
| Tốn thêm bao nhiêu? | Khoảng 2 ms mỗi khung (7–8 %) trên laptop, RAM như A, không file tạm |
| Có đáng tích hợp sau này không? | Đáng thử tiếp, **chưa đáng tích hợp**. Cần trước: clip hai người cùng áo, sửa P16-23 và P16-24, video người thật có nhãn, đo trên điện thoại |

## Phép chấm: W30, W31, W32

Cả ba được QA tái hiện trên bản cũ trước khi sửa. [Hợp đồng](subject/prompt16c-evaluation.md) viết trước khi có mã; báo cáo có thêm `evaluation_method` phiên bản 2, báo cáo cũ không bị sửa.

| | Trước | Sau |
|---|---|---|
| **W30** một khung hình trả lời nhiều nhãn | hai nhãn cách nhau 1 ms cùng lấy một khung: 3 kết quả và 2 lần "đổi người" từ một khung | mỗi khung trả lời nhiều nhất một nhãn trong một câu hỏi; không phân định được thì `ambiguous_frame`, đếm riêng |
| **W31** độ bao phủ | 1/1 = 100 % dù 7/8 nhãn không có khung | khối `coverage` bảy chỉ số; ví dụ trên thành 1/8 đầu cuối, 1/1 "có điều kiện" |
| **W32** số nguồn | lời nhắc "dưới 20 nguồn" biến mất khi bộ có 20 nguồn góc nhưng 1 nguồn người thực hiện | mỗi tỷ lệ mang số nguồn của chính nó; bốn nhóm chỉ số có khối `samples` riêng |

**Tương thích.** Đọc bộ phiên bản 2 và 3 như cũ. Bộ có sẵn trong repo chấm lại: 441/441 số bằng nhau; chỉ khác số phiên bản, câu nhắc và thứ tự mục bị loại. Ba điểm nhỏ của 16B cũng đã sửa: file phiên bản 2 có `made_from: []` hay `performer: null` bị từ chối, tên nhóm toàn ký tự không nhìn thấy bị từ chối, clip ghép phải khai nguồn.

**Kiểm chứng độc lập (QA, bộ đếm thứ hai viết từ hợp đồng):** 6.000 bộ dữ liệu ngẫu nhiên có và không có lát cắt, 0 số khác; 22/22 lỗi cố ý bị bắt.

## Prototype chọn người

[Thiết kế](subject/prompt16c-selection.md) và [tiêu chí](subject/prompt16c-criteria.json) viết trước khi có mã. Người dùng chạm vào một điểm hoặc kéo một khung ở khung hình đầu; prototype bọc quanh đúng model MediaPipe đang dùng.

| Biến thể | Cách làm |
|---|---|
| A | model nhìn cả hình, như app hiện nay |
| B | A, rồi `subject_check` v1 chặn clip đáng ngờ |
| C | model chỉ nhìn một vùng cố định quanh người được chọn |
| D | vùng đi theo người; mỗi khung phải qua giới hạn di chuyển, giới hạn cỡ người và phép so màu thân áo; không chắc thì không có tư thế; mất quá 500 ms thì dừng hẳn |

| Lite | A | B | C | D |
|---|---:|---:|---:|---:|
| Nhầm người mà vẫn đưa số, `p15` (152) | 49 | 34 | 15 | **0** |
| Nhầm người mà vẫn đưa số, `confirm` hai người (64) | 23 | 16 | 16 | **0** |
| Đúng người và được đưa số, `p15` | 4 | 2 | 113 | **129** |
| Đúng người và được đưa số, `confirm` hai người | 9 | 8 | 24 | **43** |
| Khung bám đúng, `confirm` hai người | 1.626/4.680 | như A | 3.478 | **3.985** |
| Đổi người, `confirm` hai người | 29 | 29 | 32 | **0** |

Bảng đủ mọi chỉ số, Full, clip một người, quay xa và từng loại cảnh: [kết quả phiên bản 2](subject/prompt16c-selection.md#9-kết-quả-phiên-bản-2). Số nền của Prompt 15 được chạy lại và trùng kết luận đã lưu.

**Lỗi tìm thấy trong 16C** (W30–W32 ở trên không lặp lại):

| Mã | Lỗi | Trạng thái |
|---|---|---|
| P16-22 | Lựa chọn nhận tọa độ dạng chữ và số phiên bản sai kiểu | đã sửa |
| P16-23 | Áo một màu trắng, xám, đen: D mất dấu ngay sau khung đầu | còn mở, trong prototype |
| P16-24 | Chỉ thấy phần thân thì không có giới hạn cỡ người | còn mở, trong prototype |
| P16-25 | `compare` không viết file `disputed` khi chưa so được, để lại file cũ; `evaluate` bị từ chối vẫn để báo cáo cũ | đã sửa |
| P16-26 | Dòng lệnh của prototype và công cụ benchmark nhận clip bất kỳ | đã sửa: bỏ dòng lệnh, benchmark chỉ nhận clip có trong danh sách đã vẽ |
| P16-27 | `dataset` và `subject_check` in cả đường dẫn khi không đọc được file | đã sửa, gồm cả `pose_parity` |
| P16-28 | `compare` báo `agreed` khi những gì cả hai cùng xét đều khớp, dù nhiều nhãn chỉ một người đánh dấu | quy tắc có từ 16B, chưa đổi; hướng dẫn nay nói rõ, chờ Owner và HLV chốt cùng quy trình gán nhãn |

## Hiệu năng

[Bảng từng giai đoạn](subject/prompt16c-selection.md#11-hiệu-năng), laptop AMD Ryzen 5 5500U trong Docker, không phải điện thoại.

| Trung vị | A Lite | D Lite | A Full | D Full |
|---|---:|---:|---:|---:|
| Model, mỗi khung | 25,1 ms | 25,5 ms | 32,9 ms | 31,0 ms |
| Phần thêm của D (cắt, so áo, luật) | không có | 1,9 ms | không có | 1,9 ms |
| Cả clip 90 khung | 2,7 s | 2,8 s | 3,6 s | 3,4 s |
| RAM cao nhất | 390 MB | 372 MB | 421 MB | 416 MB |

**Rust: KEEP CURRENT STACK** ([ADR-022](../../../docs/DECISIONS.md#adr-022)). Khoảng 9/10 thời gian nằm trong MediaPipe, đã là mã native. Phần tự viết chiếm khoảng 7 %. Chưa đo trên ARM.

## Pilot và bảo mật

- **Diễn tập trọn pilot** bằng clip vẽ, đúng các bước 4–17 của [hướng dẫn](../../fixtures/football/PILOT-GUIDE.md), rút lại một clip và tắt ngang bốn kiểu: **16/16 bước đạt** sau khi sửa ba lỗi. Chạy lại được: `uv run --offline python -m tests.support.pilot_rehearsal` trong `backend/`.
- Ba lỗi tìm ra khi diễn tập: hai người **chưa so được** thì nhãn của một người vẫn có thể được chấm như đã thống nhất; file `disputed` của lần so cũ còn nằm lại; `evaluate` bị từ chối vẫn để lại báo cáo cũ.
- **Soát bảo mật** (Security, chỉ đọc): không có rò rỉ. Bản dòng lệnh của prototype không biết clip của ai khi chạy trong container, nên **đã bỏ**. Bốn công cụ benchmark từ chối thư mục được bảo vệ, với mọi người dùng. Lần soát thứ hai thấy chúng vẫn nhận clip lạ ở thư mục tên thường; nay chỉ chạy clip có checksum trong danh sách do chính công cụ vẽ.
- Chưa làm được bằng diễn tập: bước hỏi `signed`, phần xóa ngoài repo (điện thoại, đám mây, ảnh thu nhỏ, Thùng rác), tài khoản Windows riêng.
- Mốc chạm bóng và mốc cổ chân nhanh nhất: engine đã ghi hai tên khác nhau (`user_contact_mark`, `peak_ankle_speed`); hướng dẫn và mẫu báo cáo nay nói rõ. Không đổi pha hay hợp đồng của app.
- [Mẫu đồng ý](../../fixtures/football/CONSENT-FORM.md) vẫn là bản nháp; ba điểm P16-21 vẫn chờ Owner.

## Kiểm chứng độc lập của 16C

Người viết không tự xác nhận bản của mình. QA viết cách tính thứ hai, không đọc bộ chấm.

| Việc | Kết quả |
|---|---|
| Phép chấm W30–W32 | 6.000 bộ ngẫu nhiên: 0 số khác; 22/22 lỗi cố ý bị bắt |
| Đếm lại phiên bản 1 và 2 từ file gốc | 1.752 dòng mỗi phiên bản, từng khung trùng; hai kết luận trùng |
| Prototype: tọa độ, nhân quả, mất dấu, hợp đồng, lỗi | hơn 1.000 ca; tìm ra P16-22, P16-23, P16-24; 52/53 lỗi cố ý bị bắt, lỗi còn lại không đổi hành vi |
| Không dùng khung hình tương lai, model thật | 8/8 lượt: khung 0–45 giống từng bit dù mọi khung sau bị đổi |
| Nhãn lệch 2, 5, 10 % | kết luận không đổi |
| Bảo mật, ba lượt chỉ đọc | không rò rỉ bí mật hay dữ liệu người; các lỗi đã báo đều đóng |

Chi tiết: [bảng kiểm chứng](subject/prompt16c-selection.md#10-kiểm-chứng-độc-lập).

## Kiểm thử của 16C

| Kiểm tra | Kết quả |
|---|---|
| Ruff, định dạng, Pyright (phạm vi của dự án: `app`, `migrations`) | PASS |
| Backend trong stack Linux như CI, có PostgreSQL và Redis | PASS: 4.588 PASS, 112 SKIP (CI). Trên máy: 4.580 PASS và 8 lỗi do test không thấy thư mục bằng chứng; đã sửa, chạy lại các file liên quan: PASS |
| Backend không NumPy, bỏ test tích hợp | PASS: 3.473 PASS, 197 SKIP (CI). Trên máy: hai lỗi do test không khai cần NumPy; đã sửa |
| Backend trên Windows, có NumPy, bỏ test tích hợp | PASS: 4.403 PASS, 40 SKIP |
| Harness Python, Node | PASS: 272, 69 |
| Cách ly test, smoke stack, image, inference thật, Flutter (analyze, test, bản web release) | PASS trên CI: cách ly 17/17, smoke, image, inference Lite; Flutter 1.722 PASS và kiểm bản web release |
| Bảo vệ dữ liệu (hook, công cụ, thư mục) | PASS, nằm trong các bộ trên |
| Diễn tập pilot bằng clip vẽ | PASS: 16/16 bước |
| Benchmark chọn người, hai phiên bản | chạy đủ: mỗi phiên bản 1.314 kết quả, không thiếu |
| Tài liệu, `git diff --check` | PASS: 22/22 |
| Hai điểm yếu của prototype (P16-23, P16-24) | **FAIL đã biết**: bốn ca đánh dấu `xfail(strict)`, không tính là PASS |
| Trình duyệt thật cho trang gán nhãn | NOT RUN: trang không đổi trong 16C |
| Đo runtime của hook bằng phiên `claude -p` | NOT RUN: `.claude/` không đổi trong 16C |
| Bám đúng người, độ chính xác trên người thật | NOT EVALUATED: chưa có nhãn |
| Hai người mặc áo giống nhau | NOT EVALUATED trực tiếp; ước lượng xấu nhất ở phần kết quả |
| Android, iPhone, thiết bị thật | DEFERRED BY OWNER / NOT RUN |

**Các cổng cuối tìm ra bốn lỗi của chính 16C**, đều đã sửa trước khi push: một test của Prompt 15 đỏ từ lúc có prototype, một test không thấy thư mục bằng chứng trong container, hai test cần NumPy mà không khai. Test của Prompt 15 đổi kỳ vọng: `subject_check` nay có đúng một nơi dùng là prototype.

Con số "1.424 kết quả" từng ghi cho phiên bản 1 là sai; đếm lại là 1.314.

## Mức dùng của 16C

Đo bằng `scripts/agent_usage.py` từ sau 16B tới lúc viết phần này; nghìn token.

| Lượt chạy | Lượt gọi model | Token mới | Trong đó nạp lại | Đỉnh ngữ cảnh | Tóm tắt | Phút |
|---|---:|---:|---:|---:|---:|---:|
| Orchestrator (Opus 5.6 `xhigh`) | 183 | 1.012 | 279 (28 %) | 366 | 3 | |
| QA: tái hiện W30–W32 (Sonnet 5.6 `high`) | 30 | 159 | 0 | 159 | 0 | 8 |
| AI & CV: W30 (Opus 5.6 `high`) | 18 | 156 | 0 | 156 | 0 | 6 |
| AI & CV: W31, W32 | 13 | 145 | 0 | 160 | 0 | 8 |
| QA: kiểm W30–W32 | 35 | 149 | 0 | 149 | 0 | 21 |
| QA: bộ vẽ clip và bộ chấm | 82 | 431 | 112 (26 %) | 166 | 2 | 31 |
| AI & CV: prototype | 32 | 236 | 49 (21 %) | 164 | 1 | 25 |
| Security: soát lần đầu (Opus 5.6 `high`) | 8 | 132 | 0 | 132 | 0 | 2 |
| QA: diễn tập pilot | 23 | 247 | 62 (25 %) | 167 | 1 | 11 |
| AI & CV: sửa ba lỗi diễn tập | 13 | 114 | 0 | 114 | 0 | 8 |
| QA: đếm lại phiên bản 1 | 27 | 147 | 0 | 147 | 0 | 7 |
| QA: tấn công prototype | 22 | 126 | 0 | 141 | 0 | 16 |
| QA: đếm lại phiên bản 2 | 37 | 154 | 0 | 154 | 0 | 17 |
| Security: soát lại hai lần | 10 | 245 | 115 (47 %) | 134 | 0 | 24 |
| **Tổng** | **533** | **3.454** | **617 (18 %)** | | **7** | |

- Đọc từ cache khoảng 82 triệu token. Phút của Security gồm cả lúc chờ giữa hai lần soát.
- **Mục tiêu dưới 100 nghìn token mỗi gói: không gói nào đạt** (đỉnh 114–167 nghìn). Riêng phần mở đầu của mỗi chuyên gia đã 24–44 nghìn. Gói vẽ clip gộp hai việc (bộ vẽ và bộ chấm) nên tốn nhất và bị tóm tắt hai lần; lẽ ra phải tách.
- Lần soát thứ ba của Security nạp lại 115 nghìn token để trả lời vài dòng. Mở phiên mới với gói ngắn sẽ rẻ hơn.
- Tỷ lệ nạp lại 18 %, 16B là 29 %. Không so trực tiếp được vì khối lượng khác nhau.

## Giới hạn của 16C

- Mọi clip ghép từ ba cảnh quay có giấy phép. Kết quả là của lúc phát triển, không phải tập giữ riêng.
- Phiên bản 2 được sửa sau khi thấy kết quả phiên bản 1.
- Trong mọi clip hai người mặc áo khác nhau. Ngưỡng so áo 0,6 có khoảng hở hẹp (0,553 bị từ chối, 0,615 được nhận) và chọn trên 16 clip.
- Các giới hạn của prototype, `arty.performer_match` và ba ngưỡng của `compare` là thử nghiệm, chưa ai duyệt.
- Prototype chỉ chọn người ở một khung và không cho chọn lại giữa clip.
- Hiệu năng chỉ đo trên laptop.
- Danh sách checksum của benchmark chặn nhầm lẫn, không chặn người cố tình sửa.

## Ổ đĩa của 16C

| | Đầu 16C | Sau khi dọn |
|---|---:|---:|
| Ổ C trống | 94,6 GB | 94,0 GB |
| Ổ D trống | 74,2 GB | 74,2 GB |
| `docker_data.vhdx` | 23,0 GB | 23,0 GB |

Đã chạy `cleanup_disk.ps1 -ReportOnly` rồi `cleanup_disk.ps1`: không có gì phải xóa. Đã xóa clip vẽ, kết quả thô, bản sao cây mã trong thư mục tạm; vẽ lại được bằng `select_clips`. Nén `docker_data.vhdx`: `BLOCKED`, cần Owner bấm UAC; chưa gấp. Volume có tên, database phát triển, fixture và stash không đụng tới.

## Git và CI của 16C

| Commit | Nội dung |
|---|---|
| `978372b` | hợp đồng của phép chấm phiên bản 2, viết trước khi có mã |
| `bfa2b1d` | sửa W30, W31, W32 |
| `e97d949` | bộ đếm thứ hai của QA |
| `5b8f478` | tiêu chí và thiết kế thử nghiệm chọn người, viết trước khi có mã |
| `b0a7b74`, `e66aebd` | bộ vẽ clip, bộ chấm |
| `b0528e6` | prototype phiên bản 1, đóng băng |
| `2f233c0` | sửa ba lỗi của diễn tập pilot, bộ diễn tập |
| `4aeb96f` | kết quả phiên bản 1; kế hoạch thử lại, viết trước khi sửa |
| `ece8fb9` | prototype phiên bản 2, đóng băng; bỏ dòng lệnh |
| `c59b4f5`, `bd2b272` | test độc lập của QA; sửa P16-22 |
| `6a5d8b6`, `36c2ab7` | sửa sau hai lần soát bảo mật |
| `277f0c3` | kết quả phiên bản 2, hiệu năng, ADR-031 |
| `57f5364`, `1fe7639` | sửa lỗi do các cổng cuối tìm ra |

CI của `1fe7639` (các commit trên): **xanh**, run [`52360481248`](https://github.com/thienty1207/ARTY/actions/runs/52360481248), cả ba job. Harness Node trên CI: 68 PASS + 1 SKIP (ca chỉ có trên Windows). Commit ghi báo cáo này nằm ngay sau và có lượt CI riêng.

## Chờ Owner sau 16C

1. **Bước tiếp theo của việc chọn người.** Đề xuất: một đợt ngắn, vẫn bằng clip vẽ, thử hai người **cùng áo** và sửa P16-23, P16-24, rồi mới tính tới người thật. Phần (c) của [ADR-031](../../../docs/DECISIONS.md#adr-031) (giao diện, hợp đồng của app) vẫn chưa được duyệt.
2. Ba điểm của [mẫu đồng ý](../../fixtures/football/CONSENT-FORM.md), chỉ cần trước khi thu thập dữ liệu: bỏ ô dùng hình ảnh trong pilot (đề xuất: bỏ); số người tối thiểu để công bố số gộp (đề xuất: 5); giữ bản ký và bảng nối mã bao lâu.
3. Mỗi nhãn có cần đủ hai người xem không (P16-28), chốt cùng HLV trước pilot.

Không tự bắt đầu Prompt 17, SPEC-004 hay pilot.

## Bàn giao sau 16C

- Đọc: [kết quả và giới hạn của thử nghiệm](subject/prompt16c-selection.md), [phép chấm phiên bản 2](subject/prompt16c-evaluation.md), rồi mới tới mã.
- Chạy lại, trong `backend/`, với `WORK` là một thư mục mới trên ổ C (Docker không gắn được ổ D):
  `uv run --offline python -m tests.support.select_clips --set confirm --work WORK`, rồi `select_run --work WORK`, rồi `select_judge` (cần NumPy). Mất khoảng 40 phút trên laptop này.
- Bộ `confirm` nay đã được nhìn thấy. Lần thử sau phải vẽ bộ mới và viết tiêu chí trước.
- Sửa P16-23 hoặc P16-24 xong thì test `xfail(strict)` báo đỏ: bỏ dấu đó, rồi chạy lại cả benchmark.
- Trước khi prototype được chạm vào video người thật: đủ sáu điều kiện mà Security nêu, gồm mẫu đồng ý được duyệt, tài khoản Windows riêng, Owner duyệt phần (b) trên người thật, lớp ngoài như `scripts/predict_clips.py`, lựa chọn và đường bám được đánh dấu riêng tư và có trong danh sách rút lại, container bị giới hạn quyền, và soát bảo mật lại.
