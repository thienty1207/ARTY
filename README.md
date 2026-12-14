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
| Nhận và bàn giao công việc | [Hướng dẫn cho AI](START-HERE.md) · [AGENTS](AGENTS.md) · [STATUS](docs/STATUS.md) |
| Xác định phạm vi và phụ thuộc | [PRD](docs/PRD.md) · [26 SPEC](docs/specs/INDEX.md) |
| Hiểu hệ thống và quy ước triển khai | [ARCHITECTURE](docs/ARCHITECTURE.md) · [DECISIONS](docs/DECISIONS.md) · [CONVENTIONS](docs/CONVENTIONS.md) |
| Duyệt thiết kế | [DESIGN](docs/DESIGN.md) · [UI-REVIEW](docs/UI-REVIEW.md) |
| Tra cứu theo thư mục | [Frontend](frontend/README.md) · [Backend](backend/README.md) · [Tests](tests/README.md) · [Mẫu nghiệm thu](tests/EVIDENCE-TEMPLATE.md) |

## UI Preview (được thiết lập trong SPEC-001)
Mục tiêu là xem app Flutter trên Brave bằng Flutter Web, đổi nhanh preset thiết bị iPhone/Android/tablet, xoay màn hình, Light/Dark, tiếng Anh/Việt và cỡ chữ. Preview có màn hình mẫu cho các trạng thái loading, empty, error và success, dùng dữ liệu synthetic.

Sau khi SPEC-001 tạo Flutter app, chạy từ thư mục app:

```powershell
flutter run -d web-server --web-hostname 0.0.0.0 --web-port 8080
```

Mở URL localhost do Flutter in ra trong Brave. Trên iPhone cùng Wi-Fi, mở `http://<IP-LAN-của-máy-chạy-Flutter>:8080` hoặc quét QR của preview helper. Nếu không truy cập được, cho phép Flutter qua Windows Firewall trên mạng Private. Tắt server khi không review. Không dùng port này như server production.

Web Hot Reload cần Flutter 3.35 trở lên. Flutter `web-server` hỗ trợ debug giới hạn, vì vậy SPEC-001 phải kiểm chứng Hot Reload trực tiếp trên Brave và ghi phiên bản SDK đã chốt. Device Preview là mô phỏng layout, safe area, platform, orientation, brightness, locale và text scale. Nó không mô phỏng camera, hiệu năng, decoder hay hành vi native. Mở trên iPhone qua LAN là bản web chạy trong browser. Kiểm thử native vẫn cần thiết bị thật.

Thanh preview chỉ xuất hiện trong debug. Release production phải không có Device Preview, screen gallery hoặc preview controls. Mỗi SPEC làm đổi UI lưu ảnh thật và hướng dẫn chạy preview trong `tests/evidence/SPEC-NNN/ui/`, rồi chờ owner duyệt trước khi đánh dấu DONE. Quy trình chi tiết ở [UI-REVIEW](docs/UI-REVIEW.md).

## Getting started — sau SPEC-001
Yêu cầu dự kiến gồm Git, Flutter stable + Android SDK, uv, Docker Compose và FFmpeg/FFprobe. S001 chọn phiên bản Python sau khi đối chiếu 3.12 và 3.14 với thư viện video trên Linux. Build iOS cần macOS/Xcode hoặc macOS cloud runner và signing. Android-first testing không có nghĩa bỏ hỗ trợ iOS.

SPEC-001 phải tạo lockfiles, env example, scripts chạy local, migrations, CI và hướng dẫn lệnh thực tế tại đây. Chưa có các file đó nên không cung cấp lệnh giả định là chạy được. Không cần mua GPU, domain, server hoặc API key để chạy test doubles. Không commit credentials/video khách hàng. Chi phí production, phí store và AI phải được owner duyệt.
