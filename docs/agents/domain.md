# Domain docs · ARTY

Flutter và FastAPI dùng chung một bộ thuật ngữ (single-context). Khi skill nhắc đến `GLOSSARY.md` hoặc `CONTEXT.md`, tra các nguồn dưới đây. Dùng cùng tên trong đề xuất, code, test và nhận xét review.

| Cần tra | Nguồn |
|---|---|
| Phạm vi, nghiệp vụ và mã F/B | [PRD](../PRD.md) |
| Thuật ngữ trên giao diện và trải nghiệm | [DESIGN](../DESIGN.md) |
| Hợp đồng dữ liệu và phép đo | [ARCHITECTURE](../ARCHITECTURE.md), mục 8 |
| Hành vi, đầu vào, đầu ra và nghiệm thu | [SPEC liên quan và phụ thuộc](../specs/INDEX.md) |
| Quyết định kỹ thuật, kể cả khi skill nhắc `docs/adr/` | [DECISIONS](../DECISIONS.md) |

Ví dụ, `MetricObservation` ghi phép đo. `Finding` trình bày nhận xét có thể truy về `Evidence` trong clip. Khi không đo được, giữ `null` và lý do. Không thay bằng số 0.

Khi `domain-modeling` gặp thuật ngữ chưa rõ, nêu điểm thiếu và đề xuất cách diễn đạt tại tài liệu sở hữu khái niệm đó. Không tự tạo từ điển hay thư mục ADR song song.

Đọc ADR liên quan và quyết định thay thế mới nhất. `Proposed` vẫn là đề xuất. Nếu có xung đột, dẫn mã ADR và yêu cầu bị ảnh hưởng, dừng phần đó, ghi blocker vào [STATUS](../STATUS.md) và đề xuất ADR theo [AGENTS](../../AGENTS.md).
