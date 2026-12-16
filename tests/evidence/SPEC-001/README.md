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

**Chưa kiểm chứng (NOT RUN) và giới hạn:**
- Dòng lỗi riêng của Celery khi tác vụ thất bại (`Task ... raised unexpected: <repr của exception>`) có khả năng chứa chuỗi hiển thị của exception trong chính câu thông báo, không đi qua `formatException`. Chưa đo vì S001 chưa có tác vụ nào có thể ném lỗi; cần kiểm tra khi S009 thêm tác vụ thật.
- Mã gọi tự đưa `str(exc)` vào trường log hoặc vào câu `event` vẫn lọt qua; quy tắc này chưa có kiểm tra tĩnh.
- Log của uvicorn (access log) không thuộc phạm vi lần sửa này.

### Giới hạn và việc chưa kiểm chứng

- Chỉ chạy trên **một máy** (Windows 11, Docker Desktop). Chưa có kết quả CI trên Linux runner.
- `worker_smoke` và `latency_ms` là một lần đo, không phải số đo hiệu năng.
- Cảnh báo còn lại: `StarletteDeprecationWarning` về `httpx` (từ thư viện, khuyến nghị `httpx2`); Pyright in dòng `venv .venv subdirectory not found in venv path /app` trong container (không ảnh hưởng kết quả `0 errors`).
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
