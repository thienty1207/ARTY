# ARTY · Bắt đầu hoặc tiếp quản công việc

ARTY giúp người tập bóng đá so sánh động tác của mình với video tham chiếu, xem bằng chứng đúng thời điểm và theo dõi tiến bộ. Bản thử đầu tiên tập trung vào **hai clip dứt điểm cơ bản**, mỗi clip có một người toàn thân, góc quay tương đương. Khi dữ liệu không đủ, trả về lý do thay vì tự suy diễn.

**Điểm tiếp tục duy nhất là [STATUS](docs/STATUS.md).** Đọc phần đầu, dòng SPEC tương ứng và [nhật ký bàn giao](docs/STATUS.md#handoff-log) từ lần tiếp nhận trước tới dòng cuối. Mở các bằng chứng được dẫn và đối chiếu danh sách file với Git. Lịch sử cho biết quyết định tại thời điểm ghi. Khi có bản mới, dùng tài liệu trong checkout hiện tại thay cho bản chụp, bộ nhớ cá nhân hoặc cuộc trò chuyện cũ.

## Nhận việc trong một phiên mới

1. Đọc [README](README.md) và [AGENTS](AGENTS.md). Kiểm tra đúng repo, nhánh, commit, thay đổi đã stage và file chưa được Git theo dõi. Bảo toàn phần việc đang dở.
2. Từ [STATUS](docs/STATUS.md), tìm SPEC đang làm. Nếu chưa có, xem mục tiếp theo trong phase hiện tại. Đối chiếu [danh sách phụ thuộc](docs/specs/INDEX.md), mở SPEC liên quan, các SPEC phụ thuộc và bằng chứng đã có. Gặp `BLOCKED` thì xác định điều kiện gỡ. Gặp `IN_REVIEW` thì xem phần đang chờ duyệt.
3. Đọc các tài liệu ở bảng dưới trước khi sửa. Nếu tài liệu và code khác nhau, ghi rõ điểm lệch và tác động trong STATUS. Áp dụng quy tắc xung đột của AGENTS cho phần bị ảnh hưởng.
4. Đối chiếu yêu cầu của owner với SPEC. Nêu mục tiêu, đầu vào, đầu ra, phụ thuộc, file dự kiến sửa và cách xác minh. Khi thực sự bắt đầu triển khai, cập nhật SPEC đang làm trong STATUS. Chỉ làm một SPEC và không tự chuyển phase.

| Muốn biết | Đọc ở đâu |
|---|---|
| Phạm vi, điều kiện ra mắt, ai sở hữu từng mã F/B | [PRD](docs/PRD.md) |
| Kiến trúc, luồng dữ liệu, giới hạn tài nguyên | [ARCHITECTURE](docs/ARCHITECTURE.md) và [DECISIONS](docs/DECISIONS.md). Đọc quyết định thay thế mới nhất. Mục Proposed vẫn là đề xuất. |
| Hành vi, đầu ra và tiêu chí nghiệm thu | [SPEC tương ứng](docs/specs/INDEX.md) |
| Trải nghiệm và quy trình duyệt | [DESIGN](docs/DESIGN.md) và [UI-REVIEW](docs/UI-REVIEW.md) khi có UI |
| Bố trí code, Git, dữ liệu và cấu hình | [CONVENTIONS](docs/CONVENTIONS.md) |
| Đội agent trong Claude Code: ai làm gì, cách mở, cách cài | [multi-agent](docs/agents/multi-agent.md). Công cụ khác vẫn theo [AGENTS](AGENTS.md). |
| Kết quả thực tế, trở ngại, bước tiếp theo | [STATUS](docs/STATUS.md) và [mẫu bằng chứng](tests/EVIDENCE-TEMPLATE.md) |

## Các mốc dễ nhầm

- **[S001](docs/specs/SPEC-001-FOUNDATION.md)** khởi tạo nền tảng và preview. Dùng dữ liệu tổng hợp và dịch vụ giả lập. Khóa phiên bản sau khi đo được tính tương thích. Tài khoản store, API key và dịch vụ trả phí chưa cần ở bước này.
- **[S003](docs/specs/SPEC-003-POSE-MOTION.md)** so sánh xử lý trên thiết bị với bản Python. Owner đã chọn hybrid, ưu tiên trên máy ([ADR-010](docs/DECISIONS.md#adr-010)); engine chuyển động Dart đã có để phát triển ([ADR-029](docs/DECISIONS.md#adr-029)), quy tắc độ tin cậy còn là đề xuất ([ADR-030](docs/DECISIONS.md#adr-030)); server chỉ là fallback về sau, cần làm rõ quyền xử lý và cách dọn file. Luồng upload R2 thuộc S008.
- **[S004](docs/specs/SPEC-004-MOTION-COMPARISON.md)** tạo bản đồ thời gian. **[S006](docs/specs/SPEC-006-REVIEW-PLAYER.md)** dùng bản đồ để phát đồng bộ. Chỉ tính F28 hoàn thành khi đủ hai phần. Chồng hai bộ xương lên cùng hình thuộc S017.
- **[S005](docs/specs/SPEC-005-EVIDENCE-FEEDBACK.md)** cần clip có quyền sử dụng, tiêu chí được HLV duyệt và bằng chứng đánh giá thực tế. Dữ liệu tổng hợp chỉ kiểm tra logic. Ghi rõ phần bị chặn trước khi nghiệm thu các SPEC phụ thuộc.
- **[S007](docs/specs/SPEC-007-AUTH-PROFILE.md)** triển khai đăng nhập bằng FastAPI/PostgreSQL theo [ADR-021](docs/DECISIONS.md#adr-021). ARTY không dùng Firebase. [ADR-022](docs/DECISIONS.md#adr-022) ưu tiên thư viện có sẵn, chưa yêu cầu mã Rust riêng.
- **[S027](docs/specs/SPEC-027-TRAINING-SESSION.md)** và **[S028](docs/specs/SPEC-028-DRILL-ASSESSMENT-RETRY.md)** (Phase 2, thêm theo [ADR-024](docs/DECISIONS.md#adr-024)) đang `PLANNED`, chưa có mã. Chỉ bắt đầu sau S012, theo thứ tự S027 → S028 → S013. Cần catalog bài tập và rubric do HLV duyệt trước khi bật cho người dùng thật; không dùng ngưỡng ví dụ 80/100 hay 85/100.
- **[S015](docs/specs/SPEC-015-MVP-RELEASE-GATE.md)** kiểm tra điều kiện phát hành. Bản xem trong Brave hoặc iPhone qua LAN chỉ chứng minh hành vi web. Cần bằng chứng riêng cho ứng dụng native.

## Kết phiên

Ghi từng file đã thay đổi và bằng chứng ngoài Git vào [nhật ký bàn giao](docs/STATUS.md#handoff-log). Khi chuyển việc, kèm danh sách này và đường dẫn nhật ký trong prompt cho agent tiếp theo theo [AGENTS §6](AGENTS.md#6-handoff-sau-mỗi-session).

**Dọn dung lượng ổ đĩa (bắt buộc):** trước khi trả quyền sửa, chạy `scripts\cleanup_disk.ps1 -ReportOnly` rồi `scripts\cleanup_disk.ps1` theo [AGENTS §8](AGENTS.md#8-dọn-dung-lượng-ổ-đĩa-sau-mỗi-spec-bắt-buộc). Ghi dung lượng ổ C trước/sau vào nhật ký bàn giao. Làm xong một SPEC mà không dọn thì ổ C có thể đầy (đã xảy ra sau S002).

Ghi kết quả thật vào báo cáo của SPEC theo [mẫu](tests/EVIDENCE-TEMPLATE.md). Cập nhật phần đầu, dòng theo dõi và lịch sử bàn giao trong [STATUS](docs/STATUS.md) cùng lúc. Nếu phiên chỉ sửa tài liệu, ghi phạm vi rà soát và lý do chưa chạy app. Giữ nguyên trạng thái triển khai. Để lại một bước kế tiếp cụ thể mà người mới có thể làm ngay.

## Lời nhắc có thể dùng cho AI mới

> Đọc START-HERE.md và các tài liệu được yêu cầu trong AGENTS.md. Đối chiếu STATUS với Git, code và bằng chứng. Tóm tắt SPEC hiện tại hoặc kế tiếp, phạm vi, phụ thuộc, quyết định còn mở và cách kiểm chứng. Thực hiện phần được giao, ghi kết quả thật và bàn giao lại trong STATUS. Nếu thiếu quyền truy cập workspace hoặc thiết bị, nêu phần nào chưa thể xác nhận.
