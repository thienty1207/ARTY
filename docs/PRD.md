# ARTY — Product Requirements Document

**V1.0 · 14/12/2026 · Baseline sản phẩm**<br>
**Owner:** Hồ Thiên Tỷ<br>
**Tagline:** Master the art of football.<br>
**Nguồn phạm vi:** ARTY Product Roadmap V1.0 (PDF 6 trang đã thống nhất) và quyết định Mobile-first / FastAPI V3 trong cuộc trao đổi. Các ngưỡng mới là đề xuất, chưa phải kết quả kiểm thử.

PDF gốc chưa đi kèm bộ tài liệu này. Dùng bảng mục 6 và [SPEC index](specs/INDEX.md) để tra phạm vi triển khai. Việc đối chiếu nội bộ các mã trong repo chưa xác nhận mức độ trùng khớp với PDF gốc.

## 1. WHY / WHAT
ARTY là ứng dụng mobile huấn luyện kỹ thuật bóng đá cá nhân bằng video. Người tập tải clip của mình và clip tham chiếu (ví dụ kỹ thuật của Neymar, Messi, Ronaldo nếu có quyền sử dụng), xem khác biệt, hiểu lỗi có căn cứ, tập lại và theo dõi tiến bộ. Không hứa hẹn bắt chước hoàn toàn thần tượng, không dùng danh tính/hình ảnh để hàm ý chứng thực.

**Vấn đề:** người chơi phong trào không biết kỹ thuật sai ở đâu và khó tự đánh giá qua video. Công cụ AI tổng quát cho nhận xét nhưng người dùng cần đo lường nhất quán, xem bằng chứng đúng thời điểm, so sánh qua các lần tập và có hướng tập cụ thể.

**Đối tượng:** người chơi phong trào, người tập kỹ thuật, học viên và HLV; beta 18+ là đề xuất cần duyệt, chưa có tính năng CLB/coach multi-tenant. Người trả phí đầu tiên dự kiến là người luyện kỹ thuật thường xuyên; đây là giả thuyết cần xác thực.

**Giá trị trả phí:** video review, so sánh trực quan, giải thích có bằng chứng, lịch sử tiến bộ, giáo án theo mục tiêu. Free/trial cho thấy giá trị trước khi mua; không paywall quyền xóa dữ liệu. Giá/gói/hạn mức chưa chốt.

## 2. Hành trình chính
1. Chọn kỹ thuật dứt điểm cơ bản, đọc hướng dẫn quay và quyền dùng clip.
2. PoC chọn cả video cá nhân và video tham chiếu. Phân tích chỉ một video là hướng sau PoC, cần SPEC và rubric hợp lệ trước khi triển khai.
3. Kiểm tra chất lượng; nếu không đạt, quay lại hoặc chỉ phân tích phần đủ dữ liệu.
4. Nhận tiến trình phân tích; vẫn sử dụng màn hình khác, mở lại job nếu mất mạng.
5. Xem nhận xét, timestamp, video chậm, hai video đồng bộ, chỉ số và giới hạn.
6. Chọn bài tập sửa lỗi; lưu lịch sử, tập lại, so sánh với chính mình.

## 3. Ngoài phạm vi V1
Không livescore, phân tích toàn trận 90 phút, dữ liệu giải đấu, dự đoán tỷ số, đa môn, camera phát sóng, mạng xã hội công khai, tự train foundation model. Live ở Phase 5 là phản hồi tư thế cá nhân qua camera, không phải live match. PoC chỉ một người, một kỹ thuật dứt điểm, clip ngắn, toàn thân, góc tương đương. Bóng/skill classifier đầy đủ ở Phase 4; mốc tiếp xúc bóng có thể nhập tay ở PoC.

## 4. Release roadmap và gate
| Phase | Số F | Số B | Kết quả | Gate đề xuất |
|---|---:|---:|---|---|
| 1 PoC | 15 | 2 | Hai clip, pose, comparison, evidence và feedback | Người thử hiểu ít nhất 1 khác biệt và hướng sửa; HLV đối chiếu; không chấm lỗi chưa duyệt |
| 2 MVP | 15 | 3 | Account, upload concurrent, history, score nếu đủ chứng cứ, trial/billing | Beta tự dùng được, tải 100 đồng thời theo profile, có người quay lại và trả tiền thật; privacy/store gate |
| 3 Pro | 10 | 0 | Overlay, similarity, library, báo cáo | Người dùng tự kiểm chứng và thấy giá trị qua nhiều buổi; license và rubric đủ |
| 4 Coach | 6 | 0 | Ball/skill, giáo án, mục tiêu, chat | Vòng lặp tập–phân tích–sửa–tập lại, nhận định có evidence |
| 5 Growth | 4 | 1 | Live camera, thử thách, thành tích, chia sẻ | Live hữu ích, không gây nhiễu, share hợp pháp, load/thermal được đo |
| Tổng | 50 | 6 | | |

Mỗi phase được phép release nhỏ theo SPEC. Không coi roadmap là deadline. Enabler kỹ thuật có SPEC riêng nhưng không tăng tổng F/B. Thứ tự đầy đủ: [SPEC index](specs/INDEX.md).

Mọi thay đổi UI phải có đường chạy preview, ảnh chụp thực tế và owner review theo [UI-REVIEW](UI-REVIEW.md). Đây là cổng duyệt thiết kế/nghiệm thu cho SPEC có giao diện, không làm thay đổi số lượng F/B hay thứ tự phase.

## 5. Success metrics và nghiên cứu người dùng
- North star đề xuất: số người hoàn thành một vòng tập–review–tập lại có kết quả đủ dữ liệu trong 7 ngày.
- Funnel: import valid → accepted job → usable report → evidence opened → repeat analysis → paid conversion. Denominator theo từng cohort, loại test/internal; track chi phí/usable report, retention D7/D30, thời gian nhận kết quả P50/P95, lỗi và tỷ lệ từ chối do chất lượng.
- Beta đề xuất 10–20 người, ít nhất một HLV có chuyên môn đánh giá độc lập; không coi phản hồi tích cực là proof trả tiền. Chỉ thu thập dữ liệu cần thiết và có consent.
- Không đặt mục tiêu accuracy vô căn cứ; quality protocol tại ARCHITECTURE. Giá/giới hạn lượt dựa trên cost và test willingness-to-pay, owner duyệt.

## 6. Traceability — 50 chức năng + 6 nghiệp vụ
Mã F giữ đúng mã trong PDF; B đặt mới để theo dõi 6 mục bổ sung. Mỗi mã có đúng một SPEC chủ sở hữu (SPEC khác có thể phụ thuộc).

| ID | Chức năng | Phase | SPEC |
|---|---|---:|---|
| F01 | Đăng ký, đăng nhập | 2 | [S007](specs/SPEC-007-AUTH-PROFILE.md) |
| F02 | Hồ sơ cầu thủ | 2 | [S007](specs/SPEC-007-AUTH-PROFILE.md) |
| F03 | Thông tin thể chất | 2 | [S007](specs/SPEC-007-AUTH-PROFILE.md) |
| F04 | Vị trí thi đấu | 2 | [S007](specs/SPEC-007-AUTH-PROFILE.md) |
| F05 | Chân thuận | 2 | [S007](specs/SPEC-007-AUTH-PROFILE.md) |
| F06 | Cầu thủ thần tượng | 2 | [S007](specs/SPEC-007-AUTH-PROFILE.md) |
| F07 | Trình độ hiện tại | 2 | [S007](specs/SPEC-007-AUTH-PROFILE.md) |
| F08 | Mục tiêu kỹ năng | 2 | [S007](specs/SPEC-007-AUTH-PROFILE.md) |
| F09 | Tải video cá nhân | 1 | [S002](specs/SPEC-002-VIDEO-INPUT.md) |
| F10 | Quay video trong ứng dụng | 2 | [S010](specs/SPEC-010-CAPTURE.md) |
| F11 | Kiểm tra chất lượng video | 1 | [S002](specs/SPEC-002-VIDEO-INPUT.md) |
| F12 | Tự nhận diện kỹ thuật | 4 | [S020](specs/SPEC-020-SKILL-CLASSIFICATION-BALL.md) |
| F13 | Theo dõi chuyển động cơ thể | 1 | [S003](specs/SPEC-003-POSE-MOTION.md) |
| F14 | Theo dõi bóng | 4 | [S020](specs/SPEC-020-SKILL-CLASSIFICATION-BALL.md) |
| F15 | Phân tích tư thế và góc khớp | 1 | [S003](specs/SPEC-003-POSE-MOTION.md) |
| F16 | Phân tích trọng tâm và thăng bằng | 3 | [S016](specs/SPEC-016-ADVANCED-MOTION.md) |
| F17 | Phân tích tốc độ động tác | 3 | [S016](specs/SPEC-016-ADVANCED-MOTION.md) |
| F18 | Phân tích từng giai đoạn động tác | 1 | [S003](specs/SPEC-003-POSE-MOTION.md) |
| F19 | Phát hiện lỗi kỹ thuật | 1 | [S005](specs/SPEC-005-EVIDENCE-FEEDBACK.md) |
| F20 | Đánh dấu lỗi trên video | 1 | [S005](specs/SPEC-005-EVIDENCE-FEEDBACK.md) |
| F21 | Chấm điểm kỹ thuật | 2 | [S011](specs/SPEC-011-SCORING-HIGHLIGHTS.md) |
| F22 | Điểm mạnh và điểm yếu | 2 | [S011](specs/SPEC-011-SCORING-HIGHLIGHTS.md) |
| F23 | Trích đoạn cần cải thiện | 2 | [S011](specs/SPEC-011-SCORING-HIGHLIGHTS.md) |
| F24 | Phát chậm và xem từng khung hình | 1 | [S006](specs/SPEC-006-REVIEW-PLAYER.md) |
| F25 | Tải video tham chiếu | 1 | [S002](specs/SPEC-002-VIDEO-INPUT.md) |
| F26 | Phân tích video tham chiếu | 1 | [S003](specs/SPEC-003-POSE-MOTION.md) |
| F27 | So sánh hai video | 1 | [S004](specs/SPEC-004-MOTION-COMPARISON.md) |
| F28 | Phát song song, đồng bộ động tác | 1 | [S004](specs/SPEC-004-MOTION-COMPARISON.md) |
| F29 | Chồng lớp khung xương | 3 | [S017](specs/SPEC-017-PRO-OVERLAY-SIMILARITY.md) |
| F30 | Độ tương đồng thành phần kỹ thuật | 3 | [S017](specs/SPEC-017-PRO-OVERLAY-SIMILARITY.md) |
| F31 | Chỉ ra sự khác biệt | 1 | [S004](specs/SPEC-004-MOTION-COMPARISON.md) |
| F32 | Hướng dẫn tập kỹ thuật tham chiếu | 3 | [S017](specs/SPEC-017-PRO-OVERLAY-SIMILARITY.md) |
| F33 | Thư viện kỹ thuật mẫu | 3 | [S018](specs/SPEC-018-REFERENCE-LIBRARY.md) |
| F34 | AI giải thích lỗi | 1 | [S005](specs/SPEC-005-EVIDENCE-FEEDBACK.md) |
| F35 | AI đề xuất cách sửa | 1 | [S005](specs/SPEC-005-EVIDENCE-FEEDBACK.md) |
| F36 | Giáo án cá nhân hóa | 4 | [S021](specs/SPEC-021-PERSONAL-TRAINING.md) |
| F37 | Mục tiêu theo tuần | 4 | [S021](specs/SPEC-021-PERSONAL-TRAINING.md) |
| F38 | Điều chỉnh giáo án | 4 | [S021](specs/SPEC-021-PERSONAL-TRAINING.md) |
| F39 | Hỏi đáp với AI Coach | 4 | [S022](specs/SPEC-022-AI-COACH-CHAT.md) |
| F40 | Huấn luyện trực tiếp qua camera | 5 | [S023](specs/SPEC-023-LIVE-COACHING.md) |
| F41 | Lịch sử phân tích | 2 | [S012](specs/SPEC-012-HISTORY-PROGRESS.md) |
| F42 | So sánh giữa các buổi tập | 2 | [S012](specs/SPEC-012-HISTORY-PROGRESS.md) |
| F43 | Biểu đồ tiến bộ | 2 | [S012](specs/SPEC-012-HISTORY-PROGRESS.md) |
| F44 | Bản đồ năng lực cầu thủ | 3 | [S019](specs/SPEC-019-PLAYER-INSIGHTS-REPORTS.md) |
| F45 | Thống kê lỗi lặp lại | 3 | [S019](specs/SPEC-019-PLAYER-INSIGHTS-REPORTS.md) |
| F46 | Báo cáo tuần và tháng | 3 | [S019](specs/SPEC-019-PLAYER-INSIGHTS-REPORTS.md) |
| F47 | Thử thách kỹ thuật | 5 | [S024](specs/SPEC-024-CHALLENGES-ACHIEVEMENTS.md) |
| F48 | Thành tích và cấp độ | 5 | [S024](specs/SPEC-024-CHALLENGES-ACHIEVEMENTS.md) |
| F49 | Tạo video so sánh để chia sẻ | 5 | [S025](specs/SPEC-025-SHARE-COMPARISON.md) |
| F50 | Xuất báo cáo cá nhân | 3 | [S019](specs/SPEC-019-PLAYER-INSIGHTS-REPORTS.md) |
| B01 | Quyền sử dụng video và đồng ý xử lý | 1 | [S002](specs/SPEC-002-VIDEO-INPUT.md) |
| B02 | Báo nhận xét sai và thông báo thiếu dữ liệu | 1 | [S005](specs/SPEC-005-EVIDENCE-FEEDBACK.md) |
| B03 | Quyền riêng tư, quản lý/xóa video hoặc tài khoản | 2 | [S013](specs/SPEC-013-PRIVACY-DELETION.md) |
| B04 | Lượt dùng thử và hạn mức | 2 | [S014](specs/SPEC-014-ENTITLEMENTS-BILLING.md) |
| B05 | Mua lượt/gói, quản lý và hủy | 2 | [S014](specs/SPEC-014-ENTITLEMENTS-BILLING.md) |
| B06 | Quyền chia sẻ riêng tư mặc định | 5 | [S025](specs/SPEC-025-SHARE-COMPARISON.md) |

## 7. Các quyết định cần owner duyệt trước commercial release
Giá/gói, trial quota, hạn mức ngày/tháng, chính sách refund/cancel, thời hạn lưu dữ liệu, đối tượng tuổi, rubric và dữ liệu kiểm thử, ngưỡng chất lượng, license clip mẫu, thiết bị mục tiêu, chi phí provider, account store và địa bàn phát hành. Không tự mặc định là đã được phê duyệt.
