# ARTY · Quy ước làm việc

Áp dụng cùng [AGENTS](../AGENTS.md) và [kiến trúc](ARCHITECTURE.md). Cấu trúc bên dưới là quy ước khi tạo code. Dùng [STATUS](STATUS.md) để biết phần nào đã tồn tại. Chỉ tạo thư mục khi có nội dung thuộc SPEC đang làm.

## Vị trí và trách nhiệm

| Đường dẫn tính từ gốc repo | Trách nhiệm |
|---|---|
| `frontend/` | Gốc app Flutter, chứa `pubspec.yaml`, lockfile và các thư mục nền tảng. Tránh tạo thêm tầng app bên trong. |
| `frontend/lib/features/<feature>/` | Màn hình, trạng thái Riverpod và thao tác của từng tính năng. Chia nhỏ khi cần. |
| `frontend/lib/core/`, `shared/`, `platform/` | Cấu hình và điều hướng, thành phần dùng chung, giao tiếp native qua Pigeon. Cả ba nằm dưới `frontend/lib/`. |
| `frontend/test/`, `frontend/integration_test/` | Kiểm tra logic, widget và luồng tích hợp Flutter. |
| `backend/` | Dự án Python dùng chung `pyproject.toml`, `uv.lock` và `.python-version` cho API và worker. |
| `backend/app/modules/<module>/` | Nghiệp vụ, kiểu dữ liệu, dịch vụ ứng dụng và adapter của từng module. Endpoint gọi dịch vụ ứng dụng. |
| `backend/app/workers/` | Tác vụ Celery gọi lại dịch vụ ứng dụng. Hàng đợi chỉ mang ID. |
| `backend/migrations/`, `backend/tests/` | Các phiên bản Alembic và kiểm tra backend. |
| `tests/` | Dữ liệu mẫu dùng chung, hợp đồng giữa các thành phần, tải, dữ liệu đối chiếu và [bằng chứng](../tests/README.md). |
| `compose.yaml`, `.env.example`, `.github/workflows/` | Môi trường local và CI từ S001. Lệnh thực tế, thư mục chạy và phiên bản đã xác minh ghi trong [README](../README.md). |

## Tên và giao tiếp

- Giữ nguyên mã `SPEC-003`, `S003`, `S003-T01`, `F13` và `B01` theo từng tài liệu. Tên thư mục bằng chứng dùng đầy đủ mã SPEC và ba chữ số.
- Python dùng `snake_case` cho module, hàm, biến và `PascalCase` cho lớp. Dart dùng `lower_snake_case.dart`, `lowerCamelCase` cho biến, hàm và `UpperCamelCase` cho kiểu. Tên kỹ thuật bằng tiếng Anh. Chuỗi hiển thị qua hệ thống bản địa hóa Anh/Việt.
- Domain không import framework, UI hay SDK nhà cung cấp. Chuyển dữ liệu thư viện sang kiểu của ARTY tại adapter. Ghi rõ phiên bản schema, đơn vị, nguồn và lý do thiếu dữ liệu. Dùng `null` hoặc trạng thái `unknown` cho phép đo thiếu.
- Dùng OpenAPI từ FastAPI cho hợp đồng HTTP. API nghiệp vụ ở `/v1`. Hai đường kiểm tra hạ tầng là `/healthz` và `/readyz`. Dùng UUID cho ID tài nguyên, UTC ISO-8601 cho thời gian thực và mili giây theo PTS cho vị trí trong clip.
- Trả `X-Request-ID` và cùng `request_id` trong lỗi. Từ S009 nối yêu cầu với `job_id`, `stage`, `attempt` trong log nội bộ. Không ghi thông tin định danh cá nhân, secret, nội dung video hay URL ký sẵn.

## Cấu hình và dữ liệu

- Khóa SDK, thư viện và công cụ thực sự sử dụng. Với model, ghi nguồn, phiên bản, checksum và license khi đưa vào SPEC sử dụng nó. Theo [backend README](../backend/README.md) khi đổi dependency hoặc migration.
- Dùng `.env.example` mô tả tên biến, mục đích, giá trị mẫu an toàn và môi trường cần dùng. Giá trị thật ở cấu hình local hoặc kho secret của môi trường. S001 tạo quy tắc bỏ qua file cục bộ trước khi sinh file môi trường.
- Dữ liệu mẫu mặc định là tổng hợp. Với clip được phép sử dụng, lưu thông tin quyền và phạm vi xử lý ở nơi phù hợp. Không đưa video cá nhân, khóa ký, file môi trường thật hoặc log thô vào Git, ảnh hay báo cáo.
- Dữ liệu của người thật nằm trong một thư mục tên `arty-private` ngoài repo; agent AI không mở. Xem [dữ liệu người thật](agents/data-privacy.md).
- Preview, gallery và điều khiển mô phỏng chỉ có trong debug. Xem [UI-REVIEW](UI-REVIEW.md) trước khi thay giao diện.

## Git và bàn giao

1. Trước khi sửa, kiểm tra đúng repo và nhánh bằng `git rev-parse --show-toplevel`, `git status --short --branch`, `git diff` và `git diff --cached`. Xem riêng file chưa được theo dõi. Giữ nguyên công việc khác trong checkout.
2. Khi tiếp quản, giữ nhánh hiện có trừ khi owner chỉ định khác. Nếu cần nhánh mới, dùng prefix phù hợp với agent và môi trường, ví dụ `codex/spec-001-foundation` hoặc `claude/spec-001-foundation`. Không bắt buộc tạo nhánh hoặc PR cho mọi việc.
3. Stage đúng file thuộc thay đổi. Đọc diff đã stage trước khi commit. Ưu tiên thông điệp ngắn nêu phạm vi và kết quả, ví dụ `docs: clarify SPEC handoff` hoặc `feat(S001): add health endpoints`.
4. Khi được giao mở PR, mặc định tạo bản nháp. Nêu SPEC, thay đổi, bằng chứng, UI và điểm còn vướng. Chỉ push, merge hoặc phát hành trong phạm vi owner giao. Sau khi push, đối chiếu commit trên nhánh đích.
5. Dùng [mẫu báo cáo](../tests/EVIDENCE-TEMPLATE.md) và cập nhật [STATUS](STATUS.md). Ghi commit của code được kiểm tra. Nếu còn thay đổi local, ghi rõ phần chưa commit. Không dùng commit gốc để chứng minh một thay đổi chưa có trong commit đó.

## Dọn dung lượng ổ đĩa

Bắt buộc sau mỗi SPEC, theo [AGENTS §8](../AGENTS.md#8-dọn-dung-lượng-ổ-đĩa-sau-mỗi-spec-bắt-buộc). Chạy `scripts\cleanup_disk.ps1 -ReportOnly`, sau đó `scripts\cleanup_disk.ps1`. Khi file `docker_data.vhdx` phình hoặc ổ C còn dưới 30 GB, thêm `-CompactDocker -AcceptDockerRestart` khi Owner đồng ý (dừng Docker và WSL, cần UAC). Ghi dung lượng ổ C trước/sau vào báo cáo SPEC và [Handoff log](STATUS.md#handoff-log). Nguồn phình hay gặp: file Docker VHDX, volume vô danh sinh ra khi chạy test backend, build cache, snapshot emulator, cache Gradle, `frontend/build`. Không xóa volume có tên, fixture, bằng chứng hay file chưa theo dõi.

## Phối hợp giữa các AI

- Mỗi checkout chỉ có một agent được ghi thay đổi tại một thời điểm. Trước khi bàn giao, agent đang sửa dừng ghi và nêu rõ trong [STATUS](STATUS.md#handoff-log) phạm vi file, phần còn dở và quyền sửa đã được chuyển cho ai. Khi chỉ được giao đọc, báo kết quả trong phiên làm việc.
- Agent tiếp quản đối chiếu bàn giao với nhánh, HEAD, thay đổi đã stage, chưa stage và file chưa được theo dõi theo bước 1 ở trên. Nếu chưa rõ ai đang sửa hoặc có thay đổi ngoài phạm vi bàn giao, làm rõ trước khi ghi vào phần liên quan. Không tự reset, restore, stash hoặc dọn thay đổi của người dùng hay agent khác.
- Trong một phiên Claude Code, `arty-orchestrator` và các chuyên gia dùng chung checkout: mỗi lúc một người ghi, orchestrator giữ Git và nhật ký ([đội agent](agents/multi-agent.md)).
- Khi owner cho phép làm song song, mỗi agent dùng worktree và nhánh riêng. Thống nhất trước phạm vi file, người tích hợp và người cập nhật STATUS. Chỉ một SPEC được triển khai tại một thời điểm.
