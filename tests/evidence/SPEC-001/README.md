# SPEC-001 · Foundation

| Mục | Nội dung |
|---|---|
| Ngày, giờ và múi giờ | 16/12/2026, khoảng 01:53–02:40 (giờ máy owner, UTC+7) |
| Phiên bản được kiểm tra | Nhánh `main`, commit `9d76e36` (mã backend ở `2f05ae4`, `.gitattributes` ở `9d76e36`); sửa lỗi log ở `597850c` (xem mục riêng). Chạy trên working copy sạch, không có thay đổi chưa commit ngoài thư mục `tests/evidence/` này. |
| Phạm vi | Hạ tầng S001 (enabler, không tính vào 50+6). **Đã làm: bước 1–3** (công cụ, khởi tạo local, backend). **Chưa làm: bước 4** (app shell Flutter, UI Preview) **và bước 5** (CI, release smoke, ảnh, duyệt UI). |
| Môi trường | Windows 11 Pro 10.0.26300, AMD Ryzen 5 5500U, RAM 15,3 GB. uv 0.13.15, Docker Engine 29.10.2 (`linux/amd64`) + Compose 5.8.1. Kiểm tra backend trong container `python:3.14-slim` (Debian 13, CPython 3.14.11). Flutter 3.50.3 / Dart 3.14.3 đã có trên host nhưng chưa dùng trong phiên này. |
| Dữ liệu và dịch vụ | Dữ liệu tổng hợp. Fake adapter cho Gemini và phiên ARTY. PostgreSQL 18 và Redis 8 chạy local trong Compose. Không secret, không dịch vụ trả phí, không Firebase, không Rust. |
| Trạng thái SPEC | `IN_PROGRESS` (xem [STATUS](../../../docs/STATUS.md#s001)) |

## Kết quả từng tiêu chí

| ID | Lệnh hoặc bước thao tác và thư mục chạy | Mong đợi | Thực tế | Kết quả | Bằng chứng hoặc lý do |
|---|---|---|---|---|---|
| S001-T01 | Phần backend: `docker compose --profile check run --build --rm check` (gốc repo) | API, worker, DB chạy; Pyright strict, Ruff, pytest đạt; tra lỗi bằng request ID; app shell chạy; CI đạt | Phần backend đạt (xem mục "Backend"). Chưa có app shell. Chưa có CI. | NOT RUN | Chỉ một phần T01 đã được kiểm chứng. T01 chưa thể PASS khi thiếu app shell và CI. |
| S001-T02 | — | CI chạy với fake adapters, không gọi dịch vụ trả phí, không secret | Chưa có `.github/workflows/`. Ở local, test đơn vị chặn mạng bằng fixture `no_network` và đạt. | NOT RUN | Cần workflow CI (bước 5). |
| S001-T03 | — | `web-server` + Brave, Hot Reload | Chưa tạo app Flutter | NOT RUN | Bước 4 |
| S001-T04 | — | Mở qua LAN từ iPhone, URL và QR | Chưa tạo app Flutter | NOT RUN | Bước 4. Cần iPhone thật cùng Wi-Fi. |
| S001-T05 | — | Đổi preset, theme, locale, cỡ chữ | Chưa tạo app Flutter | NOT RUN | Bước 4 |
| S001-T06 | — | Release không có toolbar, gallery, mock routes | Chưa tạo app Flutter | NOT RUN | Bước 4–5 |
| S001-T07 | — | Screenshot thật và owner duyệt UI | Chưa có UI | NOT RUN | Bước 4–5, cần owner |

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
- **Chọn 3.14** theo ưu tiên của SPEC vì API, Celery và thư viện video chạy được cùng nhau. `.python-version` = `3.14`, `requires-python = ">=3.14,<3.15"`, `uv.lock` ở `backend/`.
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

## Giao diện

| Mục | Nội dung |
|---|---|
| Trạng thái UI | NOT STARTED |

## Bàn giao

- Bước 1–3 (công cụ, khởi tạo local, backend) có bằng chứng ở trên. Bước 4 (app shell Flutter, UI Preview) và bước 5 (CI, release smoke, ảnh, README chạy từ máy sạch) **chưa làm**. T01–T07 chưa có ID nào PASS.
- Bước kế tiếp: tạo `frontend/` bằng Flutter 3.50.3 (xác nhận Hot Reload trên web-server), `device_preview` với `enabled: kDebugMode`, gallery debug, helper URL LAN và QR; sau đó `.github/workflows/` và README.
- Phiên làm việc này có hai phiên Claude Code cùng sửa một checkout trong khoảng 01:53–02:10. Phiên thứ hai (PID 16108) đã được dừng theo chỉ đạo của owner. Các file nó tạo đã được rà soát, sửa và kiểm chứng như trên.
