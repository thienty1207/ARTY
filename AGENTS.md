# AGENTS — ARTY engineering rules

Áp dụng cho mọi AI Coding Agent và contributor. MUST = bắt buộc; SHOULD = ưu tiên. Đây là tài liệu điều hành dự án, không phải quyền để tự ý triển khai production.

## 1. Read-before-write / continuity
- Bắt đầu tại [START-HERE](START-HERE.md). Dùng [STATUS](docs/STATUS.md) để tìm đúng SPEC hiện tại và [CONVENTIONS](docs/CONVENTIONS.md) cho cấu trúc, Git, đặt tên và bàn giao. Xem cả các thay đổi đã stage và file chưa được Git theo dõi.
- MUST đọc README, PRD, ARCHITECTURE, DESIGN, DECISIONS, STATUS, UI-REVIEW khi có UI, SPEC active và SPEC phụ thuộc. Xem git status/diff, bảo toàn thay đổi người dùng.
- **Đọc theo phạm vi (owner, 27/12/2026).** Mỗi phiên đọc trọn: phần đầu STATUS, các dòng Handoff log kể từ lần tiếp nhận trước, SPEC active và mọi ADR mà phần sửa dựa vào. Các tài liệu còn lại trong danh sách trên (STATUS cũ, DECISIONS, PRD, ARCHITECTURE, DESIGN, SPEC phụ thuộc, báo cáo cũ) đọc mục liên quan, tìm bằng tiêu đề và mã. Không chắc một mục có liên quan thì đọc nó. Quyết định kiến trúc, dependency và quy định vẫn ràng buộc, kể cả khi chưa mở mục đó.
- Chuyên gia trong [đội agent Claude Code](docs/agents/multi-agent.md) đọc theo gói việc của `arty-orchestrator` thay cho danh sách trên. Các quy tắc khác giữ nguyên với mọi agent.
- PRD quyết định phạm vi; ARCHITECTURE/ADR quyết định kỹ thuật; DESIGN quyết định trải nghiệm; SPEC quyết định hành vi và test. STATUS là trạng thái thực tế, không thay đổi yêu cầu. Nếu xung đột, dừng phần bị ảnh hưởng, ghi blocker và đề xuất ADR; không tự chọn nguồn thuận tiện.
- Một SPEC active tại một thời điểm. Nêu input/output, dependency, test plan, phạm vi file trước khi sửa. Không tạo feature ngoài SPEC; không sửa unrelated code.
- Không tự chuyển phase, cài paid service, deploy, publish store, gửi dữ liệu thật, xóa dữ liệu production, thay model/stack hoặc thay đổi quota/billing nếu chưa được duyệt.

## 2. Implementation standards
- Python FastAPI async cho I/O. Tách thao tác chặn như SDK storage đồng bộ hoặc băm mật khẩu sang thread pool có giới hạn hoặc worker. SQLAlchemy session riêng cho mỗi request/task, migration bằng Alembic. Không auto-create production schema.
- API không chạy video/AI nặng; job state ở PostgreSQL; outbox/reconciliation, idempotency, bounded workers, timeouts, retry và quota. Không hứa exactly-once. Queue payload chỉ IDs, không raw video hoặc token.
- Flutter layer feature-first; Riverpod, go_router, Dio, Drift. Native frame processing; không raw frame/Base64 xuyên channel, inference không ở UI thread, release decoder/camera, lazy load model. Không dùng WebView cho UI chính.
- Domain logic không import FastAPI/Celery/UI; schema versioned, adapters thay được. Không tạo microservice mới khi chưa có ADR và số đo. Không mặc định Rust/Go/Bun.
- Lock deps và checksum model, kiểm tra license code và weights, ghi nguồn. Không thêm dependency có thể tránh bằng standard library nếu không cần. Đừng đổi lockfile không liên quan.
- Dữ liệu thật không seed, fixture synthetic hoặc có consent/license; test Gemini, auth, storage qua fake adapters mặc định. Không dùng key production cho test.

## 3. UI preview và duyệt giao diện
- SPEC-001 thiết lập Flutter Web UI Preview dùng `device_preview`, mở được trong Brave bằng `web-server`, có Hot Reload, preset iPhone/Android/tablet, xoay màn hình, Light/Dark, English/Vietnamese và cỡ chữ.
- Preview phải có debug-only screen gallery, dữ liệu mẫu cho trạng thái loading/empty/error/success và lối mở nhanh. Chỉ dùng dữ liệu synthetic và fake adapters.
- LAN preview chỉ phục vụ mạng nội bộ, có URL và QR để mở trên iPhone. Không expose port ra Internet hoặc gửi secrets/dữ liệu khách vào preview.
- Gọi `DevicePreview.enable(enabled: kDebugMode)` hoặc cấu hình tương đương kiểm tra được. Device Preview, gallery và toolbar phải bị tắt trong release production. Kiểm tra release build để chứng minh.
- Mọi SPEC làm thay đổi UI phải theo `docs/UI-REVIEW.md`, ghi lệnh/URL preview và lưu screenshot thật dưới `tests/evidence/SPEC-NNN/ui/`. Trạng thái UI chờ owner duyệt phải được ghi trong STATUS. Chỉ DONE sau khi owner duyệt UI và các acceptance khác đạt.

## 4. AI accuracy and privacy
- LLM không là nguồn số liệu đo; không invent timestamps, góc, tốc độ, điểm, danh tính, kỹ thuật. Chỉ metric có evidence/units/coverage/version; thiếu dữ liệu trả unknown/null, không 0.
- Tách observation, interpretation, suggestion; dùng rubric đã được HLV duyệt, lưu version, không bật scoring/lỗi chưa đủ quality gate. Không chẩn đoán y tế. Không đánh đồng similarity với trình độ.
- Video mặc định private; scope owner mọi query và object key; validate real media; deny SSRF (không fetch URL tùy ý); sandbox FFmpeg, limit CPU/RAM/time/disk. Không log PII, auth token, signed URL hoặc raw media.
- Provider calls cần consent/phù hợp điều khoản, budget/quota; không gửi video khách vào free tier chưa được phê duyệt. Không quảng cáo AI chính xác tuyệt đối.

## 5. Testing / definition of done
- Viết test cho happy path, invalid input, authorization, failure/retry, cancellation, concurrency và regressions phù hợp SPEC. Đo thực, không fabricate pass, latency, FPS hoặc accuracy. Tests không gọi AI thật mặc định.
- Backend: pytest, pytest-asyncio, Ruff, Pyright; frontend: flutter analyze/test/integration_test; load: Locust. Lệnh chính xác do SPEC-001 khóa trong README. Test không chạy được => NOT RUN/BLOCKED và lý do.
- Evidence: `tests/evidence/SPEC-NNN/` chứa report markdown với commit, ngày, môi trường, commands, expected/actual, artifact path, lỗi và giới hạn; SPEC có UI phải kèm screenshot và hướng dẫn preview theo `docs/UI-REVIEW.md`. Không commit video cá nhân hoặc secrets.
- DONE chỉ sau mọi acceptance pass hoặc ngoại lệ được owner duyệt rõ; triển khai xong nhưng chưa review = IN_REVIEW. Không lách test để đạt pass. Không ghi thành công chỉ vì tạo file.

## 6. Handoff sau mỗi session

**Mỗi đợt thay đổi phải có một dòng trong [Handoff log](docs/STATUS.md#handoff-log)** trước khi trả quyền sửa, kể cả khi chỉ sửa tài liệu hoặc tạo script, báo cáo hay bằng chứng ngoài checkout. Liệt kê từng file thêm, sửa, đổi tên hoặc xóa và lý do. Với file ngoài Git, ghi cách tìm an toàn và nơi có bản sao dùng chung nếu có. Khi chỉ được đọc checkout, gửi danh sách cho agent giữ quyền ghi để bổ sung vào nhật ký.

Trong prompt bàn giao cho Claude Code hoặc Codex, dẫn tới dòng nhật ký tương ứng và nhắc lại từng đường dẫn cùng mục đích, kết quả kiểm tra, việc còn mở và trạng thái commit/push. Đối chiếu cả file chưa được Git theo dõi. Không đưa bí mật, tên tài khoản máy hay đường dẫn riêng tư vào Git.

Theo [mẫu bằng chứng](tests/EVIDENCE-TEMPLATE.md) khi triển khai. Cập nhật phần đầu, dòng SPEC và lịch sử trong [STATUS](docs/STATUS.md) cùng lúc. Mỗi SPEC dẫn về dòng trạng thái tương ứng. Tránh sao chép tiến độ vào INDEX, README hoặc tiêu đề SPEC.

Cập nhật STATUS: SPEC, trạng thái, commit, việc hoàn thành, test thực tế, blocker, next action. DECISIONS chỉ thay đổi bằng ADR có bối cảnh, options, hậu quả, trigger và owner approval; ADR proposed không override baseline. Giữ nguyên mã F/B/SPEC; thêm scope qua change request, không renumber. Tóm tắt cuối: files changed, tests run/pass/fail/not run, assumptions, next step. Không tự xóa lịch sử quyết định.

## 7. Phối hợp giữa Codex và Claude Code

- Cả hai agent dùng chung quy trình SPEC, tiêu chí nghiệm thu và bằng chứng. Trước khi tiếp quản, đọc [START-HERE](START-HERE.md), phần đầu [STATUS](docs/STATUS.md), các dòng [Handoff log](docs/STATUS.md#handoff-log) kể từ lần bàn giao trước và bằng chứng liên quan. Sau đó đối chiếu Git theo [quy ước bàn giao](docs/CONVENTIONS.md). Chỉ một agent được sửa cùng checkout tại một thời điểm.
- **Đội agent của Claude Code.** Owner yêu cầu dùng đội này cho ARTY (25/12/2026): phiên chính là `arty-orchestrator`, giao việc chuyên môn cho sáu chuyên gia theo [multi-agent](docs/agents/multi-agent.md). Đây là yêu cầu thường trực, không cần owner nhắc lại cho từng việc. Chuyên gia không gọi agent khác và không thao tác Git. Với quy tắc một agent sửa checkout, cả đội tính là một và bên trong mỗi lúc chỉ một người ghi. Codex không cần Claude Code hay plugin nào để làm việc với ARTY.
- **Quyền đóng việc của `arty-orchestrator` (owner, 25/12/2026).** Với việc owner đã giao, sau khi nghiệm thu, orchestrator tự ghi bằng chứng, STATUS và Handoff log, dọn ổ đĩa theo mục 8, commit, push `origin/main` (không force) và theo dõi CI của đúng commit mà không hỏi lại. Deploy, phát hành, chi phí, duyệt UI, đánh dấu `DONE`, chấp nhận ADR và xóa dữ liệu vẫn chờ owner.
- Ưu tiên chỉ dẫn hiện tại của owner và tài liệu trong checkout theo mục 1. Nếu lịch sử chat, bộ nhớ tự động, bản tóm tắt hoặc graph đã cũ, kiểm tra lại nguồn gốc trước khi dùng.
- Dùng Graphify Hosted khi cần tra cứu quan hệ trong mã nguồn. Đối chiếu commit đã index với HEAD và kiểm tra phạm vi index. Đọc trực tiếp trong checkout các SPEC, ADR, file chưa được index và thay đổi local.
- Matt Pocock Skills hỗ trợ kỹ thuật. Theo dõi tiến độ duy nhất trong `docs/STATUS.md`, đọc yêu cầu tại `docs/specs/` và quyết định tại `docs/DECISIONS.md`. Chỉ tạo tracker riêng, đăng issue, đổi quy tắc dự án hoặc đổi nơi lưu ADR khi owner yêu cầu rõ.
- Skill không tự cấp quyền commit, push, merge, giao việc cho agent khác, deploy hoặc mở rộng phạm vi. Nếu output rút gọn thiếu dữ liệu nghiệm thu, lấy lại output gốc và lọc thông tin nhạy cảm trước khi ghi bằng chứng.

## 8. Dọn dung lượng ổ đĩa sau mỗi SPEC (bắt buộc)

Owner đã cho phép dọn mọi cache và rác tạo lại được (18/12/2026). Chỉ một SPEC cũng có thể lấy hàng chục GB trên ổ C (S002: ổ C còn 3,6 GB trống; thủ phạm là `docker_data.vhdx` 41 GB, volume Docker vô danh, build cache, snapshot emulator 4 GB, cache Gradle).
- MUST chạy `scripts\cleanup_disk.ps1 -ReportOnly` trước khi đóng phiên làm SPEC, rồi `scripts\cleanup_disk.ps1` (thêm `-PackageCaches -ProjectBuild` khi cần). Ghi dung lượng ổ C trước/sau và các bước đã chạy vào báo cáo SPEC và dòng [Handoff log](docs/STATUS.md#handoff-log).
- MUST nén `docker_data.vhdx` khi file này lớn hơn nhiều so với `docker system df`, hoặc ổ C còn dưới 30 GB (file chỉ phình, không tự co): `scripts\cleanup_disk.ps1 -CompactDocker -AcceptDockerRestart`. Thiếu cờ thứ hai thì script bỏ qua bước nén.
  - **Tác động:** dừng Docker Desktop và mọi bản WSL trong vài phút, rồi bật lại Docker và các container đang chạy trước đó. Volume có tên được giữ.
  - **Điều kiện:** Owner đồng ý trong phiên đó và có mặt để bấm hộp thoại UAC; không có test, build hay công việc WSL nào đang chạy. Thiếu một điều kiện thì ghi `BLOCKED`.
- MUST dùng `docker run --rm` và volume đặt tên cố định cho test. Không để volume vô danh mồ côi. Chạy emulator với `-no-snapshot-save`.
- Được xóa: build cache, image dangling, volume vô danh không gắn container, snapshot emulator, cache Gradle khi không có daemon, `%TEMP%` cũ, cache npm/uv, `frontend/build`. Không tự xóa: volume có tên (`arty_db-data`, `arty_redis-data`), fixture, bằng chứng, file chưa được Git theo dõi, Thùng rác của owner, dữ liệu người dùng. Không dùng `docker compose down -v` hay `docker system prune --volumes`.
- Chỉ dừng tiến trình do mình khởi động (daemon Gradle, emulator, preview). Script bỏ qua bước nếu thấy tiến trình đang chạy.
- Không đủ quyền hoặc không dọn được thì ghi `BLOCKED` kèm dung lượng ổ C còn lại, không im lặng bỏ qua.

## 9. Dữ liệu người thật

Owner quyết định ngày 28/12/2026, áp dụng cho mọi agent AI (Claude Code, Codex, công cụ khác), skill và MCP.

- **Owner tự mở dữ liệu người thật; agent làm việc với dữ liệu tổng hợp và clip có giấy phép đã đăng ký.** Không đọc, liệt kê, chép, tóm tắt hay sửa video, ảnh khung, pose, nhãn, kết quả và báo cáo từng clip của người thật. Pose và số đo không có tên người vẫn là dữ liệu về một người.
- Các thư mục đó mang tên `arty-private`, `.annotations`, `arty-annotate-*`, `arty-predict-*`, ở bất kỳ đâu. Gặp chúng thì dừng lại, kể cả khi hook không chặn. Lệnh quét cả ổ đĩa phải loại chúng ra.
- Cần kết quả trên dữ liệu người thật: viết lệnh cho Owner tự chạy trong PowerShell mở riêng, rồi nhận số tổng hợp mà Owner đã đọc.
- Bị từ chối vì quy tắc này thì đổi cách làm hoặc báo Owner; không ghép tên, không dùng script hay công cụ khác để tới cùng một chỗ.

Các lớp bảo vệ, khoảng hở và điều kiện trước clip thật đầu tiên: [docs/agents/data-privacy.md](docs/agents/data-privacy.md).

## Agent skills

### Đội agent Claude Code

Phân việc, vùng file, skill, MCP, quyền, cách cài và kiểm thử: [docs/agents/multi-agent.md](docs/agents/multi-agent.md).

### Issue tracker

ARTY theo dõi tiến độ duy nhất trong `docs/STATUS.md`. Tra SPEC và tiêu chí nghiệm thu theo [docs/agents/issue-tracker.md](docs/agents/issue-tracker.md).

### Triage labels

Dùng [5 nhãn mặc định](docs/agents/triage-labels.md) để phân loại đề xuất. Giữ riêng trạng thái SPEC và duyệt UI.

### Developer tooling

Chọn Context7, Playwright CLI, PostgreSQL MCP, Graphify và Dart & Flutter MCP theo [docs/agents/developer-tooling.md](docs/agents/developer-tooling.md). Đây là công cụ hỗ trợ, không phải điều kiện để build hoặc chạy ARTY. Không ghi credential vào Git hay báo cáo.

### Domain docs

ARTY dùng chung một bộ thuật ngữ (single-context) cho Flutter và FastAPI. Tra thuật ngữ và ADR theo [docs/agents/domain.md](docs/agents/domain.md).
