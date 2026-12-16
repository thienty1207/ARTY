# ARTY — Handoff cho Codex: tích hợp Claude Code

**Ngày:** 15/12/2026  
**Repository:** `thienty1207/ARTY`  
**Checkout trên Windows 11:** `D:\Working\ARTY`  
**Người nhận:** Codex (ChatGPT)  
**Loại công việc:** Rà soát tích hợp AI và tài liệu điều hành, chưa triển khai SPEC.

## Cập nhật trạng thái hiện tại · 16/12/2026

Matt Pocock Skills 1.3.1 đã được xác minh bật ở phạm vi user, với đủ 27 skill. Cấu hình riêng cho ARTY đã hoàn tất. Claude Code đọc hướng dẫn repo từ `AGENTS.md`; cấu hình cụ thể ở `docs/agents/issue-tracker.md`, `docs/agents/triage-labels.md` và `docs/agents/domain.md`. Xem `docs/STATUS.md` để biết trạng thái checkout và bước tiếp theo. Không cần chạy lại `/setup-matt-pocock-skills`.

Các mục dưới đây là hồ sơ của đợt rà soát ngày 15/12/2026 đã kết thúc. Để nhận việc hiện tại, Claude Code và Codex đọc [START-HERE](START-HERE.md), [nhật ký bàn giao mới nhất](docs/STATUS.md#handoff-log) và bằng chứng liên quan. Ghi thay đổi mới tại cùng nhật ký theo [AGENTS §6](AGENTS.md#6-handoff-sau-mỗi-session).

## 1. Yêu cầu từ owner

Từ nay, ARTY sẽ được phát triển bằng cả Codex App và Claude Code Pro. Hai agent cần dùng chung repository, tài liệu điều hành, quy trình SPEC, bằng chứng nghiệm thu và Graphify Hosted. Mục tiêu là có thể chuyển phiên làm việc giữa hai agent mà không mất tiến độ, không hiểu sai yêu cầu, không tạo hai hệ thống quản lý dự án và không sửa đè công việc của nhau.

Claude Code đã được cài đặt và cấu hình ở cấp máy. **Tại thời điểm bàn giao ngày 15/12/2026, Matt Pocock Skills đã cài nhưng chưa chạy `/setup-matt-pocock-skills` trong ARTY.** Trước khi khởi tạo skill này, yêu cầu Codex kiểm tra kỹ toàn bộ file Markdown và các cấu hình liên quan, xác định xung đột tiềm ẩn, rồi đề xuất cách tích hợp tối thiểu.

Đây là nhiệm vụ audit tài liệu và quy trình, không phải yêu cầu bắt đầu S001, viết mã ứng dụng, đổi kiến trúc hay tự cài thêm công cụ.

## 2. Môi trường Claude Code đã thiết lập

Các thông tin bên dưới lấy từ kết quả PowerShell, màn hình Claude Code và báo cáo kiểm tra Graphify trong phiên setup. Không mặc định các công cụ đã cài đồng nghĩa với việc ứng dụng ARTY đã build/test thành công.

| Thành phần | Phiên bản / cấu hình | Trạng thái xác minh |
|---|---|---|
| Windows | Windows 11, PowerShell 5.1 | Đang sử dụng |
| Bun | 1.4.5 | Đã chạy, cài package thành công |
| Git | Git CLI | Đã chạy `git remote -v`, `git status` đúng repo |
| Node.js LTS / npx | Runtime tương thích | Thuộc setup trước đó; kiểm tra phiên bản nếu cần |
| Claude Code | 2.1.347, tài khoản Claude Pro | Đăng nhập và chạy được |
| Model | Sonnet 5.5 (`sonnet`) | Đã hiển thị trong Claude Code |
| Effort | Medium | Đã hiển thị trên statusline |
| RTK | 1.3.0 | Global hook `PreToolUse` cho `Bash` đã đăng ký; pipeline mặc định validate OK |
| ccusage | 20.1.3, cài qua Bun | CLI chạy được; chưa benchmark quota |
| Statusline | PowerShell 5.1 | Hiển thị model và effort; context/5h/weekly chưa xác minh đầy đủ |
| Matt Pocock Skills | 1.3.1, user scope, enabled | Chưa setup riêng cho ARTY tại thời điểm bàn giao 15/12/2026 |
| Graphify Hosted Plugin | 0.1.2, user scope, enabled | OAuth thành công, 24 tools, truy cập ARTY được |
| Pyright | 1.1.414, cài qua Bun | CLI và `pyright-langserver.exe` có trong PATH |
| Pyright LSP Plugin | 1.0.0, user scope, enabled | Đã cài; chưa test diagnostics trên code ARTY |
| Flutter | Stable 3.50.3 | `flutter --version` và Flutter Doctor PASS |
| Dart | 3.14.3 | CLI PASS |
| Dart & Flutter Plugin | 1.0.7-0ffe36981289, user scope, enabled | Đã cài; chưa test MCP/runtime trên app ARTY |
| Android Studio | 2026.2.3.6 (Rabbit 3) | Đã cài và hoàn tất wizard |
| Android SDK | Doctor báo 36.0.0; SDK Platform API 37.0 đã cài | Android toolchain PASS |
| Android Emulator | Medium Phone API 37.0, x86_64 | Đã boot; Flutter nhận `emulator-5554` |
| uv / uvx | 0.13.15, bản Winget | Đã xóa executable 0.13.0 trùng PATH; kiểm tra lại chỉ còn bản Winget |
| Ruff | 0.17.7 | CLI PASS |
| Bandit | 1.9.4 | CLI PASS; runtime riêng Python 3.15.0 |
| pip-audit | 2.10.1 | CLI PASS |

### Cấu hình local cần bảo toàn

- User settings của Claude: `%USERPROFILE%\.claude\settings.json`.
- Statusline: `%USERPROFILE%\.claude\statusline.ps1`.
- Global instructions: `%USERPROFILE%\.claude\CLAUDE.md`, có tham chiếu `@RTK.md`.
- RTK: `%USERPROFILE%\.claude\RTK.md`; hook `rtk hook claude` đã được xác nhận trong `/hooks`.
- RTK pipeline đã được tắt delegation sang Gemini (`enabled = false`); `rtk pipeline validate` trả `pipeline: ok (rtk:default)`. Telemetry đã tắt, không cài RTK Proxy, không cần Gemini API key.
- Cấu hình dự kiến của Claude: Sonnet, Medium, stable update channel, không Agent Teams, không Ultracode. Chỉ model/effort đã được xác nhận qua giao diện; kiểm tra các thiết lập khác nếu có quyền, không tự sửa.
- Android SDK: `%LOCALAPPDATA%\Android\Sdk`.
- `/memory` tại `D:\Working\ARTY` hiển thị `AGENTS.md`, global instructions, `RTK.md` và Auto-memory ON. Built-in `cc-plugin-agents-md@builtin` đang enabled. Menu cũng có mục Project instructions trỏ `./CLAUDE.md`; cần kiểm tra file thực tế thay vì suy luận rằng file đã tồn tại.
- Không commit các file cấu hình cá nhân, OAuth token, secret, lịch sử hội thoại hoặc đường dẫn máy cá nhân vào tài liệu dùng chung. Thông tin đường dẫn ở đây chỉ phục vụ bàn giao máy hiện tại.

### Công cụ đã chủ động loại bỏ

Codebase Memory MCP 0.13.0 đã được disable, uninstall và remove marketplace; `claude plugin list` xác nhận không còn plugin này. Không cài lại. Không thêm Graphify CLI local, Serena, Context Mode, Headroom, Caveman, Superpowers, BMAD, GSD, Claude-Mem hay một bộ workflow/memory mới. Mục tiêu là tránh trùng graph, hook và quy trình.

## 3. Graphify dùng chung giữa Codex và Claude

Owner đã có Graphify Hosted trên Codex App và đã đăng nhập Graphify trong Claude Code. Kết quả truy vấn read-only từ Claude:

- Workspace: `Baron's workspace` (`baron-s-workspace-8c0a43`), Free plan.
- Repository: `thienty1207/ARTY`, default branch `main`.
- Repository ID: `c485f7c4-5c2e-421e-a40b-7907266a8dd4`.
- Trạng thái: ready, queryable; 102 nodes, 328 edges, 6 communities tại lần kiểm tra.
- Commit đã index: `29f97d5`, ngày 15/12/2026.
- Free plan được báo chỉ index `README.md` trong nhóm tài liệu repository. Các SPEC, ADR và tài liệu khác phải đọc từ checkout thực tế.

Yêu cầu Codex kiểm tra mình đang dùng đúng workspace/repo này. Graphify là lớp tra cứu code và quan hệ, không phải nguồn yêu cầu chính thức, không phải cơ chế khóa công việc và không bảo đảm phản ánh thay đổi local chưa commit. Không giả định hai agent chia sẻ toàn bộ chat history, auto-memory hay trạng thái thực thi. Không tạo workspace mới, reindex, chuyển workspace, ghi memory/wiki hoặc truyền dữ liệu nhạy cảm khi chưa có yêu cầu phù hợp. Khi graph cũ hoặc thiếu, đọc mã nguồn/tài liệu hiện tại và ghi rõ độ lệch. Chỉ truy vấn graph nếu có ích cho nhiệm vụ; không buộc gọi graph cho mọi thao tác.

## 4. Baseline tài liệu hiện có — không thay thế

Bản snapshot `ARTY.rar` được kiểm tra trong phiên bàn giao có 41 file Markdown. `docs/STATUS.md` ghi Phase 1 (PoC), không có SPEC active, 0/26 SPEC DONE, 0/50 chức năng và 0/6 nghiệp vụ đã kiểm chứng; bước tiếp theo là S001 Foundation. Chưa có bằng chứng build, CI hoặc app tests. Checkout trực tiếp tại `D:\Working\ARTY` mới là nguồn hiện hành, snapshot này không được dùng để ghi đè thay đổi mới.

Lần kiểm tra Git trên máy owner: `origin` trỏ đúng `https://github.com/thienty1207/ARTY.git`, nhánh main up to date với origin/main theo trạng thái local, có `docs/STATUS.md` modified chưa stage. Bảo toàn thay đổi đó; không reset, restore, stash, commit hoặc push tự động.

| Tài liệu | Vai trò theo baseline |
|---|---|
| `AGENTS.md` | Quy tắc chung, MUST/SHOULD, read-before-write, giới hạn quyền, testing, handoff |
| `START-HERE.md` | Điểm bắt đầu/tiếp quản phiên; chỉ đến STATUS |
| `README.md` | Tổng quan, hướng dẫn chạy và lệnh thực tế khi S001 hoàn thành |
| `docs/PRD.md` | Phạm vi sản phẩm, mã F/B |
| `docs/ARCHITECTURE.md`, `docs/DECISIONS.md` | Kiến trúc, ADR, giới hạn kỹ thuật |
| `docs/DESIGN.md`, `docs/UI-REVIEW.md` | UI/UX, preview, owner approval |
| `docs/CONVENTIONS.md` | Cấu trúc, naming, Git, dependency, handoff |
| `docs/STATUS.md` | Nguồn tiến độ/continuation duy nhất |
| `docs/specs/INDEX.md` | Scope và dependency của 26 SPEC, không nhân bản tiến độ |
| `docs/specs/SPEC-001-FOUNDATION.md` đến `SPEC-026-SCALE-READINESS.md` | Hành vi, phạm vi và acceptance criteria |
| `backend/README.md`, `frontend/README.md` | Hướng dẫn từng phần |
| `tests/README.md`, `tests/EVIDENCE-TEMPLATE.md` | Quy tắc test và bằng chứng |

Giữ nguyên thứ tự ưu tiên trong AGENTS: PRD quyết định phạm vi; ARCHITECTURE/ADR quyết định kỹ thuật; DESIGN quyết định trải nghiệm; SPEC quyết định hành vi/test; STATUS phản ánh thực tế. Nếu mâu thuẫn, dừng phần bị ảnh hưởng, ghi blocker và đề xuất ADR; không tự chọn tài liệu thuận tiện hơn.

Các quyết định quan trọng không được thay đổi bởi plugin: không Firebase (ADR-020/021); auth FastAPI/PostgreSQL khi đến S007, S001 dùng fake adapter; ưu tiên thư viện hiện có, chưa yêu cầu custom Rust (ADR-022); ADR-010 còn mở. S001 phải kiểm tra CPython 3.12 và 3.14 trên Linux với các dependency video trước khi pin; Python 3.15 của Bandit không phải runtime ARTY. Docker Compose Linux containers, backend/API/worker, lockfile và CI vẫn thuộc S001. Flutter Device Preview qua Brave/web-server, LAN iPhone, debug-only gallery và duyệt UI của owner vẫn bắt buộc; emulator không thay thế các yêu cầu này hoặc iOS native tests.

## 5. Nhiệm vụ audit giao Codex (trước khi setup Matt Pocock)

### A. Xác minh checkout và rà toàn bộ Markdown

1. Kiểm tra `git rev-parse --show-toplevel`, `git status --short --branch`, `git remote -v`, `git log -1 --oneline`, `git diff`, `git diff --cached`, file untracked. Không đọc hoặc in secret. Ghi rõ commit/working tree thực tế.
2. Đọc `START-HERE.md`, `AGENTS.md`, tất cả tài liệu trong bảng mục 4, toàn bộ 26 SPEC, và các Markdown mới xuất hiện. Kiểm tra file điều hành lồng trong thư mục, `CLAUDE.md` nếu tồn tại, `.claude/`, `.mcp.json`, cấu hình Codex/project liên quan nếu truy cập được. Không truy cập dữ liệu xác thực.
3. Kiểm tra liên kết, anchor, ID F/B/SPEC/test, dependency, thứ tự ưu tiên, definition of done, UI review, Git và handoff. Tìm quy tắc chỉ dành cho Codex khiến Claude hiểu sai; ví dụ quy ước đặt tên branch `codex/...` trong CONVENTIONS cần được đánh giá, không tự đổi nhánh đã có.
4. So sánh thông tin môi trường trong STATUS/README với mục 2. STATUS snapshot còn ghi SDK Android chưa khả dụng; nay Android đã PASS và emulator chạy. Snapshot ghi Flutter tại `C:\src\flutter`; kiểm tra `Get-Command flutter` thay vì giả định vị trí giải nén từ hướng dẫn trước. Docker/Compose, Brave preview, Python compatibility, app build và CI vẫn cần xác minh theo S001. Chrome và Visual Studio C++ còn cảnh báo nhưng không chặn Android; đánh giá theo target thực tế.

### B. Audit Matt Pocock và quy tắc điều phối

- Kiểm tra các skill thực sự có trong plugin 1.3.1 nếu truy cập được. Không đoán tên skill hoặc khả năng hỗ trợ từ phiên bản khác. Nếu Codex không đọc được plugin local, yêu cầu Claude cung cấp danh sách/đề xuất cấu hình read-only; đánh dấu phần chưa xác minh.
- Phân loại skill hữu ích (ví dụ TDD, debug, review, phân tích kiến trúc) và skill có nguy cơ tạo lại PRD, SPEC, ticket tracker, ADR hoặc memory. Không để skill vượt qua SPEC hay thay thế quyết định owner.
- Xác định `/setup-matt-pocock-skills` có cần thiết không, tạo file gì, có hỗ trợ dùng quy trình tracker hiện có không. Đề xuất dùng `docs/STATUS.md` + SPEC làm nguồn tiến độ; không tự tạo `.scratch/` hoặc tracker độc lập. Nếu plugin đòi cấu hình riêng, nêu chính xác nội dung tối thiểu và ảnh hưởng; chưa chạy setup.
- Kiểm tra `AGENTS.md` được cả hai agent đọc. Ưu tiên bổ sung quy tắc chung tại một nơi nếu cần; không sao chép toàn bộ sang `CLAUDE.md`. Nếu cần file cầu nối riêng, chỉ đề xuất tham chiếu ngắn, tránh import lặp hoặc quy tắc trái nhau.
- Kiểm tra Auto-memory ON của Claude: đề xuất cách tránh memory cũ ghi đè tài liệu repo. Không tự tắt hoặc xóa memory. Graphify remember/recall chỉ là bổ trợ, không là tracker thứ hai.
- Phân vai: Matt Pocock hỗ trợ kỹ thuật; Graphify tra cứu đồ thị; native search/read kiểm tra code thật; Flutter plugin hỗ trợ mobile/runtime; Pyright diagnostics/type checking; Ruff lint/format; uv quản lý Python; Bandit/pip-audit kiểm tra bảo mật theo yêu cầu; RTK chỉ tối ưu output Claude; ccusage/statusline chỉ giám sát. Codex dùng công cụ tương đương sẵn có, không bắt buộc cài plugin Claude cho Codex. Khi RTK rút gọn log thiếu thông tin, dùng output nguyên bản để nghiệm thu. Không chạy scan/review lặp vô ích.

### C. Đề xuất giao thức làm việc chung

Giữ nguyên nguyên tắc **một SPEC active tại một thời điểm**. Đề xuất làm rõ agent nào đang phụ trách, phạm vi file, trạng thái, checkpoint/commit, test thực tế và next action trong handoff hiện có, không tạo tracker mới. Hai agent không ghi đồng thời lên cùng checkout/nhóm file. Agent tiếp quản phải đọc STATUS và diff thực tế trước khi sửa, bảo toàn staged/unstaged/untracked changes. Nếu cần làm song song trong tương lai, phải có owner duyệt, cách ly worktree/branch và phạm vi rõ ràng; không tự thay đổi nguyên tắc một SPEC active.

Không ghi PASS chỉ vì CLI tồn tại. Không đưa SPEC sang DONE khi mới setup môi trường. Nếu chỉ audit tài liệu, giữ nguyên trạng thái triển khai và báo app tests NOT RUN, kèm lý do. Không tự chạy test với dữ liệu thật, dịch vụ trả phí hoặc production.

## 6. Output bắt buộc từ Codex

Trả báo cáo tiếng Việt, có dẫn đường dẫn file và dòng/heading làm bằng chứng:

1. **Inventory:** số file Markdown thực tế, file cấu hình AI, file thay đổi local, commit/branch, tài liệu đã đọc và phần không truy cập được.
2. **Conflict matrix:** ID, mức độ (BLOCKER/HIGH/MEDIUM/LOW), file và quy tắc A/B, ảnh hưởng giữa Codex/Claude, phương án sửa tối thiểu. Phân biệt xung đột thực tế, nguy cơ tiềm ẩn và thiếu bằng chứng.
3. **Tool readiness:** PASS/FAIL/NOT RUN theo từng công cụ, tách cài đặt, kết nối, test thực tế. Ghi các prerequisite S001 chưa xác minh, giới hạn Graphify Free và khả năng tương thích LSP/MCP/RTK còn cần test.
4. **Matt Pocock integration plan:** skill nên dùng, skill tránh dùng hoặc cần giới hạn, setup bắt buộc hay không, danh sách file dự kiến tạo/sửa và lý do. Giữ hệ thống tài liệu ARTY làm nguồn chuẩn.
5. **Proposed changes:** diff hoặc đoạn nội dung chính xác đề xuất, chỉ thay đổi cần thiết; ưu tiên `AGENTS.md`, `START-HERE.md`, `docs/CONVENTIONS.md`, `docs/STATUS.md` nếu thật sự có lý do. Không mặc định phải sửa tất cả các file này. Không đổi PRD/ADR/SPEC chỉ để phù hợp plugin.
6. **Handoff decision:** READY FOR OWNER REVIEW hoặc BLOCKED, kèm điều kiện cần đáp ứng trước khi chạy setup Matt Pocock và bước kế tiếp cụ thể cho Claude.

**Giới hạn quyền của nhiệm vụ này: READ-ONLY.** Không chỉnh sửa, tạo/xóa file, chạy `/setup-matt-pocock-skills`, thay đổi settings, cài thêm plugin, khởi tạo SPEC, commit/push, reindex Graphify hoặc thay đổi workspace. Chỉ báo cáo và đưa proposed diff. Owner sẽ duyệt trước khi áp dụng. Nếu không phát hiện xung đột, nói rõ không cần sửa file nào, không tạo công việc chỉ để có thay đổi.

Sau khi owner duyệt và áp dụng thay đổi, kiểm tra lại instruction loading ở Claude (`/memory`), MCP (`/mcp`), hook (`/hooks`), context (`/context`), quota (`/usage`), diagnostics và Graphify read-only; cập nhật STATUS theo mẫu hiện có, ghi evidence thật. Chỉ bắt đầu S001 khi owner giao việc.
