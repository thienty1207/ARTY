# ARTY

**Master the art of football.**<br>
Mobile-first AI football skills coach · Owner: Hồ Thiên Tỷ

ARTY giúp người tập phân tích video kỹ thuật cá nhân, so sánh với clip mẫu, nhận phản hồi có bằng chứng và theo dõi tiến bộ. ART = nghệ thuật; TY = dấu ấn tên Tỷ.

## Bắt đầu tại đây

Mở **[START-HERE.md](START-HERE.md)** để tiếp quản dự án. Xem **[STATUS.md](docs/STATUS.md)** để biết SPEC đang làm, bằng chứng, phần chờ duyệt và bước kế tiếp. Các mốc bên dưới mô tả kế hoạch sản phẩm. Tính năng đã chạy được cần có bằng chứng tương ứng.

## Stack MVP đã chốt · 15/12/2026

| Thành phần | Lựa chọn |
|---|---|
| iOS và Android | Flutter/Dart, Riverpod, go_router, Dio, SQLite/Drift. Preview dùng `device_preview` trong debug. |
| Môi trường Python | `uv` quản lý Python, môi trường ảo và thư viện. API và worker dùng chung `pyproject.toml` và `uv.lock`. Xem [quy trình backend](backend/README.md). |
| API và dữ liệu | Python, FastAPI, Uvicorn, Pydantic, PostgreSQL, SQLAlchemy và Alembic. App dùng hợp đồng OpenAPI. |
| Xử lý nền | Celery và Redis. API và worker dùng chung mã Python, chạy ở hai tiến trình riêng. |
| Video và AI | PyAV/FFmpeg, OpenCV, MediaPipe, NumPy và SciPy. Gemini Flash-Lite giải thích kết quả có bằng chứng. |
| Tài khoản | ARTY tự quản lý đăng nhập email, xác minh, khôi phục tài khoản và thu hồi phiên bằng FastAPI/PostgreSQL từ S007. Không dùng Firebase. |
| Lưu trữ và thanh toán | File local cho PoC, upload trực tiếp vào Cloudflare R2 riêng tư từ S008. RevenueCat và thanh toán qua store từ S014. |
| Vận hành | Docker Compose với container Linux, Caddy, GitHub Actions. |

Giữ FastAPI để API và worker dùng chung kiểu dữ liệu và logic nghiệp vụ. Đổi riêng API sang TypeScript hoặc Rust sẽ thêm ngôn ngữ bên cạnh Dart và Python. Xem [so sánh backend và quyết định Auth](docs/DECISIONS.md) cùng [kiến trúc chi tiết](docs/ARCHITECTURE.md).

Theo [ADR-022](docs/DECISIONS.md#adr-022), ưu tiên thư viện đáp ứng yêu cầu. Chưa SPEC nào cần mã Rust riêng. Tách phần tính toán khỏi API và giao diện bằng dữ liệu có phiên bản để có thể thay từng thuật toán sau này. Xem [kế hoạch đánh giá Rust](docs/ARCHITECTURE.md#rust).

[S001](docs/specs/SPEC-001-FOUNDATION.md) yêu cầu CI chạy Pyright strict, Ruff và pytest. Khi có lỗi, dùng `request_id` để tra log API. Từ S009, dùng thêm `job_id` để tìm bước xử lý video bị lỗi trong worker.

### Các mốc đến bản phát hành

1. **S001** khóa phiên bản tương thích, tạo API, worker mẫu, app shell và preview. Dùng dữ liệu mẫu, xác thực giả lập và file local.
2. **S002–S006** chứng minh luồng chọn hai clip dứt điểm, đo tư thế, so sánh và xem lại đúng thời điểm. Nhận xét lỗi thực tế cần dữ liệu có quyền sử dụng và tiêu chí do HLV duyệt.
3. **S007–S015** hoàn thiện tài khoản, upload, xử lý nền, quay video, đánh giá, lịch sử, quyền riêng tư, thanh toán và kiểm tra trước phát hành. Chuẩn bị sớm môi trường ký bản iOS và kiểm tra yêu cầu thử nghiệm của tài khoản Play Console theo [S015](docs/specs/SPEC-015-MVP-RELEASE-GATE.md).

## Bản đồ dự án

| Nhu cầu | Tài liệu |
|---|---|
| Nhận và bàn giao công việc | [Hướng dẫn cho AI](START-HERE.md) · [AGENTS](AGENTS.md) · [STATUS](docs/STATUS.md) · [Đội agent Claude Code](docs/agents/multi-agent.md) |
| Xác định phạm vi và phụ thuộc | [PRD](docs/PRD.md) · [28 SPEC](docs/specs/INDEX.md) |
| Hiểu hệ thống và quy ước triển khai | [ARCHITECTURE](docs/ARCHITECTURE.md) · [DECISIONS](docs/DECISIONS.md) · [CONVENTIONS](docs/CONVENTIONS.md) |
| Duyệt thiết kế | [DESIGN](docs/DESIGN.md) · [UI-REVIEW](docs/UI-REVIEW.md) |
| Tra cứu theo thư mục | [Frontend](frontend/README.md) · [Backend](backend/README.md) · [Tests](tests/README.md) · [Mẫu nghiệm thu](tests/EVIDENCE-TEMPLATE.md) |

## UI Preview (SPEC-001)
Xem app Flutter trên Brave bằng Flutter Web: thanh công cụ nổi trong app đổi preset thiết bị (iPhone SE/16, Pixel 10, Galaxy S25, iPad Air 11", Galaxy Tab S11), xoay dọc/ngang, Light/Dark, English/Tiếng Việt và cỡ chữ 80–200%. Màn hình gallery có các trạng thái loading, empty, error và success dùng dữ liệu synthetic với fake repository. Trạng thái UI chờ owner duyệt nằm trong [STATUS](docs/STATUS.md).

```powershell
scripts\preview.ps1            # Brave trên máy này, http://localhost:8080
scripts\preview.ps1 -Lan       # thêm iPhone/Android cùng Wi-Fi: in URL LAN và mã QR
scripts\preview.ps1 -Lan -DryRun   # chỉ in URL, QR và lệnh; không chạy gì, không mở port
```

Lệnh tương đương chạy trực tiếp từ `frontend/` là `flutter run -d web-server --web-hostname 0.0.0.0 --web-port 8080` (SDK đã kiểm chứng: Flutter 3.50.3 / Dart 3.14.3). Trong cửa sổ đó: `r` = Hot Reload (giữ state), `R` = Hot Restart (xóa state), `q` = thoát. Refresh trình duyệt cũng xóa state. Màn hình Preview gallery → "State probe" có hai bộ đếm dùng để tự kiểm tra điều này; bằng chứng đã chạy nằm ở [báo cáo S001](tests/evidence/SPEC-001/README.md).

- Chế độ mặc định chỉ nghe ở `localhost`. `-Lan` nghe ở `0.0.0.0` và chỉ in địa chỉ IP riêng (10.x, 172.16–31.x, 192.168.x) của máy. Script không mở port trên router, không đổi Windows Firewall và không đưa gì lên Internet. Nếu Windows hỏi quyền cho Flutter/Dart, chỉ chọn mạng Private. Nhấn `q` khi review xong. Không commit URL LAN hoặc mã QR, không chụp màn hình có thẻ LAN.
- Preview chỉ có trong bản debug. Bản release không chứa Device Preview, thanh công cụ, gallery, route `/__preview/...` hay dữ liệu mẫu; kiểm tra bằng `scripts/check_release_build.py` (xem bên dưới) và CI.
- Device Preview mô phỏng kích thước, safe area, hướng, độ sáng, ngôn ngữ và cỡ chữ. Nó không mô phỏng camera, hiệu năng, decoder hay hành vi native, nên bản web trên iPhone không thay cho kiểm thử app native trên thiết bị thật.
- `device_preview` 3.0.0 chưa build được trên Flutter 3.50, nên bản vá một dòng của upstream được đặt trong `frontend/third_party/device_preview` ([lý do và khi nào gỡ](frontend/third_party/device_preview/PATCH.md)).

Mỗi SPEC làm đổi UI lưu ảnh thật và hướng dẫn chạy preview trong `tests/evidence/SPEC-NNN/ui/`, rồi chờ owner duyệt trước khi đánh dấu DONE. Quy trình chi tiết ở [UI-REVIEW](docs/UI-REVIEW.md).

## Getting started (đã kiểm chứng trong SPEC-001)
Yêu cầu: Git, [uv](https://docs.astral.sh/uv/) (đã dùng 0.13.15, tự tải CPython 3.14.11 theo `backend/.python-version`), Docker Desktop hoặc Docker Engine có Compose v2 (Linux containers), Flutter stable 3.50.3 (thêm `flutter\bin` vào `PATH`) và Brave hoặc Chrome để xem preview. Lệnh `ffmpeg` và `ffprobe` không cài trong image worker; PyAV đi kèm thư viện FFmpeg. Build APK debug cần Android SDK Platform 36, Build-Tools 36.0.0, NDK 28.2.13676358 và JDK (xem `frontend/README.md`). Build iOS cần macOS/Xcode và signing nên chưa nằm trong S001. Không cần GPU, domain, server hay API key: test dùng fake adapters và dữ liệu synthetic. Không commit credentials hoặc video khách hàng.

| Việc | Lệnh (từ thư mục gốc, trừ khi ghi khác) |
|---|---|
| Cài môi trường backend khóa theo lockfile | `uv sync --locked` (trong `backend/`) |
| Chạy stack phát triển: API, worker, PostgreSQL, Redis | `docker compose up -d --build` |
| Kiểm tra | `curl -i http://127.0.0.1:8000/healthz`, `/readyz` (port chỉ mở trên `127.0.0.1`) |
| Dừng, giữ dữ liệu / chạy lại | `docker compose stop` / `docker compose start` |
| Gỡ container, giữ volume dữ liệu | `docker compose down` (không dùng `-v` nếu muốn giữ dữ liệu) |
| Tất cả cổng chất lượng backend trong stack tạm | `uv run --no-project python scripts/test_backend.py` |
| Stack phát triển có chạy đúng không (project tạm) | `uv run --no-project python scripts/smoke_backend_stack.py` |
| Test không đụng dữ liệu phát triển | `uv run --no-project python scripts/verify_test_isolation.py` |
| Flutter: phân tích, test | `flutter pub get`, `flutter analyze`, `flutter test` (trong `frontend/`) |
| Flutter: build web debug và release | `flutter build web --debug --output build/web-debug` và `flutter build web --release --output build/web-release` |
| Bản release không có preview | `python scripts/check_release_build.py --release frontend/build/web-release --debug frontend/build/web-debug` |
| Xem app | `scripts\preview.ps1` |
| SPEC-003: tải hai model pose đúng checksum vào `models/pose/` (Git bỏ qua) | `uv run --no-project python scripts/prepare_pose_models.py` |
| SPEC-003: tải và cắt video thử có giấy phép (cần image test) | `uv run --no-project python scripts/prepare_pose_fixtures.py` |
| SPEC-003: tải libyuv đúng revision vào `third_party/` (chỉ spike Android cần) | `uv run --no-project python scripts/prepare_libyuv.py` |
| SPEC-003: inference thật trong image worker, không mạng | `docker build -t arty-ci-worker:local --target worker backend`, rồi `uv run --no-project python scripts/smoke_pose_inference.py arty-ci-worker:local` |
| SPEC-003: bộ dữ liệu đánh giá, khoảng trống còn thiếu (trong `backend/`) | `uv run python -m app.tools.dataset check ../tests/fixtures/football/dataset.json` ([mô tả](tests/fixtures/football/README.md)) |
| SPEC-003: gán nhãn và chấm 3–5 cú sút đầu tiên | [hướng dẫn 17 bước](tests/fixtures/football/PILOT-GUIDE.md) |
| SPEC-003: đo engine chuyển động Dart (trong `frontend/`) | `dart run tool/motion_benchmark.dart` (JIT) hoặc `dart compile exe tool/motion_benchmark.dart -o <file>` (AOT) |

Pipeline pose chạy trên file local bằng `python -m app.tools.pose_spike` trong image có extra `worker`, với `docker run --network none`; lệnh mẫu và spike Android nằm trong [báo cáo S003](tests/evidence/SPEC-003/README.md), [báo cáo Prompt 12](tests/evidence/SPEC-003/prompt12-report.md) và [báo cáo Prompt 13](tests/evidence/SPEC-003/prompt13-report.md) (libyuv, đo hiệu năng, độ tin cậy). Đây là spike theo ADR-010 (Owner chọn phương án C, điều kiện phát hành còn mở), app phát hành không gọi pipeline nào. Bản thử đo hai video trên máy ([ADR-033](docs/DECISIONS.md#adr-033)) chỉ có khi build với cả `-Party.poseTrial=true` và `--dart-define=ARTY_POSE_TRIAL=true`, ở debug hoặc profile trên Android.

Tra một request lỗi: mọi response có header `X-Request-ID` (lỗi lặp lại ở `error.request_id`); chạy `docker compose logs api worker | findstr <request_id>` (PowerShell) hoặc `grep` để lấy các dòng JSON của request đó. Chi tiết, giới hạn của bộ lọc log và cách chạy API ngoài Docker ở [backend/README](backend/README.md). CI chạy các lệnh trên ở [.github/workflows/ci.yml](.github/workflows/ci.yml).
