# Nội dung hướng dẫn quay (đề xuất)

27/12/2026 · Prompt 15C, mục D5. **Chỉ là đề xuất, chưa có trong ứng dụng.** Đưa vào giao diện cần Owner duyệt theo [UI-REVIEW](../../../../docs/UI-REVIEW.md).

## Trước khi quay

| English | Tiếng Việt |
|---|---|
| Record one player at a time. | Mỗi video chỉ quay một người. |
| Keep other people out of the frame. | Không để người khác lọt vào hình. |
| Keep the whole body in view, head to feet. | Quay trọn người, từ đầu đến chân. |
| Move closer. The player should fill at least a third of the frame. | Lại gần hơn. Người sút nên chiếm ít nhất một phần ba khung hình. |
| Keep the phone still. | Giữ yên điện thoại. |
| Film the whole kick, from the run-up to the end of the swing. | Quay trọn cú sút, từ lúc chạy đà đến khi chân hết đà. |

## Khi không phân tích được

| Tình huống | English | Tiếng Việt |
|---|---|---|
| Nhiều người | We found more than one person. Trim the clip or record again with only the player in view. | Có nhiều người trong hình. Hãy cắt bớt video hoặc quay lại khi chỉ có người sút. |
| Người quá nhỏ | The player is too far away. Move closer and record again. | Người sút ở quá xa. Hãy lại gần và quay lại. |
| Đổi người | The person in view changed during the clip. Keep one player in the frame. | Người trong hình thay đổi giữa video. Hãy giữ một người trong khung hình. |
| Không thấy chân | We couldn't see both legs clearly. Try filming from the side. | Không thấy rõ hai chân. Hãy thử quay từ bên cạnh. |
| Không thấy ai | We couldn't find a person in this clip. Check the lighting and distance. | Không thấy người trong video. Hãy xem lại ánh sáng và khoảng cách. |

## Căn cứ và giới hạn

- "Một phần ba khung hình": trên clip thu nhỏ của người A, Lite thấy người ở mọi khung hình khi chiều cao từ 0,30 cạnh dài, nhưng chỉ 30/72 khung hình ở 0,20 ([số liệu](prompt15-subject.md#đứng-xa)). Đây là một người trong một cảnh, đã thu nhỏ bằng phần mềm; cần đo lại trên video quay xa thật.
- "Quay từ bên cạnh" dựa trên yêu cầu góc máy hiện có, chưa được HLV duyệt cho mọi bài tập.
- Không câu nào nói ứng dụng đã nhận đúng người. Hiện chưa có cách kiểm tra điều đó ([ADR-031](../../../../docs/DECISIONS.md#adr-031)).
