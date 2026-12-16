# Context7: kiểm chứng chức năng (Prompt 3, 2026-12-16)

Phạm vi: gọi thật `resolve-library-id` và `query-docs` của MCP `plugin:context7:context7` trong phiên Claude Code.
Phiên đã đăng nhập sẵn nên không chạy lại OAuth và không đặt lại token. Truy vấn chỉ nêu khái niệm API công khai,
không gửi mã, đường dẫn, dữ liệu hay thông tin dự án. Phiên bản "dự án" lấy từ `backend/uv.lock`,
`frontend/pubspec.lock` và `docs/ARCHITECTURE.md`.

Cột "Phiên bản phục vụ" ghi đúng điều Context7 báo lại. Khi nó không có đúng phiên bản, nó trả bản gần nhất hoặc bản hiện hành,
nên PASS ở cột kết quả chỉ nghĩa là "tra được tài liệu đúng chủ đề", không nghĩa là "khớp bản đã khóa".

| Thư viện | Phiên bản dự án | Context7 ID đã dùng | Tài liệu | Phiên bản phục vụ | Kết quả |
|---|---|---|---|---|---|
| FastAPI | 0.168.1 | `/websites/fastapi_tiangolo` | lifespan | không có 0.168.1, phục vụ bản hiện hành | PASS (LIMITED về phiên bản) |
| SQLAlchemy | 2.1.10 | `/sqlalchemy/sqlalchemy` | async engine/session | `rel_2_1_6` (cùng nhánh 2.1) | PASS (gần đúng) |
| Pydantic | 2.14.4 | `/pydantic/pydantic` | field_validator | nguồn `v2.14.1` (cùng nhánh 2.14) | PASS (gần đúng) |
| Alembic | 1.20.1 | `/websites/alembic_sqlalchemy_en` | autogenerate/upgrade | không có 1.20.1, bản hiện hành | PASS (LIMITED về phiên bản) |
| Celery | 5.7.0 | `/celery/celery` | autoretry, backoff, acks_late | nguồn `v5.7.0` | PASS (khớp đúng) |
| Redis | 8.2.1 | `/redis/docs` | maxmemory-policy, AOF | không có 8.2, bản hiện hành | PASS (LIMITED về phiên bản) |
| PostgreSQL | 18.7 | `/websites/postgresql` | pg_hba trust | nguồn `docs/18` | PASS (khớp nhánh 18) |
| PyAV | 19.1.0 | `/pyav-org/pyav` | container.metadata, codec_context | không có 19.1.0, bản hiện hành | PASS (LIMITED về phiên bản) |
| MediaPipe | 1.4.0 | `/websites/developers_google_edge_mediapipe` | PoseLandmarker, mp.Image | không có 1.4.0, bản hiện hành | PASS (LIMITED về phiên bản) |
| OpenCV (opencv-python-headless) | 5.1.0.95 | `/opencv/opencv-python` | các gói loại trừ nhau | không có 5.1.0, bản hiện hành | PASS (LIMITED về phiên bản) |
| DTAIDistance | 2.5.1 | `/wannesm/dtaidistance` | distance_fast, warping_path | không có 2.5.1, bản hiện hành | PASS (LIMITED về phiên bản) |
| Flutter | 3.50.3 | `/flutter/website` | LayoutBuilder, MediaQuery | không có 3.50.3, bản hiện hành | PASS (LIMITED về phiên bản) |
| Dart | 3.14.3 | `/websites/dart_dev` | sealed + switch | không có 3.14.3, bản hiện hành | PASS (LIMITED về phiên bản) |
| flutter_riverpod | 3.5.0 | `/websites/pub_dev_flutter_riverpod` | Notifier, ConsumerWidget | tài liệu 3.4.3 | PASS (gần đúng) |
| go_router | 18.2.1 | `/websites/pub_dev_packages_go_router` | GoRouter, MaterialApp.router | không có 18.2.1, bản hiện hành | PASS (LIMITED về phiên bản) |

## Phát hiện cần ghi nhận

- Truy vấn MediaPipe đầu tiên dùng ID `/google-ai-edge/mediapipe` và trúng README của MediaSequence, không liên quan
  PoseLandmarker. Truy vấn lại bằng `/websites/developers_google_edge_mediapipe` trả đúng chủ đề. Khi chọn ID, kiểm tra nội dung trả về, không chỉ điểm benchmark.
- Hầu hết thư viện không có chỉ mục theo đúng phiên bản đã khóa (đa số là phiên bản rất mới). Trước khi viết mã dựa vào chi tiết API,
  đối chiếu lại với mã nguồn đã cài trong `uv.lock`/`pubspec.lock`. Context7 là nguồn tham khảo, không phải nguồn sự thật về phiên bản.
- Hai tài liệu tra được có ý nghĩa với quyết định đang có:
  - PostgreSQL 18 mô tả `trust` cho 127.0.0.1 là cấu hình mặc định khi cài. Đây là lý do bộ kiểm tra endpoint của launcher PostgreSQL MCP
    phải kết nối qua IP không phải loopback mới thử được mật khẩu.
  - opencv-python tài liệu hóa rằng các gói `opencv-python`, `-headless`, `-contrib` dùng chung namespace `cv2` và không được cài chung.
    Khớp với kiểm tra `opencv_single_provider` của cổng video.

Trạng thái: PASS cho chức năng Context7 (đã đăng nhập, resolve và query đều trả dữ liệu). Khớp đúng phiên bản chỉ có Celery và PostgreSQL 18.
