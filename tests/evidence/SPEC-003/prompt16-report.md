# Prompt 16 · báo cáo

Prompt 16 chia ba phiên theo mục 12 của yêu cầu. Yêu cầu còn phải làm, nguyên văn: [phạm vi đã duyệt](prompt16-scope.md). Tiến độ chung: [STATUS](../../../docs/STATUS.md).

| Phiên | Phạm vi | Trạng thái |
|---|---|---|
| **16A** | Bảo vệ dữ liệu người thật, quyền của agent | xong 28/12/2026 ([chi tiết](#phiên-16a)); **chưa đủ điều kiện nhận clip người thật**, chờ Owner |
| **16B** | Nhãn người thực hiện, bộ đánh giá (P14-22, ADR-031 a) | xong 28/12/2026 ([chi tiết](#phiên-16b)); trên người thật `NOT EVALUATED`, chờ Owner xem |
| **16C** | Prototype chọn người, benchmark, chuẩn bị pilot, kiểm thử cuối | chưa bắt đầu |

SPEC-003 giữ `IN_PROGRESS`. 16A và 16B không đổi engine, ngưỡng, model, pipeline mặc định hay giao diện app; 16B đổi hợp đồng của **bộ dữ liệu đánh giá**, không đổi hợp đồng của app.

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
