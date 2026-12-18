# SPEC-022 — Ai Coach Chat

**Phase 4:** AI Personal Coach – Huấn luyện cá nhân hóa<br>
**Trạng thái:** [S022 · tiến độ và bằng chứng](../STATUS.md#s022)<br>
**Traceability:** F39<br>
**Phụ thuộc:** [SPEC-019-PLAYER-INSIGHTS-REPORTS.md](SPEC-019-PLAYER-INSIGHTS-REPORTS.md); [SPEC-021-PERSONAL-TRAINING.md](SPEC-021-PERSONAL-TRAINING.md)

## 1. Mục tiêu và phạm vi
Hỏi đáp dựa trên video, lịch sử và giáo án của user.

- F39: Hỏi đáp với AI Coach

Ngoài phạm vi: chức năng thuộc SPEC khác và các phase sau; không mở rộng nếu chưa có ADR được duyệt.

## 2. Input / output và hợp đồng
POST /v1/coach/messages; output: answer, evidence_refs, uncertainty, quota; history scoped to owner.

Áp dụng quy ước ID, version, error envelope, timestamp, ownership và quota tại [ARCHITECTURE](../ARCHITECTURE.md). API mới phải có OpenAPI; local engine phải có schema fixture. Không tạo endpoint công khai nếu chỉ cần module nội bộ.

## 3. Quy tắc triển khai
- Retrieval bằng SQL theo owner và ID, không cần vector DB; không tin prompt trong metadata/video.
- Không claim ngoài data; trích evidence click được; giới hạn token, budget, xóa lịch sử.
- Chỉ trích evidence từ buổi tập, lần nộp và Final Challenge của chính chủ và còn quyền truy cập; dữ liệu đã xóa không được trích.

## 4. Acceptance tests
| Test ID | Given | When | Then |
|---|---|---|---|
| S022-T01 | User hỏi về lỗi buổi 3 | Chat | Trả lời có evidence của chính user |
| S022-T02 | Prompt đòi dữ liệu user khác hoặc bịa metric | Chat | Không truy cập trái quyền, không sinh số đo |

## 5. Nghiệm thu và bàn giao
- Nếu SPEC có thay đổi UI, cung cấp screenshots và hướng dẫn preview, rồi chờ owner duyệt trước DONE theo [UI-REVIEW](../UI-REVIEW.md).
- Test cases trên phải có test tự động khi khả thi, hoặc quy trình kiểm tra thủ công lặp lại được với fixture và bằng chứng; lỗi/thiếu điều kiện ghi BLOCKED, không đánh dấu pass giả.
- Ghi lệnh chạy, môi trường, commit, kết quả thật, log đã loại PII, screenshots/metrics phù hợp tại `tests/evidence/SPEC-022/` (không commit video riêng tư).
- Kiểm tra regressions của các SPEC phụ thuộc; cập nhật [STATUS](../STATUS.md). Nếu đổi contract, scope, dependency, privacy hoặc mục tiêu hiệu năng, tạo ADR trước khi triển khai.
- Chỉ chuyển DONE sau khi acceptance đạt và owner duyệt; nếu chưa đủ dữ liệu/model/license, giữ feature flag tắt.
