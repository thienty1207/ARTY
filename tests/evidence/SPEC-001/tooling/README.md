# Prompt 3: sửa lỗi Codex phát hiện, củng cố công cụ và kiểm chứng cuối (Claude Code, 16/12/2026)

Phạm vi: sửa các lỗi Codex Astra tìm thấy ở Prompt 1 và 2, không đổi kiến trúc, stack, phiên bản Python/Flutter,
quyền DB hay cấu hình production. Không bắt đầu SPEC-002. SPEC-001 giữ `DONE`, UI `APPROVED`.
Đường dẫn ngoài Git viết theo `%USERPROFILE%` và `%LOCALAPPDATA%`.

Trạng thái dùng: PASS, FAIL, LIMITED, NOT RUN, PENDING VERIFICATION, BLOCKED.

## Bảng tổng hợp

| Mã | Việc | Trạng thái | Bằng chứng |
|---|---|---|---|
| P3-01 | Vòng đời launcher PostgreSQL MCP | PASS | [postgres-mcp/](postgres-mcp/) |
| P3-02 | Cách ly giữa các dự án (credential, endpoint, đăng ký) | PASS | như trên |
| P3-03 | Cổng video: kiểm tra codec và nhận diện container | PASS | [runtime-audit/](../runtime-audit/) `video-codec-mutation-*.json` |
| P3-04 | Image khớp mã nguồn; UID; rà `audit_native_libs.py` | PASS | `source-after-*.json`, `native-p3-*.json`, `lock-p3-*.json` |
| P3-05 | Context7 | PASS (LIMITED về khớp phiên bản) | [context7-functional-verification.md](context7-functional-verification.md) |
| P3-06 | Quyền Playwright CLI | PASS (có sửa quy tắc) | mục Playwright dưới đây |
| P3-07 | Cảnh báo `hasSize` trên Flutter Web | PASS (đã sửa nguyên nhân trong mã ARTY) | [../ui/hasize-investigation.md](../ui/hasize-investigation.md) |
| P3-08 | Khởi tạo project tự động | PASS một phần, xem mục riêng | mục khởi tạo dưới đây |
| P3-09 | Đồng bộ tài liệu | PASS | STATUS và các README |
| P3-10 | Hồi quy cuối | PASS | mục Hồi quy |
| P3-11 | GitHub và CI | xem dòng Handoff log trong `docs/STATUS.md` | |

## P3-01, P3-02: launcher PostgreSQL MCP (ngoài Git)

Nguyên nhân gốc đã tái hiện: `docker ps -q --format ...` bỏ qua `--format` (Docker CLI 29.10.2 in cảnh báo) nên chỉ in ID,
`pid` là `undefined`, launcher coi container đang sống là mồ côi và `docker rm -f` nó. Hai phiên cùng dự án giết nhau.

Sửa (`%USERPROFILE%\.claude\tools\postgres-mcp\`): bản sao đã khử thông tin riêng ở [postgres-mcp/](postgres-mcp/).

- `lib.mjs`: danh sách container tab-separated không dùng `-q`; parser nghiêm ngặt sáu trường; `decideOrphans` chỉ xoá container
  cùng dự án và cùng server mà tiến trình launcher đã chết hoặc pid bị dùng lại (so dấu thời gian khởi động).
  Trạng thái không rõ, parse lỗi, `docker ps` lỗi: **giữ**, không xoá. Kiểm tra mã thoát của `docker rm`.
- `launch.mjs`: nhận `--project-root`; từ chối nếu cwd ngoài dự án; không dùng credential phẳng cũ; kiểm tra metadata (projectId, tên, cổng, DB);
  tên container và nhãn duy nhất theo phiên; chỉ xoá container của chính nó khi thoát.
- `register.mjs`: chứng minh endpoint trước khi đăng ký (đúng một container compose đang chạy, `working_dir` khớp gốc dự án, đúng cổng,
  `psql` qua IP không loopback trả đúng DB và user). Đăng ký có thể chạy lại, khôi phục nếu lỗi, `--check` không ghi gì.
- Credential theo dự án: `%LOCALAPPDATA%\ClaudeMcpSecrets\<projectId>\<tên>.dpapi` (DPAPI, ACL chỉ tài khoản hiện tại).
  `projectId` là 16 ký tự đầu của sha256 đường dẫn gốc chuẩn hoá. File phẳng cũ **được giữ làm bản sao lưu**, không còn dùng.

Một lỗi thiết kế tìm thêm nhờ test: mật khẩu sai vẫn được chấp nhận vì `postgres:18-alpine` mặc định `trust` cho 127.0.0.1
(PostgreSQL 18 tài liệu hoá điều này); sửa bằng cách kết nối qua IP không phải loopback.

Kiểm thử (`node --test`):

| Bộ | Kết quả | Ghi chú |
|---|---|---|
| `lifecycle.test.mjs` + `register.unit.test.mjs` | 32/32 | 16 ca vòng đời, hồi quy `-q`, danh tính dự án |
| `integration.test.mjs` | 15/15 | Docker thật, `claude mcp` thật, hai dự án tạm, DB giả cổng 25441/25442 |
| `e2e-real.mjs` | 9/9 | hai launcher thật trên đăng ký thật của ARTY, DDL/DML/EXPLAIN/TRUNCATE trên bảng thăm dò, A kết thúc không giết B |

Bằng chứng TDD: khôi phục `-q` làm 7 test đỏ; coi "không rõ" là mồ côi làm 1 test đỏ; cả hai đã trả về nguyên trạng (`cmp`).

Quyết định của owner giữ nguyên: `--access-mode=unrestricted` cho phát triển; vai trò `arty` là superuser (ghi nhận, không đổi).
Container dev `arty-db-1` và volume `arty_db-data`, `arty_redis-data` không bị động tới.

Giới hạn: phiên Claude Code đang mở từ trước khi sửa cần `/mcp` kết nối lại hoặc khởi động lại mới dùng launcher mới
(PENDING VERIFICATION trong phiên tương tác của owner; `claude mcp list` từ shell báo Connected).
`~/.claude.json` có hai khoá cho ARTY (`D:/Working/ARTY` và `d:/Working/ARTY`); khoá thứ hai rỗng, không gộp.

## P3-03: codec và container

Lỗi: cổng `pyav_mov_hevc` chỉ so tên demuxer (`mov,mp4,m4a,3gp,3g2,mj2`, giống nhau cho MP4 và MOV) nên MP4/H.264 được coi là MOV/HEVC.
Sửa: `verify_decoded` kiểm tra codec mong đợi (`h264`/`hevc`) **và** `major_brand` (`isom` cho MP4, `qt` cho MOV, bỏ đệm khoảng trắng,
không chấp nhận `qt2`). Không so `format.name` với "mp4"/"mov". Hồi quy: 5 tổ hợp đúng + các ca sai codec, sai container hai chiều,
thiếu metadata, brand giống nhưng khác, timestamp, pix_fmt, kích thước, số stream, thứ tự frame, FAIL/exit 1 ở mức cổng.
Đo thật: trước sửa cả bốn dòng PASS (dương tính giả tái hiện); sau sửa chỉ tổ hợp đúng PASS, ba mã hoá sai FAIL với thông điệp rõ.

## P3-04: image khớp mã nguồn

`scripts/verify_image_source.py IMAGE --target api|worker|dev` băm mọi file runtime trong image và so với `backend/` (CRLF→LF cho file
văn bản, nhị phân byte đúng), báo thiếu/thừa/đổi/chỉ-khác-EOL, từ chối so sánh rỗng. CI chạy cho image api và worker sau bước build, với `--strict-eol` (checkout CI là LF, nên khác biệt chỉ ở EOL cũng là lỗi; trên máy Windows chế độ mặc định chỉ liệt kê). Bước CI cuối còn chạy **bằng chứng âm tính**: so sánh với bản sao `backend/` bị sửa một file phải thoát 1 (đã chạy cục bộ: `changed: app/__init__.py`, exit 1). Image dev không được CI dựng, nên chỉ kiểm cục bộ.

| Image | ID | Mã nguồn | Lock | ELF thiếu thư viện | UID |
|---|---|---|---|---|---|
| `arty-api:latest` (trước, cũ) | `88493c7fe80c` | **FAIL**: `runtime_check.py`, `video_checks.py` đổi, thiếu `image_source.py` | | | |
| `arty-worker:latest` (trước, cũ) | `bc4d18ea4799` | **FAIL**: như trên | | | |
| `arty-api:latest` | `ca66f3c9bcd1` | 36/36 PASS | 39/39 | 0 / 33 | 10001 (`--expect-uid`) |
| `arty-migrate:latest` | `c037b44a09e7` | 36/36 PASS | 39/39 | 0 / 33 | 10001 (`--expect-uid`) |
| `arty-worker:latest` | `e2a85f34dee9` | 32/32 PASS | 59/59 | 0 / 265 | 10001 (gate `asserted: true` và `--expect-uid`) |
| `arty-test-worker:local` | `bed134a2f378` | 32/32 PASS | | | |
| `arty-test-check:local` (dev) | `25f551cf9d79` | 77/77 PASS | 71/71 | 0 / 266 | 0 (root, theo thiết kế) |

UID: Dockerfile dùng một `ARG ARTY_UID=10001` cho cả `useradd` và `ARTY_EXPECTED_UID` của stage worker; cổng video có kiểm tra `runtime_uid` (worker thật: `asserted: true`);
image dev không khai báo nên chỉ báo cáo. `audit_native_libs.py --expect-uid 10001` kiểm UID của image api, migrate và worker (CI chạy cho api và worker; negative: `--expect-uid 0` trên image api thoát 1). `audit_native_libs.py` dùng `app/tools/ldd_report.py`: ldd thoát khác 0, in rỗng hoặc
dòng lạ bị coi là lỗi của chính cuộc kiểm tra, không còn tính là sạch; exit 1 cả khi không có `--fail-on-missing`.
Smoke của Codex (`arty_worker_smoke.py`): 11 PASS, 0 FAIL, 1 INFO. Không xoá image cũ nào.

## P3-06: quyền Playwright CLI

Phát hiện: quy tắc `ask` `Bash(playwright-cli run-code:*)` chỉ khớp lệnh gọi thường. Tài liệu quyền của Claude Code nêu rõ quy tắc Bash
không khớp cùng chương trình khi gọi dưới dạng khác (ví dụ chèn cờ trước lệnh con), còn skill hướng dẫn dùng `playwright-cli -s=<phiên> ...`.
Dạng `playwright-cli -s=x run-code ...` do đó rơi vào `allow` `Bash(playwright-cli:*)`. Đã sửa: thêm quy tắc `ask` cho cả hai dạng
với `run-code`, `state-load`, `state-save`, `upload`, `attach` (chạy mã Node, đọc/ghi file, đưa file cục bộ lên trang, gắn vào trình duyệt đang chạy).
Chỉ đổi `permissions.ask`; sao lưu `settings.json.before`. Không bật bypassPermissions, không thêm Playwright MCP.
Giới hạn: quy tắc `ask` không phải ranh giới bảo mật; `eval`, `goto`, `route`, `cookie-*` vẫn được `allow`. Việc kiểm thử bản thân bộ so khớp quyền
không chạy được ở chế độ auto, nên hiệu lực của quy tắc mới dựa trên tài liệu, **chưa đo trực tiếp** (PENDING VERIFICATION).

Chức năng (fixture tổng hợp trên 127.0.0.1, phiên đặt tên `p3audit`): mở trang, console (log và warn có), mạng (`data.json` 200),
resize 390/820/1280, Light/Dark (đo `prefers-color-scheme` và nền), screenshot, đóng phiên. Trình duyệt: Chromium headless-shell 1259,
hồ sơ tạm cô lập, **không phải Brave** và không dùng hồ sơ cá nhân. Sau khi đóng: 0 tiến trình Playwright còn lại, hồ sơ tạm của lần chạy bị xoá,
máy chủ fixture đã dừng bằng PID của chính nó. Ba thư mục `playwright_chromiumdev_profile-*` cũ hơn trong thư mục tạm không phải của lần chạy này, để nguyên.

## P3-08: khởi tạo project tự động (hai dự án tổng hợp A/B ngoài ARTY)

| Hành vi | Cách kiểm | Kết quả |
|---|---|---|
| Chỉ dẫn toàn cục (workflow, RTK) được nạp ở dự án mới | `claude -p` không công cụ, hỏi nội dung ngữ cảnh | **Đã kiểm**: có ở A và B |
| `postgres-arty-dev` không có ở dự án khác | `claude mcp list` tại A và B | **Đã kiểm**: 0 |
| Context7 là toàn cục | như trên | **Đã kiểm**: Connected ở A, B và ARTY |
| `CLAUDE.md` và `AGENTS.md` của dự án | A (có cả hai) và B (chỉ `AGENTS.md`) chưa tin cậy; ARTY đã tin cậy làm đối chứng | Ở A, B **không** nạp; ở ARTY nạp cả hai. Tương quan với cờ tin cậy (`hasTrustDialogAccepted`); chưa cô lập nhân quả vì cần sửa `~/.claude.json` |
| Mở thư mục không chạy cài đặt, migration, SQL | chỉ ghi nhận: sau `claude mcp list` và `claude -p` ở A/B, không có container, tệp hay thay đổi mới trong ARTY | **LIMITED**: không giám sát tiến trình trong lúc mở, nên chưa chứng minh được là không có gì chạy |
| Tool `mcp__postgres-arty-dev__*` xuất hiện ở ARTY trong phiên mới | `claude -p` không thấy tool (MCP có thể hoãn nạp) | **PENDING VERIFICATION**: cần phiên tương tác của owner |
| Hành vi theo chỉ dẫn (chọn công cụ, không đụng DB khác) | chỉ là chỉ dẫn văn bản | **Chỉ là chỉ dẫn**, không có cơ chế cưỡng chế |

## Hồi quy cuối

| Kiểm tra | Kết quả |
|---|---|
| Ruff check/format, Pyright (backend, scripts) | sạch, 0 lỗi |
| `pytest -m "not integration"` trên host | 146 passed, 9 skipped (9 cần extra `worker`, chạy trong image) |
| `scripts/test_backend.py` (Linux) | 174 passed, 1 skipped; cổng video 19 PASS, 0 FAIL, 2 INFO |
| `smoke_backend_stack.py` | 13/13 |
| `verify_test_isolation.py` | 17/17, volume `arty_*` không đổi |
| Image: lock, ELF, source, UID, Codex smoke | bảng P3-04 |
| `flutter pub get --enforce-lockfile`, `analyze`, `test` | sạch, 27/27 |
| Build web debug và release, `check_release_build.py` | ALL CHECKS PASSED |
| `flutter build apk --debug` | build thành công (chỉ build, chưa cài lên máy) |

Chuỗi công cụ (phiên bản đo ngày 16/12/2026): Claude Code 2.1.348, RTK 1.3.0, ccusage 20.1.3, gh 2.106.1, Docker 29.10.2, uv 0.13.15,
Node 26.15.0, Playwright CLI 0.1.26, Flutter 3.50.3, Dart 3.14.3, Pyright 1.1.414, Ruff 0.17.7.
Hook `PreToolUse` cho `Bash`, status line kiểu `command`, năm plugin bật (context7, dart-and-flutter, graphify, mattpocock-skills, pyright-lsp).
Graphify: chỉ mục ở `073f1b7`, cũ hơn HEAD `dc3952e` lúc đo (index phía máy chủ, không tự làm mới được từ đây).

## Rà soát bằng skill `code-review` (hai trục, sub-agent chỉ đọc)

Rà `dc3952e...HEAD` bằng hai sub-agent chỉ đọc (Standards, Spec). Em kiểm lại từng phát hiện trong mã trước khi sửa.

| Phát hiện | Xử lý |
|---|---|
| Thiếu dòng Handoff log và STATUS | Đã thêm (commit tài liệu cuối) |
| Test UID tautological (`"0" in error`) | Sửa: so khớp toàn bộ thông điệp |
| Test UID sai định dạng chỉ kiểm `ok is False` | Sửa: kiểm thông điệp nêu `ARTY_EXPECTED_UID` |
| `assert verify(...)` luôn đúng, pattern `"frame"` lỏng | Sửa: kiểm `major_brand` trả về, pattern `frame \d+ mean` |
| UID 10001 lặp ở hai chỗ trong Dockerfile | Sửa: một `ARG ARTY_UID` |
| Không có kiểm UID cho api/migrate | Sửa: `audit_native_libs.py --expect-uid`, CI chạy |
| Không có bằng chứng âm tính trong CI | Sửa: `--source` và bước CI phải thấy exit 1 |
| Chuẩn hoá CRLF che giấu khác biệt EOL | Sửa: `--strict-eol` cho CI (mặc định vẫn lỏng trên Windows vì checkout là CRLF) |
| `line_is_static`, chú thích sai ở `verify_image_source.py` | Gộp, xoá |
| NamedTuple thay cho `list[str]`, `dict[str, object]` (Primitive Obsession); trùng mẫu gửi module vào container giữa hai script | **Không sửa** (judgement call, ngoài phạm vi sửa lỗi) |
| `except A, B:` (PEP 758) khó đọc | **Không sửa**: là đầu ra của `ruff format` trên Python 3.14 đã ghim |
| Nút toolbar xuất hiện chậm một khung hình là thay đổi UI | Ghi nhận ở STATUS cho Owner xem lại theo UI-REVIEW; chưa duyệt lại |
| Test Dart chỉ khoá "chip chưa có ở khung hình đầu", không khoá cơ chế focus | **Chấp nhận**, đã mô tả trung thực trong điều tra |
| `isom`/`qt` gắn với brand PyAV ghi cho fixture tổng hợp | Chấp nhận (đã ghi chú trong mã) |

# Prompt 3.1: bản vá sửa lỗi cuối (Claude Code, 16/12/2026)

Phạm vi: sửa các lỗi Codex Astra tìm thấy khi kiểm chứng độc lập Prompt 3. Không đổi kiến trúc, stack, phiên bản Python/Flutter,
quyền DB (`--access-mode=unrestricted`, role `arty` giữ nguyên), model hay effort. Không bắt đầu SPEC-002; SPEC-001 giữ `DONE`, UI `APPROVED`.
Đường dẫn ngoài Git viết theo `%USERPROFILE%` và `%LOCALAPPDATA%`. Bản sao trong [postgres-mcp/](postgres-mcp/) trùng byte với bản đang chạy
(không có khác biệt do khử thông tin riêng; credential, URI và tên tài khoản không nằm trong Git).

## Bảng kết quả

| Mã | Phát hiện | Tái hiện | Nguyên nhân gốc | Sửa | Test âm | Trạng thái |
|---|---|---|---|---|---|---|
| P31-01 | Môi trường PowerShell | Mô phỏng: module `Microsoft.PowerShell.Security` mới hơn nhưng không nạp được đặt trong `PSModulePath` thừa kế làm `ConvertTo-SecureString` lỗi "module could not be loaded". Môi trường thật của Codex không có trong máy này | Cả ba lệnh `powershell.exe` (`windowsLauncherStart`, `dpapiProtect`, `dpapiUnprotect`) truyền `{...process.env}`, nên `PSModulePath` của tiến trình cha (edition khác) lọt xuống Windows PowerShell | `powershellEnv()` bỏ `PSModulePath` (mọi kiểu chữ) chỉ trong môi trường tiến trình con; biến toàn cục, user/machine, profile, registry, DPAPI không đổi | Đột biến (giữ lại biến) làm 2 test đỏ; khôi phục byte-đúng | PASS cho cơ chế mô phỏng; LIMITED: chưa chạy bằng môi trường thật của Codex |
| P31-02 | Tương thích DPAPI | như trên | như trên | Lỗi phân loại: `executable`, `module-load`, `dpapi-encrypt`, `dpapi-decrypt`, `permission`, `timeout`; thông điệp chỉ từ bảng cố định, stderr không bao giờ được chép | test `failures are told apart`, credential hỏng, credential trống, credential ghi theo cách cũ vẫn giải mã được | PASS |
| P31-03 | Danh tính endpoint lúc khởi động | `launch.mjs` chỉ so khớp gốc dự án, tên, cổng, database | Việc chứng minh endpoint chỉ nằm trong `register.mjs` | `verifyEndpoint`, `metadataProblem`, `passwordOf` chuyển vào `lib.mjs` dùng chung (register và launch cùng gọi); launcher kiểm gốc dự án, metadata, host, cổng, database, **user**, Compose project và service, truy vấn có kiểm mật khẩu, trước khi chạy container; tìm container theo nhãn Compose, không theo ID | 22 test integration thật (DB dừng, dựng lại, thư mục khác, sai cổng/user/database/service, thiếu hoặc hỏng metadata, metadata của dự án khác, credential hỏng); không có thông điệp chứa mật khẩu; đột biến bỏ `verifyEndpoint` làm test treo (launcher không từ chối) | PASS |
| P31-04 | Rollback đăng ký | `register.mjs` đổi tên credential rồi metadata ở hai bước riêng | Không có hoàn tác sau bước cuối | Hoàn tác theo thứ tự ngược (metadata, credential, mục MCP); bước cuối kiểm credential giải mã khớp metadata; nếu chính hoàn tác lỗi thì báo "rollback is INCOMPLETE", không báo thành công | 7 test (rename thứ hai lỗi, đăng ký không xác minh được, credential-metadata lệch, hoàn tác lỗi, DB không chạy, `-Check`), mật khẩu synthetic cần mã hoá URL | PASS |
| P31-05 | Đích image Docker | `verify_image_source.py arty-api:latest --target worker` exit 0; `arty-test-check:local --target api` exit 0 (Codex chạy) | `snapshot()` chỉ đọc thư mục của target được hỏi, image thừa vẫn qua | Nhãn `io.arty.image-target` ở stage cuối `api`, `worker`, `dev`; script so nhãn với `--target` trước và độc lập với băm; thiếu nhãn là `missing target metadata`; chẩn đoán tách: target mismatch, missing target metadata, source mismatch, dependency mismatch (`verify_image_lock.py`), docker failure | 31 test; ma trận thật [runtime-audit/target_matrix_p31.txt](../runtime-audit/target_matrix_p31.txt); 3 bước âm mới trong CI | PASS (CI: xem Handoff log) |
| P31-06 | Tài liệu workflow toàn cục | `dev-workflow.md` ghi `register.ps1 -Name ...` thiếu tham số bắt buộc | Tài liệu cũ | Viết lại mục 2 (ngoài Git): phát hiện, khởi động đúng service, `-Check`, đăng ký, kiểm tra, bảng thông điệp, dự án không có PostgreSQL hoặc Compose, giới hạn thật; thêm `detect.mjs` chỉ-đọc | 15 test cho `detect.mjs`; chạy thật trên dự án synthetic (bên dưới) | PASS cho phần chạy được; hướng dẫn cho Claude vẫn là chỉ dẫn, không tự động hoá khởi tạo |
| P31-07 | Đăng ký tự động | Dự án synthetic Compose (service `database`, `.env` có mật khẩu chứa ký tự đặc biệt) | | Quy trình đúng như tài liệu | `-Check` -> `absent`; đăng ký -> `added`; chạy lại -> `unchanged`; một khoá dự án duy nhất; ARTY không đổi (băm credential và metadata trùng, vẫn `Connected`); không in credential; e2e MCP thật 9/9 trên DB synthetic; dọn sạch container, mạng, credential, đăng ký | PASS |
| P31-08 | Context7 | Một cặp `resolve-library-id` + `query-docs` (Docker Compose, nội dung chung, không dữ liệu ARTY) | | | | PASS: kết nối và xác thực hoạt động, tài liệu truy xuất thật; LIMITED về phiên bản: tài liệu là v2.40.3, Compose cài là 5.8.1 |
| P31-09 | Quyền Playwright | Claude Code không có lệnh đánh giá hay chạy thử khớp quy tắc quyền (`claude --help` chỉ có cờ cho phép/bỏ qua) | | | | **LIMITED — Configuration reviewed, runtime permission matching not independently verified.** Không dùng phiên lồng nhau hay thao tác nhạy cảm để thử |
| P31-10 | Brave | Codex Astra đo (không phải Claude) | | | | Ghi trong [hasize-investigation.md](../ui/hasize-investigation.md); Safari iOS chưa chạy lại |

Điều tra phụ phát hiện trong lúc làm (đều sửa): URI `127.0.0.1` do `detect.mjs` tạo không dùng được trong container MCP (loopback là chính container);
image không có nhãn nào làm `{{.Config.Labels}}` lỗi mẫu và bị báo nhầm là lỗi Docker.

## Kiểm chứng cuối

| Hạng mục | Kết quả |
|---|---|
| Launcher: unit + vòng đời + PowerShell + danh tính endpoint + `detect` | 82 PASS, 0 FAIL ([unit-tests-output.txt](postgres-mcp/unit-tests-output.txt)) |
| Launcher: integration với Docker và `claude mcp` thật | 22 PASS ([integration-tests-output.txt](postgres-mcp/integration-tests-output.txt)) |
| MCP thật trên DB `arty` (hai phiên, DDL/DML trên bảng `p3_probe_*` rồi xoá) | 9 PASS, 0 FAIL ([e2e-real-arty-output.txt](postgres-mcp/e2e-real-arty-output.txt)); không còn container `pgmcp-*` |
| Ruff, Ruff format, Pyright (trong image dev) | sạch, 0 lỗi |
| pytest trong Docker (`scripts/test_backend.py`) | 190 passed, 16 skipped (các test dùng `scripts/` hoặc Docker chỉ chạy trên host và CI) |
| pytest trên host (`-m "not integration"`) | 177 passed, 9 skipped |
| Cổng video | 19 PASS, 0 FAIL, 2 INFO (FFmpeg và PortAudio không cài, đúng thiết kế) |
| `smoke_backend_stack.py` | 13/13 |
| `verify_test_isolation.py` | 17/17; volume `arty_db-data`, `arty_redis-data` không đổi |
| Smoke worker (`arty_worker_smoke.py`) | exit 0 ([arty_worker_after_p31.json](../runtime-audit/arty_worker_after_p31.json)) |
| 5 image (`arty-api`, `arty-migrate`, `arty-worker`, `arty-test-worker`, `arty-test-check`): nguồn `--strict-eol`, khoá, thư viện native, Python 3.14.11 | 20/20 PASS (`*-p31-*.json`) |
| Ma trận đích: 5 cặp đúng PASS; 10 cặp sai FAIL do target-mismatch; image cũ không nhãn FAIL "missing target metadata"; đúng nhãn nhưng lệch nguồn FAIL "source mismatch" | như dự kiến, [target_matrix_p31.txt](../runtime-audit/target_matrix_p31.txt) |
| Frontend | không đổi mã; dùng lại bằng chứng Prompt 3 (27 test, quét release) |

## Rà soát bằng skill `code-review` (hai trục, sub-agent chỉ đọc)

Đã xác minh từng phát hiện trước khi sửa.

| Trục | Phát hiện | Xử lý |
|---|---|---|
| Standards | `detect.mjs --uri` có thể in mật khẩu ra terminal | sửa: từ chối khi stdout là TTY (`mayPrintUri`) |
| Standards | `register.mjs` ghép `e.message` thô vào thông điệp | sửa: dùng `e.code ?? e.name` |
| Standards | mã chết (`void label`), `workingDirMatches` luôn true | xoá |
| Standards | test 5432 đặt tên quá đà; `detect` thiếu test `isRunning`/`readCompose` | sửa tên, thêm ca cổng 5432 thật và test cho hai hàm |
| Standards | hàng `parametrize` trùng | xoá |
| Spec | không có test "credential cũ vẫn dùng được" | thêm: credential ghi bằng môi trường kế thừa như trước vẫn giải mã |
| Spec | rollback nuốt lỗi hoàn tác, vẫn báo "rolled back" | sửa: đếm bước hoàn tác lỗi, báo INCOMPLETE; có test |
| Spec | lỗi đọc giờ khởi động không lộ loại lỗi | sửa: `onError(kind)`; launcher log loại lỗi |
| Spec | `passwordOf` ném `URIError` làm launcher đổ stack | sửa: thông báo rõ, exit 2 |
| Cả hai | tách `endpoint.mjs`, enum cho mã lỗi, `detect.mjs` ngoài yêu cầu, bước `compose up` trong tài liệu | giữ nguyên: đánh giá thiết kế, không phải lỗi; `detect.mjs` chỉ đọc và cần để quy trình chạy được |

## Giới hạn còn lại

- Môi trường PowerShell thật của Codex không tái tạo được trên máy này; kiểm chứng bằng module giả không nạp được trong `PSModulePath`. Codex nên chạy lại launcher đã đăng ký từ môi trường của mình.
- Launcher xác minh endpoint từ trong container (nhãn Compose, `docker port`, `psql`), không kết nối qua `host:port` mà MCP sẽ dùng. `hostname -i` trả nhiều địa chỉ trên container nhiều mạng có thể gây báo "credential" nhầm.
- CI chứng minh đích api và worker; cặp Dev/Dev và Migrate(API)/API chỉ có trong bằng chứng cục bộ và test Python (CI không dựng image dev).
- Tệp `.prev` của credential còn lại sau đăng ký và rollback (đã mã hoá DPAPI). DB phát triển không chạy thì launcher dừng trước khi dọn container mồ côi của chính dự án đó.
- Chạy `launch.mjs` rồi đóng stdin ngay có thể để lại một container `Created`; lần khởi động sau dọn nó (tồn tại từ trước).
- Quyền Playwright: LIMITED như bảng. Safari iOS và thời điểm nút toolbar trễ một khung hình: chờ Owner xác nhận riêng.

# Prompt 3.2: bản vá hai lỗi cuối (Claude Code, 16/12/2026)

Phạm vi: chỉ hai lỗi Codex Astra tìm thấy khi kiểm chứng độc lập Prompt 3.1, cộng dọn khoảng trắng bằng chứng. Không đổi backend, Dockerfile, Flutter, CI,
quyền DB (`--access-mode=unrestricted`, role `arty`), model hay effort. Không bắt đầu SPEC-002.

## Kết quả Codex Astra đã xác minh (chuyển giao qua prompt của Owner, Claude không tự chạy lại phần môi trường của Codex)

PostgreSQL MCP chạy trực tiếp trong môi trường PowerShell thật của Codex không cần workaround, `PSModulePath` của tiến trình cha giữ nguyên; hai launcher chạy
đồng thời (mỗi launcher 9 tool, đúng database `arty`), dừng A không ảnh hưởng B, dừng cả hai còn 0 container thử nghiệm; ma trận image 5 đúng PASS, 10 sai bị từ chối,
image không nhãn bị từ chối; quy trình `dev-workflow.md` mục 2 trên dự án Compose synthetic (absent, added, unchanged, same; Connected; không trùng; đã dọn);
Windows 177 passed/9 skipped/20 deselected; CI Docker 190 passed/16 skipped; smoke 13/13; cách ly 17/17; `main` và `headSha` CI `49807798986` khớp; volume dev còn nguyên.
Điều này đóng giới hạn "môi trường PowerShell thật của Codex chưa được chạy lại" của Prompt 3.1.

## Bảng kết quả

| Mã | Phát hiện | Tái hiện | Nguyên nhân gốc | Sửa | Test âm (trước, sau) | Trạng thái |
|---|---|---|---|---|---|---|
| P32-01 | Rollback đăng ký MCP có thể báo thành công giả | Codex tái hiện bằng fault injection; Claude tái hiện lại bằng 14 test mới trên `register.mjs` cũ: 10 FAIL, 4 PASS ([prompt32-before-fix-output.txt](postgres-mcp/prompt32-before-fix-output.txt)). Ca A: `add` lỗi rồi `add-json` khôi phục `ok=false` mà vẫn báo "previous registration was restored"; ca B: rename credential lỗi, undo `add-json` `ok=false` mà vẫn báo "rolled back (EIO)"; entry cũ thực tế đã mất | `claude()` trả `{ok,out}` thay vì ném lỗi; `rollback()` chỉ đếm bước ném ngoại lệ; đường "add lỗi" gọi `add-json` không kiểm `.ok`; bước undo của entry không kiểm `.ok` và không đối chiếu kết quả | Một hàm `restoreEntry` dùng cho cả hai đường: kiểm `.ok` của `remove` và `add-json`, coi ngoại lệ của CLI là `ok=false`, rồi đọc lại `~/.claude.json` và so với entry trước (một CLI nói "ok" mà không làm cũng bị bắt). Chỉ khi đọc lại khớp mới được nói "restored and verified". Lỗi không đưa đầu ra CLI vào thông báo. Mọi bước undo độc lập vẫn được thử; thất bại ghi `rollback is INCOMPLETE (N step(s))` | 14/14 sau sửa | PASS |
| P32-02 | Test "legacy DPAPI" thất bại trong Codex | Claude tái hiện: chạy test cũ với tiến trình cha có `PSModulePath` không tương thích, 1 FAIL / 10 PASS | Fixture tự tạo payload cũ bằng Windows PowerShell kế thừa `PSModulePath` không tương thích, nên hỏng ở `assert.equal(written.status, 0)` trước khi kiểm tra mã giải mã | Fixture `legacyPayload()` độc lập với mã đang test (không dùng `powershellEnv`/`dpapiProtect`): đúng script của bản cũ, môi trường con của chính fixture bỏ `PSModulePath` (viết ngay trong test). Tách thành 4 test: payload cũ giải mã được; giải mã được khi cha có module không tương thích; fixture hoạt động với mọi `PSModulePath`; payload do mã mới ghi đọc được bằng PowerShell thường. Không skip, không đổi `PSModulePath`/profile/registry toàn cục, không xoá test về module không tương thích | 14/14 ở ba kiểu môi trường cha: thường, không có `PSModulePath`, `PSModulePath` không tương thích | PASS |
| P32-03 | Khoảng trắng thừa trong bằng chứng | `git diff --check 0e6821c...e117928` | dòng trống cuối file và khoảng trắng cuối dòng | Cắt khoảng trắng, giữ một xuống dòng cuối; nội dung không đổi (diff chỉ vài dòng) | `git diff --check` sạch | PASS |

Ghi chú test 11b: lần viết đầu của tôi sai (một `add-json` thật sau `remove` giả đã khôi phục đúng nên không có gì để bắt); đã đổi sang kịch bản không có entry cũ, nơi chỉ `remove` giả mới để entry mới ở lại.

## 12 ca hồi quy yêu cầu ([rollback.test.mjs](postgres-mcp/test/rollback.test.mjs), mỗi test một thư mục dự án và kho credential riêng, không phụ thuộc thứ tự)

| Ca | Test |
|---|---|
| 1 | `1. a successful registration ...` |
| 2 | `2. a refusal before anything is written leaves an existing registration untouched` (dùng thêm test cũ trong `endpoint-identity.test.mjs`) |
| 3 | `3. add fails and the old entry is restored and VERIFIED` |
| 4 | `4. ... add-json returns ok=false: INCOMPLETE` |
| 5 | `5. ... the restore throws: INCOMPLETE` |
| 6 | `6. ... the rollback's remove returns ok=false` |
| 7 | `7. ... the rollback's add-json returns ok=false` |
| 8 | `8. the credential rename fails and the entry rollback fails` |
| 9 | `9. the metadata rename fails and the entry rollback fails` (credential và metadata vẫn được khôi phục) |
| 10 | `10. several rollback steps fail` (đếm đủ 3 bước, mọi bước độc lập vẫn được thử) |
| 11 | `11.` và `11b.` (đọc lại registration bắt CLI "nói dối") |
| 12 | `12. neither the credential nor the CLI's own output reaches an error message` (CLI in một chuỗi giả, mật khẩu, URI mã hoá) |

Tất cả dùng mật khẩu synthetic cần mã hoá URL, `claude` giả sửa một `.claude.json` tạm và Docker giả; không có fault injection trên đăng ký thật của ARTY.

## Kiểm chứng

| Hạng mục | Kết quả |
|---|---|
| Launcher, unit/vòng đời/PowerShell/danh tính endpoint/rollback/detect | 99 PASS, 0 FAIL ([unit-tests-output.txt](postgres-mcp/unit-tests-output.txt)) |
| Launcher, integration với Docker và `claude mcp` thật | 22 PASS ([integration-tests-output.txt](postgres-mcp/integration-tests-output.txt)) |
| Toàn bộ 121 test chạy lại khi tiến trình cha có `PSModulePath` không tương thích (giống Codex) | 121 PASS, 0 FAIL, 0 skipped |
| MCP thật trên DB `arty` | 9 PASS, 0 FAIL ([e2e-real-arty-output.txt](postgres-mcp/e2e-real-arty-output.txt)): hai phiên, danh tính `arty`/`arty` (PostgreSQL 18.7), EXPLAIN, DDL+DML trên bảng `p3_probe_*` rồi xoá, 0 container sau khi kết thúc |
| Đăng ký ARTY | `claude mcp get`: Connected, Local config, `--project-root D:\Working\ARTY postgres-arty-dev --access-mode=unrestricted`; một khoá dự án duy nhất, không có bản user-scope; `register.ps1 -FromLegacy -Check`: `registration=same`, `unrestricted`, `localhost:15432/arty` user `arty`; băm credential và metadata không đổi |
| Bản sao trong Git | khớp byte với launcher đang chạy (`cmp` mọi file) |
| Backend, Docker, Flutter, CI | không đổi mã trong Prompt 3.2, không chạy lại (kết quả Prompt 3.1 và của Codex ở trên vẫn là bằng chứng hiện hành) |

## Giới hạn còn lại

- Rollback chỉ kiểm được trạng thái trong `~/.claude.json` và hai file credential; không có cách độc lập để biết Claude Code đang chạy đã nạp lại entry hay chưa (cần `/mcp` hoặc mở lại như mọi đăng ký).
- Các giới hạn khác của Prompt 3.1 còn nguyên (launcher xác minh từ trong container; CI chỉ chứng minh đích api và worker; tệp `.prev`; Safari iOS; quyền Playwright LIMITED; Graphify chậm commit).
- Thời điểm nút toolbar trễ một khung hình: Owner chưa xác nhận riêng nếu chưa làm; không đổi.

