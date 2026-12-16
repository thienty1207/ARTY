# Developer tooling · ARTY

Hướng dẫn chọn công cụ cho agent và contributor. **Không công cụ nào dưới đây là điều kiện để build hoặc chạy ARTY.** Thiếu công cụ thì dùng cách thay thế ở cột cuối và ghi `NOT RUN` hoặc `LIMITED` kèm lý do.

| Cần | Công cụ | Quy tắc dùng | Khi không có |
|---|---|---|---|
| Tài liệu thư viện ngoài, API, cảnh báo deprecated | Context7 | Xem phiên bản thật trong `backend/pyproject.toml`, `backend/uv.lock`, `frontend/pubspec.lock` trước. Lấy tài liệu đúng phiên bản nếu có. Không gửi mã riêng, dữ liệu, secret hay video. Kết quả Context7 không chứng minh tương thích runtime; vẫn cần import và test chức năng (xem [S001](../../tests/evidence/SPEC-001/README.md)). | Tài liệu chính thức của thư viện |
| Kiểm tra giao diện web, ảnh chụp, console, mạng, viewport | `playwright-cli` | Dùng dữ liệu synthetic và hồ sơ trình duyệt tạm, đóng phiên khi xong. Chromium không chứng minh Brave; viewport giả lập không chứng minh thiết bị thật. Flutter Web cần bật semantics trước khi đọc cây (`flt-semantics-placeholder`); phần vẽ canvas không có DOM. | `flutter test`, `integration_test`, Brave thủ công theo [UI-REVIEW](../UI-REVIEW.md) |
| Kiểm tra DB phát triển, SQL, EXPLAIN, migration | PostgreSQL MCP, máy chủ `postgres-arty-dev` | Chỉ trỏ tới service `db` của Compose project `arty` (host `127.0.0.1:15432`, database `arty`). Không dùng cho DB test của `compose.test.yaml`, production hay project khác. Đổi schema chính thức vẫn qua Alembic. Dùng bảng thử tên `mcp_probe_<hex>` và dọn sau khi thử. | `docker compose exec db psql`, test backend theo README |
| Phân tích Flutter, widget, hot reload | Dart & Flutter MCP, `flutter analyze/test` | Playwright bổ sung kiểm tra trình duyệt, không thay thế. | `flutter` CLI |
| Quan hệ trong mã, ảnh hưởng thay đổi | Graphify | Đối chiếu `commitSha` với `HEAD`; đọc file hiện tại khi graph cũ hoặc thiếu. | `rg`, đọc trực tiếp |
| Kiểu Python | Pyright (LSP hoặc CLI) | Theo cấu hình strict của backend. | `uv run pyright` |
| Quy trình theo skill | Matt Pocock Skills | Chỉ gọi skill phù hợp (`tdd`, `diagnosing-bugs`, `code-review`, ...) và ghi đã dùng skill nào. Quy ước theo [AGENTS](../../AGENTS.md#agent-skills). | Làm tay theo SPEC |

## Bảo vệ credential và tách biệt database

- Không ghi URI, mật khẩu hay nội dung `.env` vào Git, STATUS, evidence hay báo cáo. Kết nối của PostgreSQL MCP nằm ngoài repo, đăng ký ở phạm vi local của máy từng người dùng, không ở `.mcp.json` dùng chung.
- Mỗi project dùng máy chủ MCP riêng `postgres-<project>-dev` (hoặc `-test`). Không tự nối DB production, staging hay DB của project khác.
- Quyền SQL ở chế độ không giới hạn chỉ áp dụng cho DB phát triển hoặc test đã xác minh và công việc được giao. Không dùng nó để đổi hay xóa dữ liệu nghiệp vụ ngoài phạm vi, và không bỏ qua migration.
- Role `arty` trong DB phát triển là superuser do image `postgres` tạo; `pg_stat_statements` có sẵn nhưng chưa nạp và `hypopg` chưa có, nên `get_top_queries` và gợi ý index là `LIMITED`. Không cài extension hay khởi động lại DB chỉ vì lý do đó.

## Quy trình kiểm chứng và dự phòng

1. Công cụ được cài chưa có nghĩa là kết nối được, kết nối được chưa có nghĩa là chạy được chức năng. Gọi thật một thao tác đại diện trước khi ghi PASS.
2. Đầu ra rút gọn của RTK thiếu dữ liệu nghiệm thu thì lấy lại đầu ra gốc và lọc thông tin nhạy cảm.
3. Công cụ không khả dụng hoặc cần xác thực của owner thì ghi `BLOCKED` hoặc `PENDING VERIFICATION`, làm tiếp phần độc lập và không giả kết quả.
