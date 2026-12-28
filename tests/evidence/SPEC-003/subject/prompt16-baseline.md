# Số nền của Prompt 15, đếm lại

28/12/2026 · Prompt 16B, trước khi sửa mã. Dữ liệu mô phỏng: clip ghép từ ba cảnh có giấy phép. **Không số nào ở đây là độ chính xác ngoài đời.**

**Cách đếm.** Đọc số thô của từng clip trong [`prompt15-video.json`](prompt15-video.json) (`frames`, `one_pose`, `on`, `engine_measurements`, `withhold`, `switches`, `size_ratio`), tự phân loại theo [tiêu chí viết trước](prompt15-criteria-video.json), rồi mới so với nhãn `truth` đã lưu. Mã đếm viết riêng, không gọi mã của Prompt 15. Cả 228 clip ghép có cùng phân loại.

238 lượt chạy = 228 clip ghép (Lite 198, Full 30) + 10 lượt trên năm clip gốc (không có đáp án, không vào tỷ lệ nào).

| Clip ghép | Lite | Full |
|---|---:|---:|
| Nhóm "có người khác" | 152 | 20 |
| Không có khung hình một người nào | **73** | 8 |
| Bám sai người | **73** | 12 |
| Đúng người | 6 | 0 |
| Bám sai, engine vẫn đưa số đo | 49/73 | 7/12 |
| Như trên, có thêm bản kiểm tra | 34/73 | 5/12 |
| Bám ổn định người khác gần suốt clip | 11/56 | 2/7 |
| Trong đó engine đưa số đo; có thêm bản kiểm tra | 11; 10 | 2; 2 |
| Có đổi người; bị giữ lại | 9; 7 | 1; 1 |
| Nhóm quay xa, đúng người và đủ lớn; bị giữ lại | 15; 10 | 3; 3 |
| Khung một người nằm đúng người: quay xa | 850/850 | 230/230 |
| Khung một người nằm đúng người: có người khác | 306/2.394 | 9/400 |

**Hai nhóm cùng 73 clip là hai nhóm khác nhau.** 152 = 73 + 73 + 6, không clip nào ở cả hai. Nhóm thứ nhất không có khung hình một người nào, nên không nói được là bám đúng hay sai; nhóm thứ hai có, và quá 10 % số khung đó nằm trên người khác. Số trùng nhau là ngẫu nhiên.

- **Người khác to gấp đôi:** 53 clip bám sai, engine nhận 37, còn 29 khi có bản kiểm tra. **Cùng cỡ:** 20 clip, nhận 12, còn 5.
- **Hai clip đổi người vẫn lọt:** `portrait-0.3-x1`, kiểu `takeover-right` và `stays-right`, hai người cùng cỡ.
- **10 clip quay xa bị giữ lại oan:** engine cũng không có số đo nào ở cả 10, nên bản kiểm tra không làm mất kết quả nào.

**`arty.subject_check` v0 và v1.** v0 là bản đầu của Prompt 15C. v1 sửa một lỗ hổng: cú nhảy một khung hình. Đếm lại trên cùng các tư thế đã lưu thì mọi tỷ lệ giữ nguyên, chỉ ba clip Lite có thêm lý do ([chi tiết](prompt15-subject.md#phiên-bản-1-sửa-lỗi-p15-09)). Bản hiện hành là v1; [ADR-031](../../../../docs/DECISIONS.md#adr-031) viết lúc còn v0 và nay có ghi chú. File bằng chứng cũ không bị sửa.
