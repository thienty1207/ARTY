# Mẫu đồng ý cho video chạy thử

**Bản nháp do agent soạn. Chưa được phép dùng để thu thập dữ liệu người thật.** Owner đã chốt định hướng ngày 28/12/2026 nhưng chưa duyệt chính mẫu này, và chưa có người có chuyên môn pháp lý nào xem. Bản đã ký giữ ngoài repo, không chụp hay chép vào Git.

Định hướng Owner đã chốt:

| Điểm | Quyết định |
|---|---|
| Thời hạn giữ | Tối đa 6 tháng từ ngày quay |
| Người chịu trách nhiệm xóa | Owner, theo [các chỗ phải xóa](PILOT-GUIDE.md#khi-có-người-rút-lại-đồng-ý) |
| Bản sao lưu | Không có trong pilot |
| Kết quả của riêng một người | Không công bố |
| Dữ liệu tạo ra từ video | Bảo vệ và xóa cùng video |
| Người khác nhận ra được trong hình | Cũng phải có sự đồng ý phù hợp |
| HLV xem video | Mặc định không; chỉ khi người tham gia đánh dấu ô riêng |
| Agent AI | Không được đọc video hay dữ liệu tạo ra từ video ([ADR-032](../../../docs/DECISIONS.md#adr-032)) |

Còn thiếu trước khi dùng được:

- Người có chuyên môn pháp lý xem mẫu, rồi Owner duyệt.
- [Tài khoản Windows riêng](../../../docs/agents/data-privacy.md#cách-ly-ở-mức-hệ-điều-hành) được tạo và thử. Chưa có nó thì câu "không gửi lên dịch vụ bên ngoài" bên dưới chưa giữ được chắc.
- Điền tên người giữ video và cách liên hệ.
- Owner quyết ba điểm mà lần soát bảo mật ngày 28/12/2026 nêu ra:
  - **Ô dùng hình ảnh** ở phần "Cho phép riêng" trái với "không công bố hình ảnh" và với việc xóa sau 6 tháng, vì hình đã công bố thì không thu lại được. Đề xuất: bỏ ô này trong pilot.
  - **"Số gộp của nhiều người"** cần một mức tối thiểu. 3–5 cú sút của một người vẫn là kết quả của riêng người đó. Đề xuất: không công bố số nào có dưới 5 người khác nhau.
  - **Bản ký và bảng nối mã** được giữ bao lâu. Mẫu chưa nói.
- Người có chuyên môn pháp lý cần xem thêm: hiệu lực của sự đồng ý và cách xác nhận tuổi, người đi ngang qua hình, việc giữ số gộp sau khi rút lại, trách nhiệm của HLV.

---

Tôi đồng ý cho ARTY dùng video quay tôi thực hiện động tác sút bóng, hoặc video có hình tôi khi người khác thực hiện.

| | |
|---|---|
| Mã clip | `pilot-__` |
| Ngày quay | |
| Tôi là | [ ] người thực hiện động tác   [ ] người khác có trong hình |
| Người giữ video | |

**Dùng để làm gì.** Đo xem phần mềm nhận tư thế của ARTY sai bao nhiêu so với người đánh dấu bằng tay, và có theo đúng người thực hiện khi trong hình có người khác không. Không dùng để chấm điểm hay nhận dạng tôi.

**Ai được xem.** Người giữ video và hai người đánh dấu. Huấn luyện viên chỉ được xem nếu tôi cho phép ở dưới. Video được xử lý trên máy của người giữ, không gửi lên dịch vụ bên ngoài và không cho phần mềm trợ lý AI đọc.

**Cho phép riêng** (để trống nghĩa là **không**):

- [ ] Một huấn luyện viên được xem video này để kiểm chứng chuyên môn, tại máy của người giữ, không nhận bản sao. Huấn luyện viên: ______________________
- [ ] ARTY được dùng hình ảnh trong video này cho: ______________________

**Kết quả được công bố.** Chỉ có số gộp của nhiều người, không có tên, hình ảnh hay tọa độ cơ thể. Kết quả tính riêng trên video của tôi không được công bố.

**Những gì được tạo ra từ video.** Ảnh từng khung hình; các điểm khớp và vùng quanh người do người đánh dấu ghi; tọa độ cơ thể và số đo do phần mềm tính; báo cáo của từng clip. Các thứ này được bảo vệ như video và xóa cùng video.

**Thời hạn.** Video và mọi thứ tạo ra từ video được giữ tới ngày ____/____/______, chậm nhất 6 tháng từ ngày quay, sau đó người giữ video xóa. Không có bản sao lưu nào.

**Rút lại.** Tôi có thể yêu cầu xóa video và mọi thứ tạo ra từ video bất cứ lúc nào, không cần nêu lý do. Liên hệ: ______________________. Số gộp của nhiều người đã tính trước đó có thể vẫn được giữ vì không nhận ra tôi.

Tôi từ 18 tuổi trở lên và là người có trong video.

Họ tên, chữ ký, ngày: ______________________
