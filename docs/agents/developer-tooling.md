# Developer tooling · ARTY

Hướng dẫn chọn công cụ cho agent và contributor. **Không công cụ nào dưới đây là điều kiện để build hoặc chạy ARTY.** Thiếu công cụ thì dùng cách thay thế ở cột cuối và ghi `NOT RUN` hoặc `LIMITED` kèm lý do. Agent nào của Claude Code dùng công cụ nào: xem [đội agent](multi-agent.md#skill-và-công-cụ).

| Cần | Công cụ | Quy tắc dùng | Khi không có |
|---|---|---|---|
| Tài liệu thư viện ngoài, API, cảnh báo deprecated | Context7 | Xem phiên bản thật trong `backend/pyproject.toml`, `backend/uv.lock`, `frontend/pubspec.lock` trước. Lấy tài liệu đúng phiên bản nếu có; Context7 thường chỉ có bản gần nhất hoặc bản hiện hành, nên đọc dòng "Version note" trong kết quả và đối chiếu mã đã cài. Kiểm kết quả trả về có đúng chủ đề, không chỉ tin điểm benchmark. Không gửi mã riêng, dữ liệu, secret hay video. Kết quả Context7 không chứng minh tương thích runtime; vẫn cần import và test chức năng (xem [S001](../../tests/evidence/SPEC-001/README.md)). | Tài liệu chính thức của thư viện |
| Kiểm tra giao diện web, ảnh chụp, console, mạng, viewport | `playwright-cli` | Dùng dữ liệu synthetic và hồ sơ trình duyệt tạm, đóng phiên khi xong. Playwright chạy Chromium headless-shell với hồ sơ tạm cô lập, không phải Brave. Quy tắc quyền toàn cục hỏi trước khi chạy `run-code`, `state-load`, `state-save`, `upload`, `attach`, kể cả khi có cờ phiên (`playwright-cli -s=<phiên> run-code`); đây không phải ranh giới bảo mật. Chromium không chứng minh Brave; viewport giả lập không chứng minh thiết bị thật. Flutter Web cần bật semantics trước khi đọc cây (`flt-semantics-placeholder`); phần vẽ canvas không có DOM. | `flutter test`, `integration_test`, Brave thủ công theo [UI-REVIEW](../UI-REVIEW.md) |
| Kiểm tra DB phát triển, SQL, EXPLAIN, migration | PostgreSQL MCP, máy chủ `postgres-arty-dev` | Chỉ trỏ tới service `db` của Compose project `arty` (host `127.0.0.1:15432`, database `arty`). Launcher nhận `--project-root` và credential riêng theo dự án; xem mục dưới. Không dùng cho DB test của `compose.test.yaml`, production hay project khác. Đổi schema chính thức vẫn qua Alembic. Dùng bảng thử tên `mcp_probe_<hex>` và dọn sau khi thử. Trong đội agent, chỉ `arty-backend-engineer` dùng và tự chạy SQL không cần hỏi; phiên Owner tự mở ngoài đội cũng dùng được ([chi tiết](multi-agent.md#postgresql-dev-ai-dùng-được)). | `docker compose exec db psql`, test backend theo README |
| Phân tích Flutter, widget, hot reload | Dart & Flutter MCP, `flutter analyze/test` | Playwright bổ sung kiểm tra trình duyệt, không thay thế. | `flutter` CLI |
| Quan hệ trong mã, ảnh hưởng thay đổi | Graphify | Đối chiếu `commitSha` với `HEAD`; đọc file hiện tại khi graph cũ hoặc thiếu. Claude Code dùng kết nối Graphify của tài khoản claude.ai, chỉ công cụ đọc. | `rg`, đọc trực tiếp |
| Kiểu Python | Pyright (LSP hoặc CLI) | Theo cấu hình strict của backend. | `uv run pyright` |
| Quy trình theo skill | Matt Pocock Skills; skill Flutter và Dart chính chủ; `docker-skills` và `property-based-testing` (cài riêng cho ARTY) | Chỉ gọi skill phù hợp (`tdd`, `diagnosing-bugs`, ...) và ghi đã dùng skill nào. Trong Claude Code, skill tự tạo agent như `code-review` bị chặn; QA và Security thay phần này. Quy ước theo [AGENTS](../../AGENTS.md#agent-skills). | Làm tay theo SPEC |

## Dữ liệu người thật

Không công cụ nào ở trên được trỏ vào dữ liệu người thật: [quy tắc và các lớp bảo vệ](data-privacy.md). Riêng từng loại:

- **Trình duyệt:** `playwright-cli` với hồ sơ tạm và clip tổng hợp hoặc có giấy phép. Không nối vào trình duyệt Owner đang mở trang gán nhãn.
- **Docker:** không gắn thư mục cha chứa `arty-private`; image `backend` loại sẵn các thư mục và video này.
- **Máy chủ MCP:** chạy bằng quyền của tài khoản Windows, ngoài tầm quy tắc đọc file. Hook chỉ xem được tham số của lời gọi.
- **Graphify:** chỉ thấy file đã push.

## Bảo vệ credential và tách biệt database

- Không ghi URI, mật khẩu hay nội dung `.env` vào Git, STATUS, evidence hay báo cáo. Kết nối của PostgreSQL MCP nằm ngoài repo, đăng ký ở phạm vi local của máy từng người dùng, không ở `.mcp.json` dùng chung.
- Mỗi project dùng máy chủ MCP riêng `postgres-<project>-dev` (hoặc `-test`). Không tự nối DB production, staging hay DB của project khác.
- Quyền SQL ở chế độ không giới hạn chỉ áp dụng cho DB phát triển hoặc test đã xác minh và công việc được giao. Không dùng nó để đổi hay xóa dữ liệu nghiệp vụ ngoài phạm vi, và không bỏ qua migration.
- Role `arty` trong DB phát triển là superuser do image `postgres` tạo; `pg_stat_statements` có sẵn nhưng chưa nạp và `hypopg` chưa có, nên `get_top_queries` và gợi ý index là `LIMITED`. Không cài extension hay khởi động lại DB chỉ vì lý do đó.

## Launcher PostgreSQL MCP và cách ly theo dự án

Launcher và script đăng ký nằm ngoài Git, trong `%USERPROFILE%\.claude\tools\postgres-mcp\`; bản sao đã khử thông tin riêng, test và kết quả chạy ở [tests/evidence/SPEC-001/tooling/](../../tests/evidence/SPEC-001/tooling/README.md).

- Mỗi dự án có credential DPAPI và metadata riêng (`%LOCALAPPDATA%\ClaudeMcpSecrets\<projectId>\`); `projectId` lấy từ đường dẫn gốc chuẩn hoá. Launcher từ chối chạy nếu thiếu `--project-root`, nếu thư mục làm việc nằm ngoài gốc dự án hoặc nếu thiếu credential của chính dự án đó. Không có credential dự phòng.
- Đăng ký chứng minh endpoint trước khi ghi: đúng một container Compose đang chạy, `working_dir` khớp gốc dự án, đúng cổng, đúng database và user. Chạy lại được và có `-Check` chỉ kiểm tra. Cú pháp đúng (cả ba tham số đầu bắt buộc):

  ```powershell
  .\register.ps1 `
    -Name postgres-<project>-dev `
    -ComposeProject <compose-project> `
    -Service <database-service> `
    -ProjectRoot <canonical-project-root>
  ```

  `detect.mjs` (chỉ đọc) tìm Compose project, service PostgreSQL, cổng, database và user từ `docker compose config --format json`; quy trình đầy đủ ở `%USERPROFILE%\.claude\docs\dev-workflow.md` mục 2. Credential, metadata và đăng ký được ghi cùng nhau và hoàn tác nếu một bước sau thất bại.
- **Mỗi lần khởi động** launcher chứng minh lại endpoint (gốc dự án, metadata, host, cổng, database, user, Compose project và service, truy vấn có kiểm tra mật khẩu). Container được tìm theo nhãn Compose, không theo ID, nên service dựng lại vẫn qua. DB chưa chạy hay không xác minh được thì launcher dừng với lý do rõ; không chuyển sang endpoint khác, không dùng PostgreSQL Windows cổng 5432 và không xoá hay sửa credential lẫn đăng ký.
- PowerShell con của launcher chạy không có `PSModulePath` thừa kế (chỉ trong tiến trình con; biến môi trường toàn cục, profile và DPAPI giữ nguyên). Lỗi được phân loại: không chạy được `powershell.exe`, không nạp được module, mã hoá DPAPI, giải mã DPAPI, bị từ chối quyền, quá thời gian.
- Mỗi phiên có container và nhãn riêng. Launcher chỉ dọn container mồ côi của cùng dự án và cùng server khi tiến trình chủ đã chết; không chắc thì giữ. Nhiều phiên Claude trên cùng dự án không giết nhau.
- Phiên Claude Code mở trước khi launcher được sửa cần `/mcp` kết nối lại hoặc khởi động lại.

## Dung lượng ổ đĩa của công cụ

Docker Desktop (`docker_data.vhdx`), emulator Android, Gradle và Flutter build lấy nhiều GB trên ổ C. Dọn bằng `scripts\cleanup_disk.ps1` sau mỗi SPEC theo [AGENTS §8](../../AGENTS.md#8-dọn-dung-lượng-ổ-đĩa-sau-mỗi-spec-bắt-buộc). File VHDX không tự co: dùng `-CompactDocker -AcceptDockerRestart`, theo điều kiện ở cùng mục. Script chỉ xóa phần tạo lại được và giữ volume `arty_db-data`, `arty_redis-data`. Chạy emulator với `-no-snapshot-save`.

## Quy trình kiểm chứng và dự phòng

1. Công cụ được cài chưa có nghĩa là kết nối được, kết nối được chưa có nghĩa là chạy được chức năng. Gọi thật một thao tác đại diện trước khi ghi PASS.
2. Đầu ra rút gọn của RTK thiếu dữ liệu nghiệm thu thì lấy lại đầu ra gốc và lọc thông tin nhạy cảm.
3. Công cụ không khả dụng hoặc cần xác thực của owner thì ghi `BLOCKED` hoặc `PENDING VERIFICATION`, làm tiếp phần độc lập và không giả kết quả.
