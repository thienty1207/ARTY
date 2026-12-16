# SPEC-001 · Foundation

| Mục | Nội dung |
|---|---|
| Ngày, giờ và múi giờ | 16/12/2026, khoảng 01:53–02:40 (giờ máy owner, UTC+7) |
| Phiên bản được kiểm tra | Nhánh `main`. Backend: `2b55ef4`, `d9aeab8`, `1b744e4`. Flutter, preview, CI: `f04e37e`, `5cac736`, `7100c0c`; ghi bằng chứng ở `21e6abd`. Đợt rà soát `code-review` nằm ở commit tiếp theo trên `main` (xem STATUS). Các lần chạy cục bộ dùng working copy trùng các commit đó. |
| Phạm vi | Hạ tầng S001 (enabler, không tính vào 50+6). **Đã làm: bước 1–5** (công cụ, khởi tạo local, backend, app shell Flutter và UI Preview, CI, release smoke, README). Owner đã xác nhận T04 và T07 PASS. |
| Môi trường | Windows 11 Pro 10.0.26300, AMD Ryzen 5 5500U, RAM 15,3 GB. uv 0.13.15, Docker Engine 29.10.2 (`linux/amd64`) + Compose 5.8.1. Kiểm tra backend trong container `python:3.14-slim` (Debian 13, CPython 3.14.11). Flutter 3.50.3 (stable) / Dart 3.14.3 tại `C:\src\flutter`; Brave (Chromium 159.0.8154.59) điều khiển bằng `playwright-core`. CI: `ubuntu-latest` (Docker Compose v2, uv 0.13.15, Flutter 3.50.3). |
| Dữ liệu và dịch vụ | Dữ liệu tổng hợp. Fake adapter cho Gemini và phiên ARTY. PostgreSQL 18 và Redis 8 chạy local trong Compose. Không secret, không dịch vụ trả phí, không Firebase, không Rust. |
| Trạng thái SPEC | `DONE` từ 16/12/2026, owner xác nhận T01–T07 PASS (xem [STATUS](../../../docs/STATUS.md#s001)) |

## Kết quả từng tiêu chí

Mỗi dòng được đánh giá theo đúng câu chữ của [SPEC-001](../../../docs/specs/SPEC-001-FOUNDATION.md), không suy ra từ số lượng test.

| ID | Lệnh hoặc bước thao tác và thư mục chạy | Mong đợi | Thực tế | Kết quả | Bằng chứng hoặc giới hạn |
|---|---|---|---|---|---|
| S001-T01 | Bản clone mới của `7100c0c` rồi làm theo README gốc: `uv sync --locked`, Ruff, `pytest`; `docker compose up` qua `scripts/smoke_backend_stack.py`; `flutter pub get/analyze/test/build web`; tra `request_id`; CI | API, worker, DB và app shell chạy; có Pyright strict, Ruff, pytest, cách tra `request_id`; CI đạt | Smoke 13/13 (API, worker, DB, Redis, tra `request_id`); app shell chạy trên Brave; Pyright 0 lỗi, Ruff sạch, 94 passed (Linux) và 73 passed, 1 skipped (host); clone mới: sync, Ruff, 73 passed, `flutter analyze` sạch, 20 test Flutter, hai bản build web đạt; **CI run `49698390761` xanh cả ba job** | PASS (có giới hạn) | Giới hạn: "môi trường sạch" là bản clone mới và runner Ubuntu mới của GitHub, chưa phải một máy vật lý khác; Docker Compose trong clone mới chỉ chạy trên CI. [`logs/`](logs/), CI: https://github.com/thienty1207/ARTY/actions/runs/49698390761 |
| S001-T02 | `.github/workflows/ci.yml` | CI chạy với fake adapters, không gọi dịch vụ trả phí, không secret | Workflow không dùng `secrets.*` hay khóa API (0 lần xuất hiện), quyền `contents: read`; test dùng fake adapter và fixture `no_network` chặn mạng; Redis/PostgreSQL là dịch vụ tạm trong Compose | PASS | Actions ghim theo SHA. CI xanh ở trên |
| S001-T03 | `flutter run -d web-server --web-port 8099` (cổng 8099 để không đụng 8080), Brave qua `playwright-core`, `r` và `R` gửi vào stdin | App shell mở được; Hot Reload hoạt động; SDK, lệnh, giới hạn được ghi | Xem "Hot Reload" bên dưới: sửa nguồn `build A` → `build B`, Hot Reload giữ hai bộ đếm (3 và 3), Hot Restart và refresh trình duyệt đưa về 0 | PASS | [`ui/hot-reload-result.json`](ui/hot-reload-result.json), `ui/hot-*.png`. Giới hạn: `web-server` hỗ trợ debug giới hạn; Hot Reload kiểm chứng trên Brave/Chromium 159, chưa trên Safari của iPhone |
| S001-T04 | — | Mở qua LAN từ iPhone, helper đưa URL và QR | Helper `scripts/preview.ps1 -Lan` đã in URL LAN riêng và mã QR (`-DryRun`, không bind port). Owner **báo đã mở được trên iPhone thật** (16/12/2026, iPhone 17 Pro Max do owner báo, Safari iOS 26.6.1 theo user-agent trong log): bản release (cổng 8081) hiện màn hình chủ, bản debug (cổng 8080) hiện sau 3,9 s ở lần mở thứ hai, xem mục "Mở trên iPhone". Em chưa tự chụp được bằng iPhone | PASS (giới hạn) | **Owner xác nhận PASS ngày 16/12/2026** (iPhone 17 Pro Max, Safari iOS 26.6.1). Giới hạn: chỉ một iPhone thật; bản debug lần tải đầu chậm hơn 45 s (xem "Mở trên iPhone"). PASS này **không** có nghĩa app chỉ hỗ trợ máy đó: yêu cầu responsive cho nhiều cỡ màn hình vẫn áp dụng ở mọi SPEC UI |
| S001-T05 | Thanh công cụ trong app, qua Brave | Đổi iPhone/Android/tablet, hướng, Light/Dark, English/Vietnamese, cỡ chữ; layout cập nhật; preset và trạng thái mẫu chạy | 19 ảnh chụp từ app đang chạy, mỗi ảnh có metadata; thiết bị: iPhone SE, iPhone 16, Pixel 10, iPad Air 11" (dọc và ngang); Light/Dark; en/vi; cỡ chữ 200%; 4 trạng thái mẫu ở hai bộ theme/locale | PASS (có giới hạn) | Mục "Ảnh chụp" và [`logs/t05-state-through-toolbar.json`](logs/t05-state-through-toolbar.json): hai bộ đếm giữ nguyên qua 12 lần đổi toolbar (thiết bị, hướng, theme, cỡ chữ, ngôn ngữ). Giới hạn: toolbar chỉ kiểm bằng Brave, chưa có test tự động với controller thật; Galaxy S25 và Galaxy Tab S11 có trong thanh công cụ nhưng chưa chụp; Device Preview không mô phỏng camera, hiệu năng, hành vi native |
| S001-T06 | `flutter build web --release`; `scripts/check_release_build.py`; mở bản release bằng Brave | Release không có toolbar, gallery, mock routes, Device Preview | Quét 9 dấu hiệu chỉ có ở mã debug: **0 lần xuất hiện** ở release (câu "Master the art of football." có mặt làm đối chứng), cả 9 có mặt ở bản debug; trên Brave, release không có khung thiết bị, không có nút preview, `#/__preview/gallery` và `#/__preview/state/error` hiện "Page not found" | PASS | [`logs/release-scan.txt`](logs/release-scan.txt), [`logs/release-browser-smoke.json`](logs/release-browser-smoke.json), `ui/release-*.png`; CI chạy cùng bộ quét. Giới hạn: chỉ kiểm tra bản web; chưa build APK/IPA |
| S001-T07 | — | Ảnh thật được lưu; owner duyệt UI | Ảnh thật đã lưu ở `ui/`. **Owner duyệt UI ngày 16/12/2026** ("pass hết", sau khi xem preview trên Brave và thử trên iPhone 17 Pro Max) | PASS | Trạng thái UI: APPROVED. Duyệt này áp dụng cho màn hình chủ, gallery và các trạng thái của SPEC-001; mọi SPEC UI sau vẫn phải responsive nhiều cỡ máy và qua duyệt riêng

## Backend (bước 1–3)

Lệnh và kết quả thật ở `9d76e36`:

| Việc | Lệnh, thư mục chạy | Kết quả |
|---|---|---|
| Cổng chất lượng trên Linux | `docker compose --profile check run --build --rm check` (gốc repo) | Ruff `All checks passed`; `ruff format --check` 43 file đúng; Pyright strict `0 errors, 0 warnings`; pytest **32 passed** (26 đơn vị + 6 tích hợp với PostgreSQL, Redis và worker thật), 1 cảnh báo của thư viện |
| Cùng cổng trên host Windows | `uv sync --locked`, `uv run ruff check .`, `uv run pyright`, `uv run pytest -m "not integration"` (thư mục `backend/`) | Ruff, format, Pyright sạch; **24 passed, 2 skipped** (2 test thư viện video bị bỏ qua vì host không cài extra `worker`; chúng chạy và đạt trong container) |
| Khởi động stack | `docker compose up -d --build api worker` | `db`, `redis`, `api` healthy; `migrate` chạy xong; `worker` chạy |
| `GET /healthz` | `curl -i http://127.0.0.1:8000/healthz` | `200 {"status":"ok"}`, có `x-request-id` |
| `GET /readyz` bình thường | `curl -i http://127.0.0.1:8000/readyz` | `200 {"status":"ready","checks":{"postgres":"ok","redis":"ok"}}` |
| `/readyz` khi Redis tắt | `docker compose stop redis` rồi gọi `/readyz` | `503`, `error.code=dependency_unavailable`, `message="Not ready: redis unavailable"`, `retryable=true`, `request_id` trùng header; `/healthz` vẫn `200`; bật lại Redis thì `/readyz` về `200` |
| Lỗi 404 | `curl -i http://127.0.0.1:8000/missing` | Envelope `not_found` có `request_id`, header `x-request-id` chỉ xuất hiện một lần |
| Tra lỗi bằng request ID | `docker compose logs api` rồi lọc theo `request_id` | Log JSON `request.completed` có đúng `request_id`, không chứa query string |
| Worker thực thi tác vụ mẫu | `docker compose exec -T worker python -m app.tools.worker_smoke` | `{"ok": true, "smoke_run_id": ..., "worker_name": ..., "latency_ms": 1029}` (một lần đo, môi trường cá nhân) |
| Migration | Test `tests/integration/test_migrations.py` | `upgrade` tạo đúng bảng S001, `downgrade` gỡ bảng; phiên bản `0001` |
| Hợp đồng OpenAPI | `tests/contract/openapi.json`, test `test_openapi_matches_committed_contract` | Khớp; chỉ có đường `/healthz` và `/readyz` |

### Chọn Python và thư viện video

Bằng chứng thô: [`python-compat/`](python-compat/) (chạy trong container Linux, uv 0.13.15).

- Vòng 1 (cài tự do): `mediapipe` kéo thêm `opencv-contrib-python`, nên môi trường có **hai** gói cung cấp `cv2` (`opencv-contrib-python` và `opencv-python-headless`), trái quy tắc của SPEC. Import `cv2` và `mediapipe` còn lỗi `libxcb.so.1` trên image slim.
- Vòng 2 (theo dự án): `pyproject.toml` khai `[tool.uv] exclude-dependencies = ["opencv-contrib-python"]`. Kết quả: chỉ `opencv-python-headless` cung cấp `cv2`; `cv2`, `av`, `numpy`, `scipy`, `dtaidistance`, `mediapipe` và `PoseLandmarker` đều import được trên **cả CPython 3.12.16 và 3.14.11**.
- **Chọn 3.14** theo ưu tiên của SPEC vì API, Celery và thư viện video chạy được cùng nhau. Sau khi owner chốt CPython 3.14.11, `.python-version` = `3.14.11` (trước đó là `3.14`), `requires-python = ">=3.14,<3.15"`, `uv.lock` ở `backend/`.
- Chưa kiểm tra: chạy thật MediaPipe trên video (thuộc S003). Mới chứng minh cài đặt và import được.

### Lỗi đã gặp và đã sửa trong phiên này

- Header `X-Request-ID` bị ghi hai lần (`"id, id"`) ở phản hồi 404 và 422: middleware cộng thêm vào header mà trình xử lý lỗi cũng đã đặt. Sửa ở `backend/app/core/middleware.py`; 3 test đã bắt được lỗi này.
- Fixture `no_network` chặn nhầm `socketpair` của asyncio trên Windows (11 test đơn vị lỗi trên host). Sửa ở `backend/tests/conftest.py`.
- Compose publish PostgreSQL ở `127.0.0.1:5432` bị lỗi bind trên máy owner vì đã có PostgreSQL cài sẵn dùng cổng này. Đổi mặc định sang `15432` (DB) và `16379` (Redis); cập nhật `.env.example` và `backend/app/core/config.py`.
- Image `dev` thiếu `libatomic1` nên Pyright (Node do gói tự tải) không chạy được. Đã cài thư viện và tải sẵn Node lúc build.
- Test hợp đồng OpenAPI không thấy file hợp đồng trong container. Compose gắn `tests/contract` vào container `check` (chỉ đọc) và test đọc đường dẫn từ biến `ARTY_OPENAPI_CONTRACT`.
- Ruff: 12 lỗi tự sửa được (thứ tự import), 6 lỗi sửa tay; Pyright: 3 lỗi sửa. `.gitattributes` ép LF vì Docker đọc working copy trên Windows.

### Sửa lỗi log exception chứa dữ liệu nhạy cảm (commit `597850c`)

Vấn đề do Codex báo, em kiểm tra lại độc lập: khi request gặp exception ngoài dự kiến, `request.unhandled_exception` ghi `exc_info=True` và bộ `structlog.ExceptionRenderer` đưa nguyên văn `exc_value` vào log, cả của exception gốc trong chuỗi `raise ... from ...`. `redact_sensitive` chỉ che được khóa nhạy cảm và chuỗi dạng `Bearer`/query ký sẵn, không che được bí mật nằm trong văn bản tự do. Log còn chứa đường dẫn tuyệt đối trên máy.

| Việc | Lệnh, thư mục chạy | Kết quả |
|---|---|---|
| Tái hiện trước khi sửa (dữ liệu giả: `FAKE-TOKEN-abc123`, `fake.person@example.com`, `4111-FAKE-CARD`) | Script tạm gọi route ném `RuntimeError(...) from ValueError(...)` qua `TestClient` (thư mục `backend/`, không commit) | Log chứa email, token và số thẻ giả; có `D:\...` đường dẫn tuyệt đối. Chỉ chữ ký trong URL bị che |
| Sau khi sửa, cùng kịch bản | như trên | Không còn chuỗi giả nào trong log; có `request_id`, `exc_type`, loại exception của cả chuỗi và vị trí (file tương đối, dòng, hàm) |
| Đột biến (cố ý ghi `str(exc)`) | Sửa tạm `logging.py`, chạy `uv run pytest tests/unit/test_logging.py`, rồi hoàn lại | 4 test mới **fail** như mong đợi; hoàn lại thì 8/8 đạt |
| Ruff, format, Pyright strict trên host | `uv run ruff check .`, `uv run ruff format --check .`, `uv run pyright` (thư mục `backend/`) | Sạch, 0 lỗi |
| pytest đơn vị trên host Windows | `uv run pytest -m "not integration"` | **29 passed, 2 skipped** |
| Cổng đầy đủ trên Linux | `docker compose --profile check run --build --rm check` (gốc repo) | Ruff đạt, format đạt, Pyright 0 lỗi, pytest **37 passed** (gồm 6 test tích hợp) |

Cách sửa: thay `ExceptionRenderer` bằng `render_safe_exception` trong `backend/app/core/logging.py`. Log chỉ giữ `exception` là danh sách `{type, frames[{file,line,function}], relation}` (tối đa 8 exception trong chuỗi, 40 khung gần nhất), không có thông báo, `__notes__`, dòng mã nguồn hay biến cục bộ. Đường dẫn được rút về dạng tương đối (`app/...`, `site-packages/...` hoặc tên file). `SafeFormatter` áp dụng cùng quy tắc cho log của thư viện qua `logging` chuẩn. Test mới (`backend/tests/unit/test_logging.py`, chỉ dùng dữ liệu giả): đường 500 qua middleware (phản hồi, `request_id` khớp header, log `request.completed` status 500), exception có chuỗi `from`, ghi chú, vòng lặp context, `ExceptionGroup`, log của thư viện chuẩn.

**Lịch sử:** ba mục chưa xử lý ở lần sửa này (dòng lỗi Celery, mã gọi tự đưa `str(exc)` vào log, log của uvicorn) được xử lý hoặc ghi giới hạn ở mục "Rà soát độc lập của Codex và khắc phục" bên dưới.

## Rà soát độc lập của Codex và khắc phục (backend)

Codex Astra xác nhận Ruff, Pyright strict và test đạt ở `b0a134c`, rồi tái hiện thêm các vấn đề dưới đây. Mục này là lần chạy riêng của Claude Code: tái hiện, sửa, rồi chạy lại trên Windows và Linux. Kết quả của Codex không được dùng làm bằng chứng. Commit đã kiểm tra: `2b55ef4` (cách ly test), `d9aeab8` (log), `1b744e4` (chất lượng backend); chạy trên working tree chính là ba commit đó. Log thô: [`logs/`](logs/). Các lỗi trước khi sửa: [`logs/red-before-fix.txt`](logs/red-before-fix.txt).

### P0 · Cách ly PostgreSQL và Redis của test

| | |
|---|---|
| Tái hiện | Trong project Compose tạm `arty-repro-iso1`: thêm một dòng `worker_smoke_runs` (`dev-sample-row`), chạy `check` cũ chỉ với `tests/integration/test_migrations.py` → test **PASS**, dòng mẫu còn **0** (trước đó 1). Project tạm đã xóa, hai volume `arty_*` của owner không bị đụng. |
| Nguyên nhân | Service `check` trong `compose.yaml` dùng chung `ARTY_DATABASE_URL`/`ARTY_REDIS_URL` với stack phát triển; `test_migrations` gọi `downgrade base`; không có bước nào kiểm tra database có được phép xóa. Pytest từ host cũng mặc định trỏ vào `localhost:15432`. |
| Cách sửa | `compose.test.yaml` (project, mạng, PostgreSQL `tmpfs`, Redis không lưu đĩa, queue Celery `arty-test`, không volume, không cổng cố định) chỉ khởi động qua `scripts/test_backend.py`: mỗi lần có token ngẫu nhiên và tên project riêng, chỉ xóa đúng project đó. `app/core/safety.py` chỉ chấp nhận khi **đồng thời**: `ARTY_ENVIRONMENT=test`, token ≥ 32 ký tự, không phải địa chỉ dev mặc định, tên DB bắt đầu `arty_test`, dấu hiệu trong DB (`ALTER DATABASE … SET arty.sandbox_token`) khớp token; Redis: mật khẩu = token và tắt persistence. `migrations/env.py` từ chối mọi kế hoạch không phải upgrade trước bước đầu tiên; `tests/conftest.py` dừng pytest (exit 2) trước test đầu nếu có integration test mà đích không hợp lệ. Queue Celery theo môi trường (`ARTY_CELERY_QUEUE`). Service `check` đã bỏ khỏi `compose.yaml`. |
| Regression test | `tests/unit/test_safety.py` (20), `tests/integration/test_sandbox_isolation.py` (10: DB mới từ trạng thái trống, ma trận từ chối 6 trường hợp, upgrade vẫn chạy trên DB không đánh dấu, Redis, queue test/dev không ăn task của nhau), `test_migrations.py` (upgrade, downgrade `-1`, upgrade). Đột biến (tắt kiểm tra trong `env.py`) làm 6 test từ chối **fail**. |
| Kiểm chứng từ bên ngoài | `scripts/verify_test_isolation.py` dựng stack phát triển **giả lập** (`compose.yaml`, project `arty-isosim-*`, volume và cổng riêng, dữ liệu tổng hợp), chạy toàn bộ cổng chất lượng trong stack test, rồi chĩa các lệnh phá dữ liệu vào stack giả lập: `alembic downgrade` ở bốn cấu hình sai và pytest integration từ host đều bị từ chối trước khi chạy; dòng mẫu, dòng trong DB tên `arty_test` không có dấu hiệu, khóa canary Redis, độ dài queue và bảng đều không đổi; worker giả lập vẫn tự nhận và chạy task đang chờ; volume thật `arty_*` giữ nguyên tên và thời điểm tạo. **17/17 kiểm tra đạt** ([`logs/isolation-verification.txt`](logs/isolation-verification.txt)). |

### P0 · Log và quyền riêng tư

| Vấn đề tái hiện | Nguyên nhân | Cách sửa | Regression test |
|---|---|---|---|
| Uvicorn access log in nguyên query string (`/healthz?token=…`) | Logger `uvicorn.access` có handler riêng, không đi qua bộ lọc | Tắt `uvicorn.access` trong `configure_logging` (áp dụng mọi cách chạy: Compose, `uvicorn … --factory`, `--reload`) và thêm `--no-access-log` vào Dockerfile và hướng dẫn chạy; middleware giữ method, status, `duration_ms`, `request_id`, `route` | `tests/process/test_uvicorn_logging.py` (tiến trình uvicorn thật, mặc định và `--access-log`; đọc toàn bộ stdout và stderr) |
| Middleware ghi `scope["path"]` (giá trị động, 404) | Ghi đường dẫn cụ thể | Ghi template đã đăng ký (`/probe/users/{user_id}`) hoặc `(unmatched)`; thêm `module` và `error_code` theo ARCHITECTURE; không còn trường `path` | `tests/unit/test_log_paths.py` (200, 404, 422, 500, ExceptionGroup, 503; `request_id` khớp giữa header, body và log) |
| Exception sau khi response đã bắt đầu vẫn in nội dung và traceback đường dẫn máy | `uvicorn.error` dùng formatter riêng của uvicorn | Đưa `uvicorn`/`uvicorn.error` qua `SafeFormatter` JSON; middleware vẫn `raise` (không nuốt lỗi) và không gửi response thứ hai; log giữ loại lỗi và vị trí rút gọn | `test_failure_after_the_response_started…` (đếm đúng một `HTTP/1.1` trên socket thô; `uvicorn.error` có entry đã lọc) |
| Celery: `Task qa.synthetic[…] raised unexpected: ValueError('FAKE…')` | Celery tự định dạng `repr(exception)` và kết quả vào câu log trước mọi formatter | `CeleryTaskLogFilter` trên `celery.app.trace`: giữ `task_id`, `task_name`, loại lỗi, runtime; thay text exception, `return_value`, args, kwargs, traceback; không đổi retry, ack hay trạng thái | `tests/integration/test_worker_logging.py` (worker Celery thật, broker test riêng: thất bại + retry + thành công; kiểm tra output thô gồm banner, token sandbox, đường dẫn; retry chạy đủ 2 lần, `queue=0`, `unacked=0`) và 8 test lọc trong `test_log_library_sources.py` |
| HTTPX/thư viện chuẩn in URL và đối số | Record plain-text đi qua `%(message)s` | Logger thư viện chuẩn xuất JSON; exception trong đối số log thành tên loại; query/mật khẩu trong URL và đường dẫn tuyệt đối trong văn bản tự do bị thay; `httpx`, `httpx2`, `httpcore`, `httpcore2`, `sqlalchemy.engine/pool`, `urllib3` giữ ở WARNING; cảnh báo Python (`SecurityWarning` của Celery in đường dẫn tuyệt đối) đi qua logger với vị trí tương đối | `test_log_library_sources.py` |

Các test đọc **toàn bộ** stdout và stderr (JSON lẫn text thuần) bằng `capfd` hoặc file của tiến trình con, mỗi trường hợp có chuỗi giả riêng, và đòi hỏi vẫn còn `request_id`, `route`, `error_code`, loại exception, vị trí, `task_id`. Chạy test mới với mã cũ làm test fail (ghi trong `logs/red-before-fix.txt`: uvicorn mặc định, request log, Celery); hồi lại thì đạt. Test cũ `test_request_log_has_request_id_and_never_logs_query_string` chỉ đổi khóa `path` thành `route` (khóa `path` không còn tồn tại theo yêu cầu); các test cũ khác giữ nguyên.

### P1

| Mục | Kết quả |
|---|---|
| Cảnh báo Pyright `venv .venv … not found` | Nguyên nhân: `pyproject.toml` ghim `venvPath="."`, `venv=".venv"`, còn image dùng `/opt/venv`. Đã bỏ hai dòng; Pyright dùng interpreter đầu tiên trên PATH. Xác minh: `pyright --verbose` trong image in `/opt/venv/lib/python3.14/site-packages/...` và trên host in `.venv`; cảnh báo không còn trong log Linux; strict, 0 lỗi, không thêm ignore. |
| `StarletteDeprecationWarning` về `httpx` | Starlette 1.10.0 ưu tiên `httpx2`. `httpx2` 2.18.1 (BSD-3-Clause, Python ≥ 3.11, công bố 07/12/2026, repo `pydantic/httpx2`) kéo thêm `httpcore2`, `truststore`. Mã ứng dụng không import httpx, nên chỉ thay gói trong nhóm `dev` (test), không đổi kiến trúc nên không cần ADR; `uv.lock` đổi đúng các gói đó. Cảnh báo biến mất, toàn bộ test đạt. Rủi ro: gói còn mới (9 ngày tuổi lúc kiểm tra). |
| Test thư viện video chỉ `find_spec` | Thay bằng import thật: `python -m app.tools.check_video_libs` chạy trong **image worker thật** (service `worker-libs`) và trong tiến trình con ở image dev. Kết quả: `av 19.1.0, cv2 5.1.0, numpy 2.5.5, scipy 1.18.1, dtaidistance 2.5.1, mediapipe 1.4.0`, `PoseLandmarker` có, `cv2` do đúng một distribution cung cấp (`opencv-python-headless`). CPython 3.14.11 giữ nguyên; không cài thêm Python vào uv của host. |

### Kết quả chạy lại (lần chạy của Claude Code)

| Việc | Lệnh | Kết quả |
|---|---|---|
| `uv sync --locked` | `uv sync --locked` (backend/) | `Resolved 75 packages`, `Checked 54 packages` |
| Ruff, format, Pyright strict (host) | `uv run ruff check .`, `uv run ruff format --check .`, `uv run pyright` | đạt; 58 file đúng format; 0 lỗi |
| pytest đơn vị và tiến trình trên Windows | `uv run pytest -m "not integration"` | **73 passed, 1 skipped** (thư viện video chưa cài trên host), 20 deselected ([`logs/host-windows-gates.txt`](logs/host-windows-gates.txt)) |
| Cổng đầy đủ trên Linux, stack test tạm | `uv run --no-project python scripts/test_backend.py` | Ruff, format, Pyright 0 lỗi, **94 passed** (20 integration), `worker-libs` ok ([`logs/linux-gates.txt`](logs/linux-gates.txt)) |
| Migration từ DB trống, worker smoke, API health/readiness, Redis ngừng rồi phục hồi, OpenAPI, log trong container thật | `uv run --no-project python scripts/smoke_backend_stack.py` (project tạm `arty-smoke-*`) | **13/13 đạt**: `/healthz`/`/readyz` 200; 404 envelope; log API/worker không có token/đường dẫn/email/header giả (kể cả `?token=FAKE_ONLY_TOKEN_54`); không còn dòng access log; tra được `request_id`; worker smoke ok (808 ms, một lần đo); OpenAPI trùng hợp đồng; tắt Redis → `503 dependency_unavailable`, `/healthz` 200; bật lại → 200 ([`logs/dev-stack-smoke.txt`](logs/dev-stack-smoke.txt)) |
| Dữ liệu phát triển giả lập được bảo toàn | `uv run --no-project python scripts/verify_test_isolation.py` | **17/17 đạt** ([`logs/isolation-verification.txt`](logs/isolation-verification.txt)) |

### Giới hạn còn lại của phần log

- Chuỗi tự do do mã gọi tự đưa vào `event` hoặc trường log chỉ được lọc theo mẫu (bearer, query/mật khẩu trong URL, đường dẫn tuyệt đối). Không thể chứng minh sạch mọi bí mật; quy tắc là không đưa dữ liệu nhạy cảm vào lời gọi log. Chưa có kiểm tra tĩnh cho quy tắc này.
- Đầu ra không đi qua logging (crash in bởi interpreter, `print` trong task, banner khởi động của Celery) không bị lọc; banner của Celery đã kiểm tra thực tế là chỉ che mật khẩu broker (`**`).
- Worker Celery trong test chạy bằng pool `solo` trên một máy; chưa đo đường `prefork` nhiều tiến trình.
- Chưa chạy trên Linux runner CI (bước 5) và chưa kiểm tra `docker compose up` trên máy hoàn toàn sạch (image và volume của owner có sẵn trên máy này).

### Giới hạn và việc chưa kiểm chứng

- Chỉ chạy trên **một máy** (Windows 11, Docker Desktop). Chưa có kết quả CI trên Linux runner.
- `worker_smoke` và `latency_ms` là một lần đo, không phải số đo hiệu năng.
- Hai cảnh báo (`StarletteDeprecationWarning` về `httpx`, Pyright `venv .venv … not found`) đã được xử lý ở mục P1 bên dưới; không còn xuất hiện.
- Chưa kiểm tra `docker compose up` trên máy sạch hoàn toàn (volume và image luôn có sẵn từ các lần chạy trước trên máy này).
- Chưa viết hướng dẫn chạy từ máy sạch trong README gốc (SPEC yêu cầu ở bước 5).

## Flutter app shell và UI Preview (bước 4)

**Phiên bản:** Flutter 3.50.3 stable, Dart 3.14.3; Riverpod 3, go_router 18, `device_preview` 3.0.0 (đã vá, xem dưới), `intl`, `qr`. Cấu trúc theo tính năng: `lib/core` (theme, router, preview), `lib/shared` (StateView), `lib/features/shell`, `lib/features/preview` (chỉ debug), `lib/l10n` (en, vi). Không Firebase, không khóa/secret, không WebView; token màu và khoảng cách theo [DESIGN](../../../docs/DESIGN.md).

**Lệnh và URL đã dùng:** `scripts\preview.ps1` (hoặc `flutter run -d web-server --web-hostname 0.0.0.0 --web-port 8080` từ `frontend/`), mở `http://localhost:8080` trong Brave. Các lần kiểm chứng tự động dùng cổng 8099 (Hot Reload), bản build debug phục vụ tĩnh tại `127.0.0.1:8098` (ảnh) và bản release tại `127.0.0.1:8097`; các cổng chỉ nghe ở `127.0.0.1` và mọi tiến trình do phiên này khởi chạy đã được dừng.

**`device_preview` 3.0.0 và Flutter 3.50:** gói 3.0.0 không build được vì `PlatformDispatcher` có thêm `resetInternalState()` (upstream issue #306; bản sửa PR #301 chưa được merge ngày 16/12/2026). Đã đặt bản sao `lib/` cùng giấy phép MIT trong `frontend/third_party/device_preview` với đúng một dòng ủy quyền `host.resetInternalState()` như PR đó, ghi ở [PATCH.md](../../../frontend/third_party/device_preview/PATCH.md) kèm điều kiện gỡ. Không dùng fork của người lạ làm phụ thuộc lúc build. Bản 3.0.0 không còn thanh công cụ trong app (chỉ có panel DevTools), nên thanh công cụ trong app là mã của dự án, điều khiển `DevicePreview.maybeController`.

**Test Flutter:** `flutter analyze` không có vấn đề; `flutter test` 26 test đạt sau lần rà soát (20 test ở lần đầu: shell, hai ngôn ngữ và dự phòng ngôn ngữ, token sáng/tối, không tràn ở cỡ chữ 200% trên 4 kích thước màn hình, trang không tìm thấy, gallery, 4 trạng thái, probe, nút công cụ, semantics). Test không cần dịch vụ ngoài.

**Lỗi tìm ra khi kiểm chứng và đã sửa:**

| Lỗi | Phát hiện bằng | Cách sửa |
|---|---|---|
| Màn hình chủ tràn 752 px ở cỡ chữ 200% trên 320x568 (Column không cuộn) | test "lays out without overflow at 200% text" | `SingleChildScrollView` + `LayoutBuilder`; test chạy 4 kích thước |
| Gallery luôn hiện success dù chọn loading/empty/error (provider ở scope gốc không bị ghi đè trong `ProviderScope` lồng) | test các trạng thái loading/empty/error | provider `family` theo kịch bản, không dùng scope lồng |
| Nút bật thanh công cụ gộp semantics với cả trang (hộp 393x852; trình đọc màn hình đọc cả trang cùng nhãn) | thăm dò cây semantics trong Brave, rồi test hồi quy | `Semantics(container: true, excludeSemantics: true)`; thêm `container: true` cho tiêu đề và QR; bỏ `container` thì test fail ("Actual: 390.0") |
| Chọn cỡ chữ bằng thanh trượt báo "No Overlay widget found" (panel nằm trên Navigator) | ảnh chụp thật có chữ lỗi đỏ | thay bằng chip 80/100/130/160/200% và Auto; script chụp ảnh dừng nếu thấy chữ lỗi của Flutter |
| Nhãn nút cỡ chữ bị ngắt dòng ("Aut o") | ảnh chụp thật | dùng `ChoiceChip` trong `Wrap` |

### Hot Reload (T03)

Lệnh: `flutter run -d web-server --web-hostname localhost --web-port 8099` trong `frontend/`; Brave (Chromium 159.0.8154.59) điều khiển bằng `playwright-core`. Màn hình **State probe** có một bộ đếm trong `State` của widget và một bộ đếm Riverpod. Nguồn được sửa từ `'build A'` thành `'build B'` rồi gửi `r` vào `flutter run` (sau đó khôi phục nguồn, `git status` sạch). Đã chạy hai lần (một lần trước và một lần sau các sửa lỗi ở trên); kết quả trùng.

| Bước | Nhãn nguồn | Bộ đếm widget | Bộ đếm Riverpod |
|---|---|---|---|
| Mở màn hình | build A | 0 | 0 |
| Bấm 3 lần | build A | 3 | 3 |
| **Hot Reload (`r`)** sau khi sửa nguồn | **build B** | **3** | **3** |
| **Hot Restart (`R`)** | build B | **0** | **0** |
| Bấm 2 lần rồi **refresh trình duyệt** | build B | 2 → **0** | 2 → **0** |

Hot Reload áp dụng thay đổi nguồn và **giữ nguyên state**; Hot Restart và refresh trình duyệt xóa state. Dữ liệu thô: [`ui/hot-reload-result.json`](ui/hot-reload-result.json); ảnh `ui/hot-1-before-reload.png`, `hot-2-after-hot-reload.png`, `hot-3-after-hot-restart.png`. Giới hạn: kiểm chứng trên Brave, không phải Safari; `web-server` hỗ trợ debug giới hạn.

### Ảnh chụp (T05, T07)

Mọi ảnh chụp từ app **đang chạy** (bản debug) trong Brave bằng cách bấm thanh công cụ của app, dữ liệu synthetic ("SYNTHETIC-DEMO"), khung thiết bị do Device Preview vẽ. Metadata từng ảnh ở [`ui/metadata.json`](ui/metadata.json). Không ảnh nào chứa địa chỉ mạng riêng (bản build không truyền `ARTY_PREVIEW_LAN_URL`).

| Ảnh | Màn hình | Thiết bị | Hướng | Theme | Ngôn ngữ | Trạng thái |
|---|---|---|---|---|---|---|
| [`toolbar-open-iphone16-portrait-light-en-home.png`](ui/toolbar-open-iphone16-portrait-light-en-home.png) | home + preview toolbar | iPhone 16 (auto on wide window) | portrait | light | en | success |
| [`home-iphone16-portrait-light-en.png`](ui/home-iphone16-portrait-light-en.png) | home | iPhone 16 | portrait | light | en | success |
| [`home-iphone16-portrait-dark-vi.png`](ui/home-iphone16-portrait-dark-vi.png) | home | iPhone 16 | portrait | dark | vi | success |
| [`home-iphonese-portrait-dark-vi.png`](ui/home-iphonese-portrait-dark-vi.png) | home | iPhone SE (3rd gen) | portrait | dark | vi | success |
| [`home-iphonese-landscape-dark-vi.png`](ui/home-iphonese-landscape-dark-vi.png) | home | iPhone SE (3rd gen) | landscape | dark | vi | success |
| [`home-pixel10-portrait-light-en.png`](ui/home-pixel10-portrait-light-en.png) | home | Pixel 10 | portrait | light | en | success |
| [`home-ipadair11-portrait-light-en.png`](ui/home-ipadair11-portrait-light-en.png) | home | iPad Air 11" (M2) | portrait | light | en | success |
| [`home-ipadair11-landscape-light-en.png`](ui/home-ipadair11-landscape-light-en.png) | home | iPad Air 11" (M2) | landscape | light | en | success |
| [`gallery-iphone16-portrait-light-en.png`](ui/gallery-iphone16-portrait-light-en.png) | preview gallery (debug only) | iPhone 16 | portrait | light | en | success |
| [`state-loading-iphone16-portrait-light-en.png`](ui/state-loading-iphone16-portrait-light-en.png) | state scenario: loading | iPhone 16 | portrait | light | en | loading |
| [`state-empty-iphone16-portrait-light-en.png`](ui/state-empty-iphone16-portrait-light-en.png) | state scenario: empty | iPhone 16 | portrait | light | en | empty |
| [`state-error-iphone16-portrait-light-en.png`](ui/state-error-iphone16-portrait-light-en.png) | state scenario: error | iPhone 16 | portrait | light | en | error |
| [`state-success-iphone16-portrait-light-en.png`](ui/state-success-iphone16-portrait-light-en.png) | state scenario: success | iPhone 16 | portrait | light | en | success |
| [`state-loading-iphone16-portrait-dark-vi.png`](ui/state-loading-iphone16-portrait-dark-vi.png) | state scenario: loading | iPhone 16 | portrait | dark | vi | loading |
| [`state-empty-iphone16-portrait-dark-vi.png`](ui/state-empty-iphone16-portrait-dark-vi.png) | state scenario: empty | iPhone 16 | portrait | dark | vi | empty |
| [`state-error-iphone16-portrait-dark-vi.png`](ui/state-error-iphone16-portrait-dark-vi.png) | state scenario: error | iPhone 16 | portrait | dark | vi | error |
| [`state-success-iphone16-portrait-dark-vi.png`](ui/state-success-iphone16-portrait-dark-vi.png) | state scenario: success | iPhone 16 | portrait | dark | vi | success |
| [`notfound-iphone16-portrait-dark-vi.png`](ui/notfound-iphone16-portrait-dark-vi.png) | not found | iPhone 16 | portrait | dark | vi | error |
| [`home-iphone16-portrait-light-en-text200.png`](ui/home-iphone16-portrait-light-en-text200.png) | home at 200% text | iPhone 16 | portrait | light | en | success · 200% |

Ảnh bản release (không có khung thiết bị, thanh công cụ hay gallery): [`ui/release-home-desktop-1100x940.png`](ui/release-home-desktop-1100x940.png), [`ui/release-gallery-route-is-not-found.png`](ui/release-gallery-route-is-not-found.png).

### Mở trên iPhone (T04, owner xác nhận PASS ngày 16/12/2026)

1. Máy chạy Flutter và iPhone cùng Wi-Fi. Chạy `scripts\preview.ps1 -Lan`; script in `http://<IP-LAN>:8080` và mã QR trong terminal; gallery trong app hiển thị cùng URL/QR ở thẻ "Open on a phone".
2. Khi Windows hỏi quyền cho Flutter/Dart, chỉ chọn mạng **Private**. Script không đổi Firewall, không mở port trên router.
3. Quét QR bằng camera iPhone hoặc gõ URL vào Safari. Ghi ngày, kiểu máy, iOS và kết quả vào mục này. Nhấn `q` khi xong.

**Kết quả thực tế (16/12/2026, owner thử trên iPhone 17 Pro Max, Safari iOS 26.6.1; log do owner chép lại):**

| Quan sát | Số đo / kết quả |
|---|---|
| Mạng | iPhone kết nối được tới máy chạy preview: bộ theo dõi cổng 8080 ghi hàng chục kết nối từ iPhone. Ban đầu iPhone không vào được; chặn do Windows Firewall/loại mạng, xử lý ở phía owner, em không đổi cấu hình |
| Bản release (cổng 8081) | Mở được, hiện màn hình chủ ARTY (chữ, khẩu hiệu, thẻ ghi chú). Không có toolbar, gallery hay khung thiết bị, đúng thiết kế |
| Bản debug (cổng 8080), **lần mở đầu** | Trang nạp **1.459 file script** và `dart_sdk.js` 17,4 MB. Luồng JS bị treo khoảng 32 s; sau 45 s app Flutter vẫn chưa dựng. Không có lỗi JS hay script tải hỏng |
| Bản debug (cổng 8080), **lần mở thứ hai** (file đã nằm trong cache) | App Flutter hiện sau **3,9 s** |
| Cảnh báo debug | Một assert của Flutter debug (`box.dart: hasSize`, từ `didChangeViewFocus`) được in ra console khi app mở; app vẫn chạy bình thường. Chỉ có trong bản debug. **Đã tìm ra nguyên nhân và sửa ở Prompt 3** (nút toolbar có thể focus được dựng trước khi layout lúc engine web báo focus); xem [điều tra](ui/hasize-investigation.md). Chưa chạy lại trên Brave và Safari iOS |

Kết luận cho evidence: trên iPhone, **bản debug chạy được nhưng lần tải đầu chậm** (hơn 45 s, vì phải nạp hàng nghìn file qua Wi-Fi); các lần sau nhanh nhờ cache. Bản release mở nhanh nhưng không có công cụ xem trước. Cách làm đã thử và **không** phải nguyên nhân: tắt Device Preview trên màn hình hẹp (em đã thử rồi hoàn tác, không có tác dụng).

Giới hạn: em không điều khiển được Safari thật nên các số đo trên iPhone dựa vào log owner cung cấp, không phải lần chạy của em. Em chưa kiểm tra độ đọc được của QR bằng camera iPhone. Trình duyệt WebKit của Playwright trên Windows thiếu `AudioContext` nên không dùng thay Safari iOS được.

## Rà soát bằng skill `code-review` (sau bước 5)

**Skill thực sự đã gọi:** `mattpocock-skills:code-review` (mốc `f34afec`, 14 commit, 249 file) và `mattpocock-skills:tdd` (3 lát cắt đỏ → xanh). `mattpocock-skills:diagnosing-bugs` **không** được gọi vì không có lỗi nào cần điều tra nguyên nhân gốc: mọi finding đều xác định được bằng đọc mã hoặc chạy test. Skill `code-review` chạy hai sub-agent chỉ-đọc song song (trục Standards, trục Spec); hai báo cáo được giữ riêng, không gộp. Từng finding được kiểm chứng lại trên mã thực trước khi sửa.

Với `tdd`, các seam dùng là seam công khai đã có của dự án: router của app qua widget test (Seam A), ngôn ngữ nền tảng và chữ hiển thị (Seam B), toolbar trên Brave thật (Seam C). Skill yêu cầu xác nhận seam với owner trước khi viết test; phiên làm việc không hỏi lại được giữa chừng nên seam được nêu rõ ở báo cáo cho owner.

### Trục Spec

| # | Finding | Kết luận | Xử lý và kết quả |
|---|---|---|---|
| S1 | T05 nói "layout và app state cập nhật" nhưng chưa có bằng chứng state được giữ khi đổi toolbar | Đúng | Đo trên Brave: 12 lần đổi (3 thiết bị, hướng ngang/dọc, Light/Dark, cỡ chữ 200%/Auto, tiếng Việt/English), hai bộ đếm luôn 3/3: [`logs/t05-state-through-toolbar.json`](logs/t05-state-through-toolbar.json), ảnh `ui/t05-state-kept-after-toolbar-changes-vi.png`. Lần chạy đầu in `ALL KEPT: false` do điều kiện của script gộp cả bước `initial` (giá trị 0), không phải lỗi app; đã sửa điều kiện và chạy lại |
| S2 | Toolbar chưa bao giờ chạy với controller thật trong test tự động | Đúng | Giữ nguyên, ghi giới hạn: `DevicePreview` cần binding riêng nên widget test chỉ kiểm tra nhánh "không hoạt động". Toolbar được kiểm bằng script trên Brave (chưa nằm trong CI) |
| S3 | Báo cáo bằng chứng ghi `IN_PROGRESS` | Đúng | Đã sửa thành `IN_REVIEW` |
| S4 | `backend/README.md` ghi "No code or infrastructure has been provisioned" | Đúng | Đã sửa |
| S5 | `PATCH.md` trỏ `tool/check_release_build.py` | Đúng | Đã sửa thành `scripts/` (cả `preview_config.dart`) |
| S6, S7 | Quét release chỉ là quét chuỗi, chỉ web; Galaxy S25 và Tab S11 chưa chụp | Đúng, đã công khai | Không đổi |
| S8 | Hệ thống cách ly test lớn hơn phạm vi chữ của SPEC | Đúng | Giữ: đây là yêu cầu P0 của owner sau phát hiện mất dữ liệu; không thêm hành vi sản phẩm |

### Trục Standards

| # | Finding | Kết luận | Xử lý và kết quả |
|---|---|---|---|
| D1 | DESIGN §1 "no hard-coded UI copy in widgets": toolbar, gallery, probe và nút ở màn hình chủ toàn chữ Anh | Đúng (hard) | Lớp `PreviewStrings` en/vi trong `features/preview` (không dùng ARB vì getter ARB không bị tree-shake và sẽ lọt vào release). 5 test mới đỏ trước (5/5 fail), xanh sau. Ảnh chụp lại và toolbar đổi ngôn ngữ theo app |
| D3 | Toolbar dùng màu cố định thay vì token | Đúng | Dùng `colorScheme.primary/onPrimary` |
| D4 | Đường dẫn script sai trong chú thích và `PATCH.md` | Đúng | Đã sửa |
| D5 | `scripts/*.py` ngoài Ruff và CI | Đúng | 48 lỗi (40 E501, S101/S603/S607/S608 do công cụ dev). Format lại, ngắt dòng, `per-file-ignores` có lý do cho S-rules, thêm bước Ruff cho `scripts/` vào CI. Gỡ lỗi mã hóa Unicode của `check_release_build.py` trên Windows |
| D2 | Chưa đóng gói font Inter | Đúng, ADR-017 mới `Proposed` | Giữ, đã nêu ở giới hạn |
| D6 | Docker base image (`python:3.14-slim`, `postgres:18-alpine`, `redis:8-alpine`) chưa ghim digest | Đúng | Chưa sửa: ghim digest làm build lặp lại được nhưng cần quy trình cập nhật bản vá; để owner quyết định |
| M1 | Chuỗi `'/__preview/gallery'` lặp | Đúng | Dùng `kPreviewGalleryPath` |
| M2 | `/__preview/state/<tên lạ>` âm thầm hiện trạng thái success | Đúng | Test đỏ (`Found 0 widgets with text "Page not found"`), nay hiện trang "không tìm thấy"; xanh |
| M3 | Vòng lặp QR trùng ở `qr_view.dart` và `tool/lan_qr.dart` | Đúng nhưng nhỏ | Giữ: hai nơi có đầu ra khác nhau (Canvas và ký tự terminal), `tool/` là công cụ độc lập |
| M4 | `logging.py` 374 dòng nhiều trách nhiệm; bộ lọc đường dẫn chỉ biết một số thư mục gốc (`/srv`, `/mnt`, `/data`, `/etc` lọt qua); `/readyz` nêu tên phụ thuộc | Đúng, nhỏ | Giữ và ghi giới hạn: không có lời gọi log nào hiện đưa chuỗi tự do vào; `/readyz` theo đúng SPEC |

### Kiểm chứng sau sửa

| Việc | Kết quả |
|---|---|
| `flutter analyze` | không có vấn đề |
| `flutter test` | **26 passed** (trước 20; thêm 1 test route lạ và 5 test song ngữ) |
| Backend trong stack Linux tạm (`scripts/test_backend.py`) | Ruff, format, Pyright 0 lỗi; **94 passed**; worker-image ok |
| Ruff + format cho `scripts/` | sạch |
| Smoke stack Compose (project tạm) | 13/13 |
| Kiểm tra cách ly dev/test | 17/17, volume thật `arty_*` nguyên vẹn |
| Quét release (`check_release_build.py`) | 19/19 (9 không có ở release, 9 có ở debug, 1 đối chứng); thử thêm hai dấu hiệu tiếng Việt thì đối chứng debug báo lỗi vì dart2js ghi ký tự non-ASCII thành `\uXXXX`, nên đã gỡ (chữ Việt nằm cùng lớp `PreviewStrings` với chữ Anh, đã có dấu hiệu tiếng Anh) |
| Smoke bản release trên Brave | 7/7 |
| Hot Reload trên mã cuối | giữ state 3/3, Hot Restart và refresh về 0 (chạy lại) |
| Git index | 4 file báo modified có băm blob trùng HEAD; `git add` trên đúng 4 file chỉ làm mới thông tin stat (kích thước cũ 1089 byte do CRLF), không commit, `git status` sạch |

## Giới hạn và việc chỉ owner xác nhận được

- **T04**: PASS, owner xác nhận sau khi thử trên iPhone 17 Pro Max thật. **T07**: PASS, owner duyệt UI ngày 16/12/2026. SPEC-001 đã `DONE`.
- Kiểm chứng trên một máy Windows và runner Ubuntu của GitHub; chưa thử trên máy hoàn toàn mới. `latency_ms` của worker là một lần đo, không phải benchmark.
- Chỉ build web. APK và iOS chưa build ở CI (cần Android SDK, macOS runner; ngoài phạm vi đã làm). Font Inter chưa đóng gói, app dùng font mặc định của Flutter Web, khác với DESIGN (đề xuất, chưa chốt).
- `frontend/README.md` đã được cập nhật đúng hiện trạng theo cho phép của owner (trước đó còn ghi "No code generated yet").
- `device_preview` dùng bản vá cục bộ cho tới khi upstream phát hành bản build được trên Flutter 3.50.
- Nút bật thanh công cụ (48 px, chỉ ở bản debug) che một phần góc trên bên phải màn hình.

<a name="codex-runtime-20261216"></a>
## Kiểm tra worker sau nghiệm thu · Codex Astra

Ngày 16/12/2026 lúc 15:32 (UTC+7), checkout `main` tại `073f1b7`, Docker Linux x86_64, image local `arty-test-worker:local` (ID `d4f2c3febaa8`), UID 10001, CPython 3.14.11, MediaPipe 1.4.0. Đây là kiểm tra bổ sung sau T01–T07. Xem [nhật ký bàn giao](../../../docs/STATUS.md#codex-s001-runtime-20261216).

Codex tạo hai file gốc bên ngoài repo. Trên máy của owner, có thể tìm theo hai tên file dưới `%USERPROFILE%\.codex\visualizations\2026\12\13`. Dùng các bản sao trong checkout để chạy lại trên máy khác. SHA-256 của mỗi bản sao khớp với file gốc tại thời điểm chép, trước khi Git chuẩn hóa ký tự xuống dòng.

- [arty_worker_smoke.py](runtime-audit/arty_worker_smoke.py) chạy bằng Python trên host và kiểm tra image Docker đã có trên máy. Container dùng dữ liệu tổng hợp, tắt mạng, không gắn volume và tự xóa khi thoát.
- [arty_worker_before.json](runtime-audit/arty_worker_before.json) lưu kết quả trước khi sửa. Giữ nguyên file này. Ghi kết quả sau sửa vào file riêng kèm commit, ID image và exit code.

Từ thư mục gốc ARTY, kiểm tra đúng image rồi chạy bằng PowerShell.

```powershell
docker image inspect arty-test-worker:local --format '{{.Id}}'
uv run --no-project --python 3.14.11 python -B tests/evidence/SPEC-001/runtime-audit/arty_worker_smoke.py arty-test-worker:local
$LASTEXITCODE
```

| Hạng mục | Kết quả tại thời điểm kiểm tra |
|---|---|
| Chạy lại từ bản sao | Exit 1, JSON khớp kết quả gốc. 10 PASS, 1 FAIL, 1 INFO. Sau khi sửa, mong đợi exit 0 và mục `mediapipe` PASS. |
| 10 PASS | Python, ảnh OpenCV/NumPy/PyAV, SciPy, DTW bản C, 5 tổ hợp video và từ chối file giả. MP4/MOV với H.264 và HEVC, thêm MOV HEVC 10-bit. Kiểm tra mốc 0, 33, 84, 124, 170 ms và metadata xoay 90°. |
| 1 FAIL | Import thành công nhưng `mp.Image` lỗi khi nạp `libEGL.so.1`. Kiểm tra riêng bằng `ldd` cho thấy `libmediapipe.so` thiếu cả `libGLESv2.so.2`. Thêm `libegl1` và `libgles2` vào container tạm đã giúp tạo và đọc lại ảnh. Image gốc vẫn cần sửa rồi chạy lại. |
| 1 INFO | `sounddevice` thiếu PortAudio. ARTY chưa dùng thu phát âm thanh. Hai lệnh `ffmpeg` và `ffprobe` cũng chưa có trong image, các bài video dùng PyAV. |

Chưa kiểm tra inference bằng model, clip camera thật, HDR hay hiển thị xoay trên thiết bị. Kiểm tra Android riêng cho thấy máy có Platform 37.0, thiếu Platform 36 và NDK 28.2.13676358 mà Flutter SDK tham chiếu. Chưa build APK hoặc iOS. Trên bản sao tạm của frontend, phân tích mã sạch và 26 test đạt. Không có thay đổi UI.

## Khắc phục MediaPipe và củng cố runtime sau nghiệm thu · Claude Code

Ngày 16/12/2026, Claude Code nhận lại checkout từ Codex Astra tại `073f1b7`. Kết quả dưới đây do Claude chạy lại trên máy owner (Windows 11, Docker Desktop Linux x86_64, CPython 3.14.11, uv 0.13.15); không dùng số của Codex thay cho số tự đo. SPEC-001 vẫn `DONE`, T01–T07 PASS, UI `APPROVED`. Không bắt đầu SPEC-002.

### Nguyên nhân gốc

`libmediapipe.so` (MediaPipe 1.4.0) liên kết `libEGL.so.1` và `libGLESv2.so.2`. `python:3.14.11-slim` không có hai thư viện này. `import mediapipe` vẫn thành công và lỗi chỉ xuất hiện ở lần `mp.Image(...)` đầu tiên (`OSError: libEGL.so.1`). Cổng cũ `check_video_libs` chỉ import nên báo OK: đây là dương tính giả, không phải lỗi dữ liệu.

### Sửa

| Việc | Chi tiết |
|---|---|
| Image | Stage mới `runtime-video` cài `libegl1` và `libgles2` (`--no-install-recommends`, xóa `/var/lib/apt/lists` trong cùng layer). Chỉ `worker` và `dev` dùng; `api` vẫn `FROM runtime`, không có thư viện video. |
| Cổng chức năng | `python -m app.tools.check_video_libs` in một dòng JSON `{python, versions, ok, checks, summary}` và thoát 1 nếu có kiểm tra bắt buộc FAIL. 20 kiểm tra: 18 bắt buộc, 2 tùy chọn (INFO). Dữ liệu tổng hợp, không mạng, không model, không GPU. |
| Ghim Python | `backend/.python-version` và `ARG PYTHON_VERSION` đều `3.14.11`; `requires-python` giữ `>=3.14,<3.15`. `app.tools.check_python_version` thoát 1 khi sai phiên bản; CI đặt `UV_PYTHON=3.14.11`. `uv.lock` **không đổi** (`uv sync --locked` đạt). |
| CI | Kiểm tra interpreter trên host (hai nơi), kiểm tra interpreter trong image api và worker, `verify_image_lock.py` và `audit_native_libs.py --fail-on-missing` cho hai image. |

Gate bắt buộc kiểm tra: `mp.Image` (không inference), OpenCV (đổi màu, resize, PNG, JPEG, đúng một gói cung cấp `cv2`), PyAV (vòng khung hình `ndarray`; MP4/MOV với H.264 và HEVC; HEVC 10-bit; VFR; metadata xoay 90°; file hỏng bị từ chối; mốc `[0,33,84,124,170]` ms; số stream và kích thước container), NumPy, SciPy, DTAIDistance (`distance_fast`, `warping_path_fast`, `dtw_ndim`; đường gióng `[[0,0],[1,1],[1,2],[2,3],[3,4]]`).

### Đỏ → xanh

Nhật ký thật: [`runtime-audit/tdd-red-green.txt`](runtime-audit/tdd-red-green.txt).

| Bước | Kết quả |
|---|---|
| Đỏ 1: test chức năng trên công cụ cũ | 5 test lỗi `KeyError: 'checks'` (cổng cũ không có cấu trúc). |
| Đỏ 2: cổng mới, image chưa sửa | 17 PASS, **1 FAIL** (`mediapipe_image`: `OSError: libEGL.so.1`), 2 INFO. Exit 1. |
| Xanh: sau khi thêm `libegl1`, `libgles2` | 18 PASS, 0 FAIL, 2 INFO. Exit 0. 23 test cùng nhóm đạt trong image dev. |

Các test đường lỗi chạy trên mọi host (không cần thư viện video): hai gói cung cấp `cv2`, thiếu thư viện bắt buộc, "import được nhưng gọi native lỗi", Python khác bản ghim, thiếu `ffmpeg` và PortAudio chỉ là INFO. Hai lần làm hỏng có chủ đích (kiểm tra gói `cv2` luôn đạt; lỗi bắt buộc bị đổi thành INFO) khiến 2 và 8 test đỏ, rồi hoàn nguyên và `diff` byte-for-byte. Một lần làm sai pin trong `ci.yml` cũng bị test pin bắt.

### Smoke độc lập của Codex, trước và sau

| | Trước (`arty_worker_before.json`) | Sau ([`arty_worker_after.json`](runtime-audit/arty_worker_after.json)) |
|---|---|---|
| Image | `d4f2c3febaa8` | `sha256:7747455496…` (build lại từ working copy) |
| Kết quả | 10 PASS, 1 FAIL (`mediapipe`), 1 INFO | **11 PASS, 0 FAIL, 1 INFO**, exit 0 |
| UID / Python | 10001 / 3.14.11 | 10001 / 3.14.11 |
| `ffmpeg`, `ffprobe` | không có | không có |

Script gốc không bị sửa; file "trước" giữ nguyên.

### Kiểm tra thư viện native bằng `ldd`

Chạy `ldd` trên mọi file ELF trong `/opt/venv`, bên trong container tạm, bằng UID của chính image (`scripts/audit_native_libs.py`). Đây là kiểm tra **tĩnh**: sạch `ldd` không chứng minh runtime đầy đủ (xem các giới hạn dưới).

| Image | ELF | Thiếu trước | Thiếu sau | Dung lượng trước → sau |
|---|---|---|---|---|
| api | 33 | không | không | 312 MB → 311 MB |
| worker (UID 10001) | 265 | `libEGL.so.1`, `libGLESv2.so.2` (chỉ trong `libmediapipe.so`) | không | 1231 MB → 1511 MB (+≈280 MB) |
| dev (UID 0) | 266 | cùng hai thư viện | không | 1632 MB → 1913 MB (+≈281 MB) |

Image dev "trước" là `arty-check:latest` và "sau" là `arty-test-check:local`: cùng target, khác tag. Các JSON: `native-before-*.json`, `native-after-*.json`.

### Image khớp `uv.lock`

`scripts/verify_image_lock.py` so gói đã cài với `uv export --locked` của nhóm tương ứng (đánh giá marker thủ công vì `uv export` không có `--python-platform`).

| Image | Trước (image cũ) | Sau khi build lại (`docker compose build`) |
|---|---|---|
| api | thừa `certifi==2026.11.20`, `httpcore==1.0.9`, `httpx==0.29.0` (ID `6c9adbbd4dd8`) | 39/39 khớp (`88493c7fe80c`) |
| worker | thừa `httpcore==1.0.9`, `httpx==0.29.0` (ID `59d1074d51bc`) | 59/59 khớp (`bc4d18ea4799`) |
| dev | không đo trước | 71/71 khớp (`b720eba24d49`) |

Image cũ có gói không còn trong lock (nguyên nhân chưa điều tra, vì build lại đã loại bỏ). Không ghim digest ảnh gốc (chờ quyết định của owner).

### Ma trận Python (đính chính 16/12/2026)

Nguồn: [`python-compat/`](python-compat/), giữ nguyên log gốc.

| Mức | 3.12.16 | 3.14.11 |
|---|---|---|
| Phân giải (vòng 2, có loại `opencv-contrib-python`, 73 gói) | Có | Có |
| Cài đặt | Có | Có |
| Import smoke (`cv2`, `av`, `numpy`, `scipy`, `dtaidistance`, `mediapipe`, `PoseLandmarker`) | Có | Có |
| Chạy native (`mp.Image`, …) | **Chưa** | Có (sau sửa) |
| Chạy chức năng video (cổng 18 mục) | **Chưa** | Có |
| Test backend đầy đủ trong Compose | **Chưa** | Có |
| Inference, benchmark | **Chưa** | **Chưa** (thuộc S003) |

Vòng 1 (cài tự do) trên cả hai phiên bản: hai gói cung cấp `cv2` và `ImportError libxcb.so.1`. Câu "3.12 chưa được thử" ở bản bàn giao trước là **sai**; đã sửa trong ARCHITECTURE, SPEC-001 và mục Bàn giao.

### FFmpeg, ffprobe, PortAudio, OpenCV

- **`ffmpeg`/`ffprobe` không cài.** PyAV đóng gói thư viện FFmpeg và đã đủ cho các bài trên (mở container, đọc stream, mốc thời gian, xoay, từ chối file hỏng). ARCHITECTURE (luồng upload) nói worker dùng FFprobe; việc này thuộc S008. Một lệnh CLI chỉ cần nếu muốn cô lập tiến trình và giới hạn CPU/RAM/thời gian cho file không tin cậy. Quyết định để S008; cổng ghi INFO.
- **PortAudio không cài.** `sounddevice~=0.5` chỉ do MediaPipe kéo vào cho tác vụ âm thanh (`audio_record.py`); import `mediapipe` và `mediapipe.tasks.python.vision` không nạp nó. ARTY chưa dùng thu âm. Ghi INFO, không làm hỏng worker.
- **OpenCV:** `mediapipe` vẫn khai `opencv-contrib-python`. Dự án loại gói đó bằng `[tool.uv] exclude-dependencies` và dùng `opencv-python-headless` (0 dòng `contrib` trong `uv.lock`). Cổng fail nếu số gói cung cấp `cv2` khác 1.

### Rà soát `code-review` (mốc `0975484`, ba commit)

Hai sub-agent chỉ-đọc (Standards, Spec). Em tự đọc mã để xác minh từng phát hiện trước khi sửa.

| Phát hiện | Mức | Xử lý |
|---|---|---|
| `audit_native_libs.py` thoát 0 khi không quét được file ELF nào (sai `--venv`, image rỗng): dương tính giả | Medium | **Đã sửa** (thoát 1 khi `elf_files == 0`); chạy thật với `--venv /nonexistent` ra exit 1. |
| CI phụ thuộc `tests/evidence/.../arty_worker_smoke.py` | Medium | **Đã sửa**: bỏ bước đó. Cổng `worker-libs` trong `test_backend.py` đã kiểm tra image worker; smoke của Codex vẫn chạy thủ công và lưu kết quả. |
| CI không kiểm tra phiên bản Python trong image api và worker | Medium | **Đã sửa**: thêm bước chạy `check_python_version --expect` trong hai image. |
| Gate PyAV chưa kiểm tra metadata container | Low | **Đã sửa**: kiểm tra số stream video và kích thước từ `codec_context`. |
| Pin `3.14.11` lặp lại (test, `ci.yml`) | Low | **Đã sửa một phần**: `test_video_deps` đọc `.python-version`; thêm test `ci.yml` khớp pin (đã thử làm sai pin, test đỏ). |
| Hằng số `40` lặp, `status` là `str` | Low | **Đã sửa** (`FRAME_LEVEL_STEP`, `FRAME_SIZE`, `Literal`). |
| Comment cũ trong `compose.test.yaml` ("import") | Low | **Đã sửa**. |
| `flutter pub get --enforce-lockfile` trong CI bị coi là ngoài phạm vi | Info | **Giữ**: bản giao việc của owner yêu cầu rõ lệnh này; ghi trong nhật ký. |
| Thông điệp lỗi gốc nằm trong JSON của gate | Low | **Giữ, có ghi chú trong mã**: gate chạy trên dữ liệu tổng hợp trong image, đường dẫn là của container. |
| Bộ chuyển marker của `verify_image_lock.py` chỉ hỗ trợ `==` và `!=` | Info | Giữ: marker lạ làm script dừng và báo lỗi, không im lặng. |
| Hai script lặp đoạn `docker image inspect`/`docker run`; `video_checks.py` dài 330 dòng; tên `TICKS_MS` | Low | Không sửa (không ảnh hưởng đúng/sai); để cho lần bàn giao sau nếu owner muốn. |
| `scripts/*.py` ngoài `include` của Pyright | Info | Có sẵn từ trước; Ruff vẫn kiểm tra các script này. |
| Chưa khẳng định UID trong gate | Low | Không sửa: audit ghi UID; worker chạy `USER arty` (10001). |

### Chạy lại cổng chất lượng

| Lệnh | Kết quả |
|---|---|
| `scripts/test_backend.py` (stack tạm Linux) | **125 passed, 1 skipped** (bỏ qua: test khớp pin với `ci.yml`, chỉ chạy trên host); Ruff, format và Pyright strict sạch; `worker-libs` 18 PASS, 0 FAIL, 2 INFO. Trước đợt này: 94 test. |
| `scripts/smoke_backend_stack.py` | 13/13 |
| `scripts/verify_test_isolation.py` | 17/17; `arty_db-data` và `arty_redis-data` giữ nguyên tên và thời điểm tạo |
| Host: Ruff, format, Pyright strict | sạch; `pytest -m "not integration"`: 101 passed, 5 skipped (5 test cần extra `worker`, chạy trong image) |
| Flutter | `pub get --enforce-lockfile` đạt, `flutter analyze` sạch, `flutter test` 26 passed |

### Android (debug)

Cài thêm Android SDK Platform 36 và NDK 28.2.13676358 (r28c) theo yêu cầu của Flutter SDK; giữ Platform 37.0 và Java, Gradle 9.5.0, AGP 9.3.1, Kotlin 2.4.20, `applicationId` `app.arty.arty`. `flutter doctor -v`: toolchain Android đạt, thiếu Chrome và Visual Studio C++ (ngoài phạm vi).

| Hạng mục | Kết quả |
|---|---|
| `flutter build apk --debug` | Đạt (Gradle 459 s). `build/app/outputs/flutter-apk/app-debug.apk` = 161.060.318 byte, SHA-1 `5f56ff35…`. **Không commit** APK và thư mục `build`. |
| Emulator `Medium_Phone_API_37.0` (Android 17, x86_64, WHPX) | Cài APK và mở app: `MainActivity` có focus, 0 `FATAL EXCEPTION`. Ảnh: [`android-emulator-home.png`](runtime-audit/android-emulator-home.png). Đã gỡ app và dừng emulator do chính em khởi chạy. |
| Chưa làm | Khóa ký release, build iOS (cần macOS), chạy trên máy Android thật. |

### Đánh giá SPEC-002

Chỉ đánh giá, không thêm dependency hay mã: [`runtime-audit/spec-002-readiness.md`](runtime-audit/spec-002-readiness.md).

### Giới hạn đã biết

Chưa kiểm chứng: inference bằng model (S003), độ chính xác AI, camera thật, video thật từ iPhone, HDR, hiệu năng và đồng thời, iOS native. Cổng chức năng dùng clip tổng hợp 96×64, 5 khung hình. Nhiều image tạm của các lần test trước (`arty-smoke-*`, `arty-isosim-*`, `arty-repro-*`, `arty-check`) vẫn còn trên máy owner; em không xóa.

## Sửa lỗi Codex phát hiện và kiểm chứng cuối (Prompt 3) · Claude Code

Báo cáo đầy đủ, kèm bản sao launcher PostgreSQL MCP (đã khử thông tin riêng), test và kết quả chạy: [tooling/README.md](tooling/README.md).
Tóm tắt: launcher PostgreSQL MCP không còn xoá container đang chạy và cách ly theo dự án (32 test đơn vị, 15 test tích hợp, 9 kiểm tra e2e trên đăng ký thật);
cổng video kiểm tra `major_brand` và codec thay vì chỉ tên demuxer (dương tính giả đã tái hiện rồi sửa); `scripts/verify_image_source.py` bắt image dựng từ mã cũ,
image api, migrate, worker và dev đã dựng lại và khớp mã nguồn; kiểm tra UID worker; `audit_native_libs.py` không còn coi lỗi `ldd` là sạch;
Context7 gọi thật (có giới hạn về khớp phiên bản); quy tắc quyền Playwright được vá cho dạng gọi có cờ phiên; cảnh báo `hasSize` đã tìm ra nguyên nhân và sửa
([ui/hasize-investigation.md](ui/hasize-investigation.md)). Hồi quy: Linux 174 passed/1 skipped, host 138 passed/9 skipped, smoke 13/13, cô lập 17/17, Flutter 27/27, release sạch preview.

## Bàn giao

- **Phiên bản Python: CPython 3.14.11** (owner chốt 16/12/2026; `.python-version` và Dockerfile đều ghi `3.14.11`; `pyproject.toml` khóa `>=3.14,<3.15`). **Đã bỏ 3.12** theo quyết định của owner. **Đính chính 16/12/2026:** một câu trước đó của em ghi 3.12 "chưa được thử" là **sai**. 3.12.16 đã được phân giải, cài và import thử ở vòng 1 và 2 trong `python-compat/` (cùng 3.14.11). Điều đúng là chưa có kết quả chạy native, chạy chức năng video, test đầy đủ, inference hay benchmark trên 3.12. Lý do trong ARCHITECTURE: 3.12 chỉ còn bản vá bảo mật, 3.14 nằm trong dải MediaPipe công bố.
- Bước 1–5 đã làm. T01–T07 đều PASS (T01, T04, T05, T06 có giới hạn ghi ở trên). Owner xác nhận T04 và T07 ngày 16/12/2026.
- Sau bước 5, owner yêu cầu rà soát thêm; kết quả ở mục "Rà soát bằng skill `code-review`". Cổng chất lượng đã chạy lại sau các sửa.
- SPEC-001 chuyển sang `IN_REVIEW`, sau đó `DONE` khi owner xác nhận T04 và T07 PASS (16/12/2026); trạng thái UI `APPROVED`. Chưa bắt đầu SPEC-002 (chờ owner cho phép).
- Bước kế tiếp: owner cho phép bắt đầu SPEC-002. Việc tồn đọng đã ghi ở mục giới hạn và rà soát (digest ảnh Docker, font Inter chờ ADR-017, vùng che đường dẫn trong log, test toolbar với controller thật, bản debug iPhone tải đầu chậm).
- Phiên làm việc đầu tiên có hai phiên Claude Code cùng sửa một checkout trong khoảng 01:53–02:10. Phiên thứ hai (PID 16108) đã được dừng theo chỉ đạo của owner. Các file nó tạo đã được rà soát, sửa và kiểm chứng như trên.

## Bản vá cuối cho lỗi Codex phát hiện ở Prompt 3 (Prompt 3.1) · Claude Code

Báo cáo: [tooling/README.md](tooling/README.md#prompt-31-bản-vá-sửa-lỗi-cuối-claude-code-16122026). Tóm tắt: launcher PostgreSQL MCP chạy PowerShell
con không kế thừa `PSModulePath` và phân loại lỗi; xác minh lại danh tính endpoint (gồm user, Compose project và service) mỗi lần khởi động; đăng ký
có hoàn tác (104 test, 9/9 MCP thật); mỗi image mang nhãn `io.arty.image-target` và `verify_image_source.py` từ chối đích sai (ma trận
[runtime-audit/target_matrix_p31.txt](runtime-audit/target_matrix_p31.txt)); quy trình đăng ký trong `dev-workflow.md` đã chạy thật trên dự án synthetic.
Quyền Playwright vẫn LIMITED; kết quả Brave do Codex Astra đo ([ui/hasize-investigation.md](ui/hasize-investigation.md)); Safari iOS chưa chạy lại.

