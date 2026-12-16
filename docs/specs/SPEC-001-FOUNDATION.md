# SPEC-001 — Foundation

**Phase 1:** PoC – Chứng minh giá trị cốt lõi<br>
**Trạng thái:** [S001 · tiến độ và bằng chứng](../STATUS.md#s001)<br>
**Traceability:** Enabler kỹ thuật (không tính vào 50+6)<br>
**Phụ thuộc:** Không

## 1. Mục tiêu và phạm vi
Khởi tạo workspace và baseline chạy local; không scaffold tính năng chưa đến lượt.

- Hạ tầng/điều kiện nghiệm thu; không thêm chức năng sản phẩm.
- Tạo Flutter Web UI Preview làm công cụ phát triển: Brave/web-server, LAN iPhone, `device_preview`, preset iPhone/Android/tablet, Hot Reload, Light/Dark, English/Vietnamese, text scale, preview gallery/scenarios và QR.
- Gọi Device Preview với `enabled: kDebugMode` hoặc cấu hình tương đương. Preview toolbar, gallery, mock routes và dữ liệu demo chỉ bật ở debug. Release production phải không có các mục này.

Ngoài phạm vi: chức năng thuộc SPEC khác và các phase sau; không mở rộng nếu chưa có ADR được duyệt.

## 2. Input / output và hợp đồng
Input: môi trường Flutter/Python/PostgreSQL/Redis; output: API health, app shell, worker smoke, migration đầu tiên, CI và lockfiles.

Áp dụng quy ước ID, version, error envelope, timestamp, ownership và quota tại [ARCHITECTURE](../ARCHITECTURE.md). API mới phải có OpenAPI; local engine phải có schema fixture. Không tạo endpoint công khai nếu chỉ cần module nội bộ.

### Trình tự triển khai và đầu ra

Khởi tạo theo [CONVENTIONS](../CONVENTIONS.md). Giữ các README hiện có khi tạo app. Mỗi bước dưới đây diễn giải phạm vi S001 và dẫn về tiêu chí nghiệm thu ở mục 4.

| Bước | Phần cần bàn giao | Đối chiếu |
|---|---|---|
| 1. Kiểm tra công cụ | Ghi hệ điều hành, Flutter/Dart, Brave, Android SDK và thiết bị, Docker Compose với Linux containers, uv và các ứng viên Python. Phân biệt công cụ trên host với thư viện video chạy trong container. Ghi rõ thiếu gì, bước nào bị ảnh hưởng và phần nào vẫn làm được. | S001-T01, S001-T03, S001-T04 |
| 2. Khởi tạo local | Tạo dự án tại `backend/` và `frontend/`, cấu hình bỏ qua file local, `.env.example`, lockfile và `compose.yaml`. Dùng dữ liệu mẫu. Không tạo bảng hoặc endpoint của S007–S009. | S001-T01, S001-T02 |
| 3. Backend | Chạy migration trên DB local. `GET /healthz` thể hiện tiến trình còn hoạt động. `GET /readyz` phản ánh khả năng kết nối PostgreSQL và Redis. Ghi cách báo lỗi khi phụ thuộc chưa sẵn sàng. Chứng minh worker thực thi một tác vụ mẫu qua broker bằng ID và kết quả quan sát được. | S001-T01, S001-T02 |
| 4. App shell | Màn hình khung tối thiểu và gallery debug dùng dữ liệu tổng hợp. Kiểm tra Hot Reload giữ trạng thái khi sửa UI trên Brave, đổi preset, theme, locale, cỡ chữ, mở URL và QR qua iPhone cùng LAN. | S001-T03–T05 |
| 5. Bàn giao | Ghi lệnh đã chạy từ đúng thư mục để cài, khởi động, kiểm tra, build, dừng và khởi động lại. Đưa kết quả CI, bằng chứng bản release, ảnh thật và phản hồi của owner vào [báo cáo](../../tests/EVIDENCE-TEMPLATE.md). | S001-T01–T07 |

CI dùng fake adapters cho các tích hợp bên ngoài. Kiểm tra backend trên Linux với PostgreSQL, Redis và worker local. Ghi riêng kết quả Flutter analyze, test và bản build được kiểm tra. Nếu chưa chạy CI, thiết bị thật hoặc release, ghi rõ phần chưa chạy. Kết quả trên một nền tảng chỉ có giá trị cho nền tảng đó.

## 3. Quy tắc triển khai
- Theo [ADR-022](../DECISIONS.md#adr-022), S001 dùng gói có sẵn và quy ước schema tại [ARCHITECTURE](../ARCHITECTURE.md#rust). Chưa cần tạo dự án Rust, cấu hình Cargo, cầu nối native riêng hay dịch vụ tính toán. Kiểu dữ liệu cụ thể được tạo khi triển khai SPEC sở hữu chúng.
- Đối chiếu CPython 3.12 và 3.14 trong bước kiểm tra tương thích trên Linux. Ưu tiên 3.14 nếu API, Celery và các thư viện video dự kiến dùng được cùng nhau. Kiểm tra gói cài sẵn cho MediaPipe, PyAV, OpenCV, NumPy, SciPy và DTAIDistance. Chỉ chọn [một gói cung cấp `cv2`](https://pypi.org/project/opencv-python-headless/) trong mỗi môi trường, kể cả phụ thuộc gián tiếp. Ghi rõ phiên bản được chọn và giới hạn đã gặp. *Kết quả (16/12/2026): chọn CPython 3.14.11, bỏ 3.12 theo quyết định của owner. 3.12.16 và 3.14.11 đều được phân giải, cài và import thử (vòng 1 và 2 trong `python-compat/`); phần chạy chức năng chỉ có trên 3.14.11. Xem [ARCHITECTURE](../ARCHITECTURE.md) và [bằng chứng](../../tests/evidence/SPEC-001/README.md).*
- Dùng `uv` để quản lý Python và môi trường ảo. Lưu phiên bản đã chọn trong `.python-version`, khai báo thư viện trong `pyproject.toml`, đưa `uv.lock` vào Git. CI dùng `uv sync --locked`. Tách thư viện video dành cho worker và công cụ phát triển để API chỉ cài phần cần dùng.
- Quản lý phiên bản cấu trúc PostgreSQL bằng Alembic. Rà soát migration đầu tiên trước khi áp dụng trên DB local. Chỉ tạo cấu trúc thuộc S001. Xem [quy trình backend](../../backend/README.md).
- FastAPI và Celery chạy riêng, dùng chung mã Python và `uv.lock`. Trên Windows, dùng Docker Compose với container Linux cho backend. Storage local cho PoC, R2 thật thuộc S008.
- CI chạy Pyright với `typeCheckingMode = "strict"` cho mã ứng dụng và worker, Ruff và pytest. Ghi lệnh tương ứng chạy được ở local trong README. Dùng Pydantic để kiểm tra dữ liệu đầu vào và xuất OpenAPI cho Flutter.
- Tạo `request_id` cho mỗi request. Trả cùng ID trong `X-Request-ID`, trong error envelope khi lỗi và trong log Structlog đã lọc dữ liệu nhạy cảm. Ghi cách tra một lỗi từ ID trong README. Việc nối log theo `job_id` thuộc S009.
- Dùng fake adapter cho Gemini và phiên ARTY theo [ADR-021](../DECISIONS.md#adr-021). Chưa tạo tài khoản, gửi email hay tích hợp dịch vụ thật. Không tích hợp Firebase.
- Chọn Flutter stable tương thích Web Hot Reload (3.35+) sau compatibility smoke. Pin version thực tế tại S001. Kiểm chứng Brave qua `web-server` và ghi chú giới hạn debug.
- Tạo `device_preview` integration và dev-only toolbar điều khiển preset/theme/locale/text scale bằng controller. Không phụ thuộc riêng DevTools panel để owner duyệt trên Brave hoặc iPhone.
- Tạo preview gallery cho các màn hình và loading/empty/error/success dùng synthetic data/fake adapters. Tạo helper in URL LAN và QR. Web server bind vào LAN ở port cố định, dùng mạng nội bộ và không cần production credentials.
- Ghi hướng dẫn chạy preview thực tế trong README sau khi xác minh command. S001 phải cung cấp screenshot app shell, Light/Dark và một phone + tablet preset, kèm hướng dẫn chạy.
- Build release smoke và xác nhận preview toolbar, gallery, Device Preview và mock routes đều tắt/không truy cập được.

## 4. Acceptance tests
| Test ID | Given | When | Then |
|---|---|---|---|
| S001-T01 | Môi trường sạch | Làm theo README setup đã cập nhật | API, worker, DB và app shell chạy. Có kết quả Pyright strict, Ruff, pytest và cách tra lỗi bằng request ID. CI phải đạt. |
| S001-T02 | Không có secret | Chạy CI với fake adapters | Không gọi dịch vụ trả phí; không commit secret |
| S001-T03 | Flutter app ở debug | Chạy `web-server` rồi mở bằng Brave | App shell mở được, Hot Reload hoạt động; SDK, lệnh và giới hạn được ghi trong README |
| S001-T04 | Brave preview chạy trên host LAN | Mở URL từ iPhone cùng Wi-Fi | App mở được qua LAN; helper đưa URL và QR; không dùng dữ liệu/secrets thật |
| S001-T05 | Preview toolbar đang bật | Đổi iPhone/Android/tablet, orientation, Light/Dark, English/Vietnamese và text scale | Layout và app state cập nhật được; preset và trạng thái mẫu hoạt động |
| S001-T06 | Release build | Mở app | Không có preview toolbar/gallery/mock routes và Device Preview simulation |
| S001-T07 | App shell thay đổi giao diện | Owner mở screenshot và preview hướng dẫn | Screenshot thực tế được lưu; SPEC chỉ DONE sau khi owner duyệt UI và các acceptance đạt |

## 5. Nghiệm thu và bàn giao
- Test cases trên phải có test tự động khi khả thi, hoặc quy trình kiểm tra thủ công lặp lại được với fixture và bằng chứng; lỗi/thiếu điều kiện ghi BLOCKED, không đánh dấu pass giả.
- Ghi lệnh chạy, môi trường, commit, kết quả thật, log đã loại PII, screenshots/metrics phù hợp tại `tests/evidence/SPEC-001/` (không commit video riêng tư).
- Kiểm tra regressions của các SPEC phụ thuộc; cập nhật [STATUS](../STATUS.md). Nếu đổi contract, scope, dependency, privacy hoặc mục tiêu hiệu năng, tạo ADR trước khi triển khai.
- Chỉ chuyển DONE sau khi acceptance đạt và owner duyệt; nếu chưa đủ dữ liệu/model/license, giữ feature flag tắt.
- Tuân theo [UI-REVIEW](../UI-REVIEW.md); bằng chứng S001 gồm screenshot và lệnh chạy preview đã kiểm chứng.
