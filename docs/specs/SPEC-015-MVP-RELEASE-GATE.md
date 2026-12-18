# SPEC-015 — Mvp Release Gate

**Phase 2:** MVP thương mại – Ra mắt bản dùng thử<br>
**Trạng thái:** [S015 · tiến độ và bằng chứng](../STATUS.md#s015)<br>
**Traceability:** Enabler kỹ thuật (không tính vào 50+6)<br>
**Phụ thuộc:** [SPEC-006-REVIEW-PLAYER.md](SPEC-006-REVIEW-PLAYER.md); [SPEC-008-DIRECT-UPLOAD.md](SPEC-008-DIRECT-UPLOAD.md); [SPEC-009-ASYNC-ANALYSIS-JOBS.md](SPEC-009-ASYNC-ANALYSIS-JOBS.md); [SPEC-010-CAPTURE.md](SPEC-010-CAPTURE.md); [SPEC-011-SCORING-HIGHLIGHTS.md](SPEC-011-SCORING-HIGHLIGHTS.md); [SPEC-012-HISTORY-PROGRESS.md](SPEC-012-HISTORY-PROGRESS.md); [SPEC-013-PRIVACY-DELETION.md](SPEC-013-PRIVACY-DELETION.md); [SPEC-014-ENTITLEMENTS-BILLING.md](SPEC-014-ENTITLEMENTS-BILLING.md); [SPEC-027-TRAINING-SESSION.md](SPEC-027-TRAINING-SESSION.md); [SPEC-028-DRILL-ASSESSMENT-RETRY.md](SPEC-028-DRILL-ASSESSMENT-RETRY.md)

## 1. Mục tiêu và phạm vi
Tích hợp mobile, kiểm chứng AI, tải đồng thời, chi phí và beta.

- Hạ tầng/điều kiện nghiệm thu; không thêm chức năng sản phẩm.

Ngoài phạm vi: chức năng thuộc SPEC khác và các phase sau; không mở rộng nếu chưa có ADR được duyệt.

## 2. Input / output và hợp đồng
Input: pinned release build, synthetic load fixtures, consented golden clips; output: test report, device matrix, cost report, go/no-go.

Áp dụng quy ước ID, version, error envelope, timestamp, ownership và quota tại [ARCHITECTURE](../ARCHITECTURE.md). API mới phải có OpenAPI; local engine phải có schema fixture. Không tạo endpoint công khai nếu chỉ cần module nội bộ.

## 3. Quy tắc triển khai
- Không publish trước khi đạt gate QA, privacy, billing, security; owner duyệt.
- 100 đồng thời upload và analyze; test lỗi, replay, restart; tách load mock provider và canary provider thật có budget.
- Khi phân tích thời gian từ lúc gửi đến lúc nhận kết quả, tách thời gian chờ hàng đợi, giải mã, pose, tính toán của ARTY và gọi AI. Ghi thời gian toàn luồng thực đo và bước cần cải thiện theo [ADR-022](../DECISIONS.md#adr-022). S015 không yêu cầu bản Rust để đối chiếu.
- Android trước vì ngân sách; iOS cần macOS/Xcode/cloud build và signing; ghi rõ chưa xác minh nếu không có thiết bị.
- Release gate MVP gồm training: buổi tập dựng từ một phân tích thật, lần nộp được chấm hoặc trả `insufficient_data`, retry kỹ thuật không charge đôi, xóa dữ liệu thu hồi session/attempt/dẫn xuất, và Final Challenge không bịa tiến bộ (S015-T04).

### Chuẩn bị trước khi đến S015

Kiểm tra sớm các điều kiện có thể làm chậm lịch phát hành. Không cần tài khoản store để bắt đầu S001. Việc mua dịch vụ, đưa bản thử lên store và phát hành cần owner duyệt.

- **iOS** cần môi trường macOS có Xcode, ký bản build và iPhone thật để kiểm tra luồng video. Dự kiến dùng TestFlight cho beta. Bản xem qua Brave hoặc LAN chỉ phục vụ duyệt UI. Xem [hướng dẫn phát hành Flutter cho iOS](https://docs.flutter.dev/deployment/ios).
- **Android** chuẩn bị ký Android App Bundle và xác định loại tài khoản Play Console. Theo [Google Play](https://support.google.com/googleplay/android-developer/answer/14151465?hl=en), tài khoản cá nhân tạo sau 13/11/2023 phải có ít nhất 12 người tham gia thử nghiệm kín liên tục tối thiểu 14 ngày trước khi xin quyền phát hành production. Xác nhận lại quy định và trạng thái tài khoản khi lập lịch. Xem [hướng dẫn phát hành Flutter cho Android](https://docs.flutter.dev/deployment/android).
- **Hai nền tảng** cần đối chiếu bản build với cấu hình backend, kiểm tra đăng nhập, khôi phục và xóa tài khoản theo S007/S013, quyền truy cập video và giao dịch theo S014. Ghi rõ môi trường và kết quả trên từng nền tảng.

## 4. Acceptance tests
| Test ID | Given | When | Then |
|---|---|---|---|
| S015-T01 | Release profile trong ARCHITECTURE | Run Locust suite | Đạt SLO hoặc báo blocker, không đánh dấu pass giả |
| S015-T02 | Holdout có HLV gắn nhãn | Evaluate | Có metrics, sample size, CI/uncertainty; chỉ bật claims đã duyệt |
| S015-T03 | Android/iOS release build | Smoke flows | Thiết bị thực nghiệm có evidence; không tuyên bố iOS pass nếu chưa chạy |
| S015-T04 | Build MVP với S027/S028 và catalog + rubric đã được HLV duyệt (không dùng bản tổng hợp) | Chạy vòng Analyze → Train → Retry → Final Challenge, kèm retry kỹ thuật và yêu cầu xóa dữ liệu | Session dựng từ analysis thật; mọi lần nộp được chấm hoặc `insufficient_data`; không charge đôi khi retry kỹ thuật; xóa thu hồi session, attempt và dữ liệu dẫn xuất; Final Challenge không bịa tiến bộ. Thiếu catalog hoặc rubric được duyệt => BLOCKED, không pass giả |

## 5. Nghiệm thu và bàn giao
- Nếu SPEC có thay đổi UI, cung cấp screenshots và hướng dẫn preview, rồi chờ owner duyệt trước DONE theo [UI-REVIEW](../UI-REVIEW.md).
- Test cases trên phải có test tự động khi khả thi, hoặc quy trình kiểm tra thủ công lặp lại được với fixture và bằng chứng; lỗi/thiếu điều kiện ghi BLOCKED, không đánh dấu pass giả.
- Ghi lệnh chạy, môi trường, commit, kết quả thật, log đã loại PII, screenshots/metrics phù hợp tại `tests/evidence/SPEC-015/` (không commit video riêng tư).
- Kiểm tra regressions của các SPEC phụ thuộc; cập nhật [STATUS](../STATUS.md). Nếu đổi contract, scope, dependency, privacy hoặc mục tiêu hiệu năng, tạo ADR trước khi triển khai.
- Chỉ chuyển DONE sau khi acceptance đạt và owner duyệt; nếu chưa đủ dữ liệu/model/license, giữ feature flag tắt.
