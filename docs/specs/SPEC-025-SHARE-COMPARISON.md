# SPEC-025 — Share Comparison

**Phase 5:** Growth & Live Coaching – Tương tác và phản hồi trực tiếp<br>
**Trạng thái:** [S025 · tiến độ và bằng chứng](../STATUS.md#s025)<br>
**Traceability:** F49, B06<br>
**Phụ thuộc:** [SPEC-006-REVIEW-PLAYER.md](SPEC-006-REVIEW-PLAYER.md); [SPEC-013-PRIVACY-DELETION.md](SPEC-013-PRIVACY-DELETION.md); [SPEC-017-PRO-OVERLAY-SIMILARITY.md](SPEC-017-PRO-OVERLAY-SIMILARITY.md); [SPEC-018-REFERENCE-LIBRARY.md](SPEC-018-REFERENCE-LIBRARY.md)

## 1. Mục tiêu và phạm vi
Xuất video so sánh và chia sẻ có kiểm soát.

- F49: Tạo video so sánh để chia sẻ
- B06: Quyền chia sẻ riêng tư mặc định

Ngoài phạm vi: chức năng thuộc SPEC khác và các phase sau; không mở rộng nếu chưa có ADR được duyệt.

## 2. Input / output và hợp đồng
Input: selected clips/overlays, share scope; output: local export or expiring share link, permission settings.

Áp dụng quy ước ID, version, error envelope, timestamp, ownership và quota tại [ARCHITECTURE](../ARCHITECTURE.md). API mới phải có OpenAPI; local engine phải có schema fixture. Không tạo endpoint công khai nếu chỉ cần module nội bộ.

## 3. Quy tắc triển khai
- Private by default; preview trước share; kiểm tra quyền cả hai video; nếu không có quyền tham chiếu chỉ xuất clip cá nhân + dữ liệu được phép.
- Không ghi tên/hình ảnh cầu thủ theo cách hàm ý endorsement; có revoke link, TTL, audit.
- Chia sẻ trước/sau của Final Challenge kiểm tra quyền cả clip nộp bài và clip tham chiếu, mặc định riêng tư; thiếu quyền tham chiếu thì chỉ xuất phần clip của người dùng.

## 4. Acceptance tests
| Test ID | Given | When | Then |
|---|---|---|---|
| S025-T01 | Hai clip có quyền export | Export/share | Video phát được, user xác nhận quyền |
| S025-T02 | Clip tham chiếu không có quyền phân phối | Share | Chặn clip đó, cho phép bản cá nhân hợp lệ |
| S025-T03 | Revoke share link | Open link | Không cấp truy cập mới |

## 5. Nghiệm thu và bàn giao
- Nếu SPEC có thay đổi UI, cung cấp screenshots và hướng dẫn preview, rồi chờ owner duyệt trước DONE theo [UI-REVIEW](../UI-REVIEW.md).
- Test cases trên phải có test tự động khi khả thi, hoặc quy trình kiểm tra thủ công lặp lại được với fixture và bằng chứng; lỗi/thiếu điều kiện ghi BLOCKED, không đánh dấu pass giả.
- Ghi lệnh chạy, môi trường, commit, kết quả thật, log đã loại PII, screenshots/metrics phù hợp tại `tests/evidence/SPEC-025/` (không commit video riêng tư).
- Kiểm tra regressions của các SPEC phụ thuộc; cập nhật [STATUS](../STATUS.md). Nếu đổi contract, scope, dependency, privacy hoặc mục tiêu hiệu năng, tạo ADR trước khi triển khai.
- Chỉ chuyển DONE sau khi acceptance đạt và owner duyệt; nếu chưa đủ dữ liệu/model/license, giữ feature flag tắt.
