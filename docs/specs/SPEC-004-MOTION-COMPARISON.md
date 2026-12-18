# SPEC-004 — Motion Comparison

**Phase 1:** PoC – Chứng minh giá trị cốt lõi<br>
**Trạng thái:** [S004 · tiến độ và bằng chứng](../STATUS.md#s004)<br>
**Traceability:** F27, F28, F31<br>
**Phụ thuộc:** [SPEC-003-POSE-MOTION.md](SPEC-003-POSE-MOTION.md)

## 1. Mục tiêu và phạm vi
So sánh theo cùng kỹ thuật, đồng bộ hai chuyển động và giải thích khác biệt quan sát được.

- F27: So sánh hai video
- F28: Phát song song, đồng bộ động tác
- F31: Chỉ ra sự khác biệt

Ngoài phạm vi: chức năng thuộc SPEC khác và các phase sau; không mở rộng nếu chưa có ADR được duyệt.

## 2. Input / output và hợp đồng
Input: hai PoseSequence + phase intervals + camera metadata; output: alignment map A_ms↔B_ms, comparable metrics, differences, confidence.

Áp dụng quy ước ID, version, error envelope, timestamp, ownership và quota tại [ARCHITECTURE](../ARCHITECTURE.md). API mới phải có OpenAPI; local engine phải có schema fixture. Không tạo endpoint công khai nếu chỉ cần module nội bộ.

## 3. Quy tắc triển khai
- S004 tạo và kiểm thử alignment map cùng dữ liệu so sánh; S006 dùng map này để phát hai video đồng bộ. F28 chỉ hoàn chỉnh khi S006 được nghiệm thu. Không yêu cầu player trong S004.
- DTW có ràng buộc theo phase và cửa sổ; giới hạn số mẫu để tránh O(n*m) không kiểm soát.
- Ưu tiên hàm tìm đường căn chỉnh của DTAIDistance bản C. Đổi từng cặp chỉ số mẫu sang mốc PTS trong clip gốc, giữ khoảng thiếu và phiên bản thuật toán. Một giá trị khoảng cách đơn lẻ không đủ để S006 phát đồng bộ. Ghi số mẫu, cửa sổ, thời gian và RAM khi đánh giá [hiệu năng](../ARCHITECTURE.md#rust).
- Mirror chân thuận có kiểm soát; kiểm tra góc quay và chất lượng; không kết luận clip khác góc là sai kỹ thuật.
- Không chấm độ giống toàn cục ở PoC; chỉ hiển thị khác biệt từng chỉ số có thể so sánh.
- Cặp so sánh có thể là cá nhân–tham chiếu hoặc hai clip của cùng người dùng (trước/sau trong Final Challenge của [S028](SPEC-028-DRILL-ASSESSMENT-RETRY.md), so với chính mình trong [S012](SPEC-012-HISTORY-PROGRESS.md)). Ghi loại cặp (`pair_kind`) và chỉ so sánh khi tương thích; khác kỹ năng, góc hoặc phiên bản => không so sánh.

## 4. Acceptance tests
| Test ID | Given | When | Then |
|---|---|---|---|
| S004-T01 | Hai chuỗi giống nhau khác tốc độ | Align | Thứ tự mốc không đảo; sai lệch mốc tổng hợp ≤1 mẫu |
| S004-T02 | Hai clip lệch góc nghiêm trọng | Compare | Chặn so sánh chỉ số không tương thích |
| S004-T03 | Một video bị thiếu phase | Compare | Hiển thị phần thiếu, không nội suy thành bằng chứng |

## 5. Nghiệm thu và bàn giao
- Nếu SPEC có thay đổi UI, cung cấp screenshots và hướng dẫn preview, rồi chờ owner duyệt trước DONE theo [UI-REVIEW](../UI-REVIEW.md).
- Test cases trên phải có test tự động khi khả thi, hoặc quy trình kiểm tra thủ công lặp lại được với fixture và bằng chứng; lỗi/thiếu điều kiện ghi BLOCKED, không đánh dấu pass giả.
- Ghi lệnh chạy, môi trường, commit, kết quả thật, log đã loại PII, screenshots/metrics phù hợp tại `tests/evidence/SPEC-004/` (không commit video riêng tư).
- Kiểm tra regressions của các SPEC phụ thuộc; cập nhật [STATUS](../STATUS.md). Nếu đổi contract, scope, dependency, privacy hoặc mục tiêu hiệu năng, tạo ADR trước khi triển khai.
- Chỉ chuyển DONE sau khi acceptance đạt và owner duyệt; nếu chưa đủ dữ liệu/model/license, giữ feature flag tắt.
