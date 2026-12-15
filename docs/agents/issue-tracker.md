# Issue tracker · ARTY

ARTY dùng quy trình SPEC trong repo. [STATUS](../STATUS.md) là nơi duy nhất ghi tiến độ. GitHub lưu mã nguồn và chạy CI. Chỉ đăng issue hoặc tạo tracker khác khi owner yêu cầu rõ. Không tự tạo `.scratch/` hay đưa PR vào hàng đợi triage.

## Tra cứu và tách việc

1. Đọc [bàn giao mới nhất](../STATUS.md#handoff-log) và [bảng SPEC](../STATUS.md#spec-tracker). Tra mã `SNNN` hoặc `SPEC-NNN` trong [INDEX](../specs/INDEX.md) để tìm file và các phụ thuộc.
2. Khi skill hỏi về ticket, dùng yêu cầu hoặc bước trong SPEC và các ID nghiệm thu liên quan. Ví dụ, `S001-T03` là tiêu chí Hot Reload trong [SPEC-001](../specs/SPEC-001-FOUNDATION.md), không phải GitHub issue số 3.
3. Với `to-spec`, `to-tickets`, `wayfinder` hoặc `triage`, trình bày đề xuất trong chat kèm mã liên quan, phụ thuộc, cách kiểm chứng và [nhãn](triage-labels.md) phù hợp. Chỉ cập nhật SPEC trong phạm vi được giao. Đề xuất ngoài phạm vi cần change request. Giữ nguyên các mã F/B/SPEC.

## Thực hiện và bàn giao

- Với `implement` hoặc `implement-spec`, làm từng phần của một SPEC theo thứ tự phụ thuộc. Dùng [quy ước Git và bàn giao](../CONVENTIONS.md#git-và-bàn-giao). Chỉ chia việc cho nhiều agent khi owner cho phép, mỗi agent dùng worktree riêng.
- Với `code-review`, đối chiếu diff với yêu cầu, ID nghiệm thu và bằng chứng. Khi triển khai, ghi kết quả thật vào `tests/evidence/SPEC-NNN/README.md` theo [mẫu](../../tests/EVIDENCE-TEMPLATE.md).
- Đồng bộ phần đầu, dòng SPEC và lịch sử trong STATUS. Đủ bản chạy và bằng chứng thì chuyển `IN_REVIEW`. Tuân thủ [quy trình duyệt UI](../UI-REVIEW.md) nếu có giao diện. Chỉ chuyển `DONE` khi đạt điều kiện nghiệm thu trong [AGENTS](../../AGENTS.md) và owner đã duyệt.
