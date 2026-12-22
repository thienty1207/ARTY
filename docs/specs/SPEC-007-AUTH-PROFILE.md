# SPEC-007 — Auth Profile

**Phase 2:** MVP thương mại – Ra mắt bản dùng thử<br>
**Trạng thái:** [S007 · tiến độ và bằng chứng](../STATUS.md#s007)<br>
**Traceability:** F01, F02, F03, F04, F05, F06, F07, F08<br>
**Phụ thuộc:** [SPEC-001-FOUNDATION.md](SPEC-001-FOUNDATION.md). [ADR-021](../DECISIONS.md#adr-021) đã chốt ARTY tự quản lý xác thực bằng FastAPI và PostgreSQL.

**Điểm vào giao diện (Prompt 09, [ADR-026](../DECISIONS.md#adr-026)):** tab **Profile** (và avatar trên Home) mở màn Profile nền: khách ở release, hồ sơ mẫu ở debug. Đăng ký, đăng nhập và sửa hồ sơ của SPEC này chưa làm.

## 1. Mục tiêu và phạm vi
Đăng ký bằng email và mật khẩu, xác minh email, đăng nhập, khôi phục tài khoản, quản lý phiên và cập nhật hồ sơ, sở thích, mục tiêu.

- F01: Đăng ký, đăng nhập
- F02: Hồ sơ cầu thủ
- F03: Thông tin thể chất
- F04: Vị trí thi đấu
- F05: Chân thuận
- F06: Cầu thủ thần tượng
- F07: Trình độ hiện tại
- F08: Mục tiêu kỹ năng

Ngoài phạm vi: chức năng thuộc SPEC khác và các phase sau; không mở rộng nếu chưa có ADR được duyệt.

## 2. Input / output và hợp đồng
FastAPI xử lý xác thực trong module `auth`. Các module nghiệp vụ chỉ nhận ID người dùng nội bộ đã xác thực. Adapter gửi email chỉ chuyển thư. Xóa tài khoản thuộc [S013](SPEC-013-PRIVACY-DELETION.md).

| API | Đầu vào | Kết quả |
|---|---|---|
| POST `/v1/auth/register` | Email | Gửi liên kết xác minh cho địa chỉ chưa kích hoạt, cho phép gửi lại có giới hạn. Phản hồi chung để bảo vệ thông tin tài khoản. |
| POST `/v1/auth/verify-email` | Token xác minh, mật khẩu do chủ email đặt | Kích hoạt tài khoản một lần, vô hiệu mọi token xác minh còn lại. Không thay mật khẩu tài khoản đã kích hoạt. |
| POST `/v1/auth/login` | Email đã xác minh, mật khẩu | ID nội bộ, token phiên và hạn dùng |
| POST `/v1/auth/renew` | Phiên hợp lệ | Đổi token trong cùng phiên, vô hiệu token cũ |
| POST `/v1/auth/logout` | Phiên hiện tại | Thu hồi phiên trên server và xóa token trên thiết bị |
| POST `/v1/auth/forgot-password` | Email | Phản hồi chung, gửi hướng dẫn nếu tài khoản đủ điều kiện |
| POST `/v1/auth/reset-password` | Token khôi phục, mật khẩu mới | Đổi mật khẩu, hủy token khôi phục còn lại và thu hồi mọi phiên, yêu cầu đăng nhập lại |
| GET/PATCH `/v1/me` | Phiên hợp lệ, các trường hồ sơ được phép sửa khi PATCH | Hồ sơ của chủ phiên |

Áp dụng quy ước ID, version, error envelope, timestamp, ownership và quota tại [ARCHITECTURE](../ARCHITECTURE.md). API mới phải có OpenAPI; local engine phải có schema fixture. Không tạo endpoint công khai nếu chỉ cần module nội bộ.

## 3. Quy tắc triển khai
- Dùng thư viện Argon2id có hỗ trợ salt để băm mật khẩu. Giới hạn số tác vụ băm đồng thời, chạy ngoài event loop. Giới hạn tần suất đăng nhập và gửi thư theo tài khoản và IP. Không tiết lộ email đã đăng ký qua thông báo lỗi.
- Sinh token ngẫu nhiên bằng thư viện mật mã, chỉ lưu hash trong PostgreSQL. Token xác minh và khôi phục có mục đích riêng, hết hạn và chỉ dùng một lần. Kiểm tra và đánh dấu đã dùng trong cùng giao dịch với thay đổi tương ứng. Khi thử nghiệm dùng hộp thư giả lập.
- Flutter lưu token phiên bằng `flutter_secure_storage`, gửi bearer token qua HTTPS. Server kiểm tra hạn dùng, trạng thái thu hồi và tài khoản trước khi lấy owner ID. Không nhận owner ID từ client. Đổi token theo giao dịch, không cho phép gia hạn phiên đã thu hồi. Ghi rõ thời hạn và chính sách gia hạn khi triển khai S007.
- Không ghi mật khẩu, email, token hay URL khôi phục vào log, hàng đợi hoặc evidence. Hồ sơ tùy chọn trừ trường cần thiết. Chân thuận có unknown/both.
- Khi đăng xuất hoặc phiên bị thu hồi, xóa token trên thiết bị và ẩn dữ liệu riêng của tài khoản trước. Nếu liên kết khôi phục hết hạn, cho phép yêu cầu liên kết mới.
- Không yêu cầu dữ liệu thể chất nếu không phục vụ phân tích; không dùng tuổi/chiều cao/cân nặng để suy diễn kỹ năng.
- Beta thương mại 18+ là giả định bảo vệ quyền riêng tư, cần owner duyệt trước launch; không triển khai hồ sơ trẻ em cho tới khi có quy trình phù hợp.
- Thần tượng (F06), kỹ năng và mục tiêu (F08) là lựa chọn có kiểm soát do người dùng đặt; [S027](SPEC-027-TRAINING-SESSION.md) chỉ đọc mục tiêu để sắp thứ tự bài. Thần tượng chỉ là nhãn người dùng chọn: không dùng làm căn cứ trình độ, không kèm hình ảnh hay tên theo cách hàm ý bảo trợ.

## 4. Acceptance tests
| Test ID | Given | When | Then |
|---|---|---|---|
| S007-T01 | Token hợp lệ | GET/PATCH me | Chỉ dữ liệu chủ tài khoản |
| S007-T02 | Token hết hạn hoặc user A truy cập B | Call API | 401/403 hoặc 404 theo contract |
| S007-T03 | Bỏ qua thông tin tùy chọn | Onboarding | Vẫn sử dụng được chức năng không phụ thuộc trường đó |

## 5. Nghiệm thu và bàn giao
- Bằng chứng F01 bao gồm đăng ký, xác minh, đăng nhập, đổi token, đăng xuất và khôi phục qua hộp thư giả lập. Ghi nhận kết quả khi liên kết hết hạn hoặc đã dùng, khi vượt giới hạn yêu cầu và khi dùng lại phiên cũ sau đặt lại mật khẩu. Phần thu hồi khi xóa tài khoản nghiệm thu tại S013.
- Nếu SPEC có thay đổi UI, cung cấp screenshots và hướng dẫn preview, rồi chờ owner duyệt trước DONE theo [UI-REVIEW](../UI-REVIEW.md).
- Test cases trên phải có test tự động khi khả thi, hoặc quy trình kiểm tra thủ công lặp lại được với fixture và bằng chứng; lỗi/thiếu điều kiện ghi BLOCKED, không đánh dấu pass giả.
- Ghi lệnh chạy, môi trường, commit, kết quả thật, log đã loại PII, screenshots/metrics phù hợp tại `tests/evidence/SPEC-007/` (không commit video riêng tư).
- Kiểm tra regressions của các SPEC phụ thuộc; cập nhật [STATUS](../STATUS.md). Nếu đổi contract, scope, dependency, privacy hoặc mục tiêu hiệu năng, tạo ADR trước khi triển khai.
- Chỉ chuyển DONE sau khi acceptance đạt và owner duyệt; nếu chưa đủ dữ liệu/model/license, giữ feature flag tắt.
