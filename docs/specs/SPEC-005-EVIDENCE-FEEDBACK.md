# SPEC-005 — Evidence Feedback

**Phase 1:** PoC – Chứng minh giá trị cốt lõi<br>
**Trạng thái:** [S005 · tiến độ và bằng chứng](../STATUS.md#s005)<br>
**Traceability:** F19, F20, F34, F35, B02<br>
**Phụ thuộc:** [SPEC-003-POSE-MOTION.md](SPEC-003-POSE-MOTION.md); [SPEC-004-MOTION-COMPARISON.md](SPEC-004-MOTION-COMPARISON.md)

## 1. Mục tiêu và phạm vi
Phát hiện lỗi có căn cứ, giải thích và đưa hướng sửa; cho phép báo sai.

- F19: Phát hiện lỗi kỹ thuật
- F20: Đánh dấu lỗi trên video
- F34: AI giải thích lỗi
- F35: AI đề xuất cách sửa
- B02: Báo nhận xét sai và thông báo thiếu dữ liệu

Ngoài phạm vi: chức năng thuộc SPEC khác và các phase sau; không mở rộng nếu chưa có ADR được duyệt.

## 2. Input / output và hợp đồng
Input: metrics, rule version, optional consented AI context; output: findings[] {rule_id, evidence_ids, interval_ms, severity, confidence, suggestion}, report feedback.

Áp dụng quy ước ID, version, error envelope, timestamp, ownership và quota tại [ARCHITECTURE](../ARCHITECTURE.md). API mới phải có OpenAPI; local engine phải có schema fixture. Không tạo endpoint công khai nếu chỉ cần module nội bộ.

## 3. Quy tắc triển khai
- Nghiệm thu nhận xét lỗi thực tế cần rubric được HLV duyệt và dữ liệu có quyền sử dụng; fixture tổng hợp chỉ kiểm tra logic. Khi thiếu điều kiện, giữ nhận xét lỗi tắt và ghi BLOCKED cho phần nghiệm thu tương ứng.
- Rule được chuyên gia duyệt mới được gọi là lỗi; trước đó là quan sát/thử nghiệm. Không dùng điểm số do LLM tự sinh.
- Gemini Flash-Lite giải thích dữ liệu có sẵn; JSON schema, giới hạn output, validate evidence IDs; fallback rule templates khi API lỗi hoặc không consent.
- Phân biệt quan sát, diễn giải và đề xuất; không tư vấn y khoa; hiển thị khi không đủ dữ liệu.
- Mỗi finding hợp lệ có `rule_id` và `evidence_ids` ổn định để [S027](SPEC-027-TRAINING-SESSION.md) ánh xạ sang bài tập trong catalog đã duyệt. S005 không tạo, chọn hay xếp thứ tự bài tập.

## 4. Acceptance tests
| Test ID | Given | When | Then |
|---|---|---|---|
| S005-T01 | Metric đạt rule đã duyệt | Generate report | Finding có evidence hợp lệ và hướng tập |
| S005-T02 | Model trả timestamp bịa hoặc metric sai | Validate | Loại claim; fallback, không hiện thông tin bịa |
| S005-T03 | User báo nhận xét sai | Submit feedback | Lưu finding ID, reason, version; không tự thay rule |

## 5. Nghiệm thu và bàn giao
- Nếu SPEC có thay đổi UI, cung cấp screenshots và hướng dẫn preview, rồi chờ owner duyệt trước DONE theo [UI-REVIEW](../UI-REVIEW.md).
- Test cases trên phải có test tự động khi khả thi, hoặc quy trình kiểm tra thủ công lặp lại được với fixture và bằng chứng; lỗi/thiếu điều kiện ghi BLOCKED, không đánh dấu pass giả.
- Ghi lệnh chạy, môi trường, commit, kết quả thật, log đã loại PII, screenshots/metrics phù hợp tại `tests/evidence/SPEC-005/` (không commit video riêng tư).
- Kiểm tra regressions của các SPEC phụ thuộc; cập nhật [STATUS](../STATUS.md). Nếu đổi contract, scope, dependency, privacy hoặc mục tiêu hiệu năng, tạo ADR trước khi triển khai.
- Chỉ chuyển DONE sau khi acceptance đạt và owner duyệt; nếu chưa đủ dữ liệu/model/license, giữ feature flag tắt.
