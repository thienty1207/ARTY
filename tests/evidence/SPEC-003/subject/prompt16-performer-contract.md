# Nhãn người thực hiện: hợp đồng và định nghĩa chỉ số

28/12/2026 · Prompt 16B · **viết trước khi có mã và trước mọi kết quả.** Thay đổi về sau ghi ở [cuối trang](#thay-đổi-sau-khi-viết), không sửa lặng lẽ. Phần được duyệt: [ADR-031 (a), (b)](../../../../docs/DECISIONS.md#adr-031). Không có ngưỡng nào ở đây được HLV hay Owner duyệt cho sản phẩm.

Trong mã, người thực hiện là `performer`. Chữ `subject` đã có nghĩa khác trong bộ dữ liệu (`annotation.subject` là file mà nhãn được làm trên đó).

## 1. Vì sao lên phiên bản 3

`arty.evaluation_dataset` từ chối mọi trường lạ. Thêm trường vào phiên bản 2 thì bản đọc cũ báo lỗi ở một file vẫn tự nhận là phiên bản 2. Vì vậy:

- Công cụ **ghi** phiên bản 3, **đọc** cả 2 và 3. File phiên bản 2 không bị sửa, không được thêm nhãn.
- Phiên bản 2 mà có nội dung chỉ có ở phiên bản 3 thì bị từ chối.
- Phiên bản 1 vẫn bị từ chối như trước.

## 2. Trường mới

| Chỗ | Trường | Nghĩa |
|---|---|---|
| `reference.performer` | `method_version` = 1, `marks` (ít nhất một, thời điểm tăng dần, không trùng) | null: không ai nói về người thực hiện |
| một `mark` | `time_ms` | PTS của một khung hình có thật, tính từ khung đầu |
| | `state` | `visible`; `hidden` (bị che hết); `outside` (ra khỏi hình); `unknown` (không xác định được) |
| | `box`: `left`, `top`, `right`, `bottom` | chỉ khi `visible`. Bao **phần nhìn thấy** của người đó, không đoán phần bị che. 0–1 trên hình đã dựng thẳng (`display_normalized`) |
| | `uncertainty_px` | chỉ khi `visible`. Mỗi cạnh có thể lệch bao nhiêu điểm ảnh của hình hiển thị |
| | `occluded`, `truncated`, `overlapped` | chỉ khi `visible`, phải trả lời có hoặc không: có phần cơ thể bị vật hay người che; có phần cơ thể nằm ngoài hình; có **người khác** nằm trong khung |
| `item.made_from` | danh sách `shot_group` khác có hình trong clip này | chỉ clip ghép |
| `source.type` | thêm `composed_footage` | clip do chương trình dựng từ cảnh có giấy phép |
| `annotation.method` | thêm `manual_boxes` | nhãn chỉ có khung người, không có điểm khớp hay mốc thời gian |

Bị từ chối: tọa độ ngoài 0–1, NaN, vô cực, khung hẹp hơn 1 điểm ảnh, thời điểm ngoài clip hoặc trùng, khung có ở trạng thái khác `visible`, `truncated` mà khung cách mọi mép hình hơn `uncertainty_px`. Công cụ không tự sửa giá trị sai.

Không lưu tên, danh tính hay đặc điểm khuôn mặt.

## 3. Loại nguồn và phần của báo cáo

Các phần không bao giờ cộng vào nhau.

| Phần | Ai làm nhãn | Hình từ đâu | Nói được gì về video thật |
|---|---|---|---|
| `synthetic` | bộ sinh | tư thế hoặc video do chương trình vẽ | Không |
| `composed` | bộ sinh (biết chỗ đã đặt người) | cảnh có giấy phép được ghép, thu nhỏ | Không |
| `practice` | người | video vẽ hoặc clip ghép | Không: chỉ để tập công cụ |
| `human` | người | cảnh quay thật | Có, trong giới hạn số cú sút |
| `coach` | người, HLV duyệt | cảnh quay thật | Có, trong giới hạn số cú sút |

Đây cũng là cách xử lý `synthetic_mismatch` còn lại từ 16A: clip vẽ có nhãn người được nhận và vào `practice`. Cảnh quay thật mang nhãn bộ sinh, hoặc tư thế vẽ mang nhãn người, vẫn bị từ chối.

**Nguồn độc lập.** Hai mục cùng nguồn khi chung `shot_group`, hoặc nối với nhau qua `made_from`. Một nguồn không được nằm ở cả `tuning` và `holdout`. Lời nhắc "dưới 20" tính theo số nguồn độc lập.

## 4. Một khung hình được chấm thế nào

Chỉ chấm ở thời điểm có nhãn. Không nội suy giữa hai nhãn. Khung của engine khớp khi lệch không quá 1 ms.

| Nhãn | Engine trả về | Kết quả |
|---|---|---|
| `unknown` | bất kỳ | không chấm |
| bất kỳ | không có khung hình ở thời điểm đó | `without_frame`, không chấm |
| `visible` | không có ai | `lost` |
| `visible` | nhiều người | `several` |
| `visible` | một người | `correct`, `wrong` hoặc `undecided` |
| `hidden`, `outside` | không có ai | `rightly_empty` |
| `hidden`, `outside` | nhiều người | `several` |
| `hidden`, `outside` | một người | `wrong_while_absent` |

**Một tư thế có nằm trên người thực hiện không** (`arty.performer_match`, thử nghiệm). Ba phép đo được tính và so với nhau trên hình vẽ có đáp án: tỷ lệ điểm khớp dùng được nằm trong khung (nới ra bằng `uncertainty_px`), IoU giữa hình bao của điểm khớp và khung, khoảng cách tâm chia cho chiều cao khung. Quy tắc:

- Quá ít điểm khớp dùng được: `undecided`.
- Gần như mọi điểm ở ngoài khung: `wrong`, kể cả khi `overlapped`.
- Gần như mọi điểm ở trong khung, cỡ người hợp với khung và không `overlapped`: `correct`.
- Còn lại, gồm cả hai người đứng chồng lên nhau hoặc một người nhỏ hẳn nằm trong khung: `undecided`. Khung trùng nhiều không chứng minh đó là cùng một người.

Các giới hạn số được chọn và ghi lý do trong mã; đó là giới hạn của phép thử, không phải ngưỡng sản phẩm.

## 5. Chỉ số

Gọi V là số nhãn `visible` có khung hình tương ứng; "đã chấm" là `correct` + `wrong`. Mẫu số bằng 0 thì giá trị là null kèm lý do, không phải 0.

**Theo khung hình có nhãn** (đơn vị: khung hình)

| Chỉ số | Tử số | Mẫu số |
|---|---|---|
| `correct_subject_tracking` | `correct` | đã chấm |
| `wrong_subject_tracking` | `wrong` | đã chấm |
| `wrong_while_absent` | `wrong_while_absent` | nhãn `hidden`, `outside` có khung hình |
| `wrong_subject_accepted` | khung `wrong` hoặc `wrong_while_absent` mà engine đưa ra ít nhất một góc | `wrong` + `wrong_while_absent` |
| `wrong_subject_withheld` | như trên nhưng không có góc nào | `wrong` + `wrong_while_absent` |
| `correct_subject_rejected` | khung `correct` mà engine không đưa ra góc nào | `correct` |
| `lost_tracking` | `lost` | V |
| `abstention` | `several` ở nhãn `visible` | V |
| `undecided` | `undecided` (giới hạn của phép chấm, không phải của engine) | V |
| `subject_coverage` (từ cách chấm phiên bản 2: `conditional_subject_coverage`) | `correct` | V |

**Theo clip** (đơn vị: clip có ít nhất một khung đã chấm hoặc `wrong_while_absent`)

| Chỉ số | Tử số | Mẫu số |
|---|---|---|
| `clips_all_correct`, `clips_any_wrong`, `clips_all_wrong` | clip có mọi, ít nhất một, mọi khung như tên gọi | clip được chấm |
| `wrong_clips_accepted` | clip có khung sai mà engine đưa ra ít nhất một số đo (`measured`) | clip có khung sai |
| `correct_clips_rejected` | clip đúng hết mà engine không đưa ra số đo nào | clip đúng hết |
| `subject_switches` | số lần đổi giữa đúng và sai ở hai khung đã chấm liền nhau | không có mẫu số; là **mức tối thiểu**, vì giữa hai nhãn có thể đổi nhiều lần |
| `tracking_consistency` | cặp khung đã chấm liền nhau, cả hai đúng | số cặp |
| `reacquisition` | lần bám lại đúng ở nhãn đã chấm đầu tiên sau khi mất | số lần đang đúng thì mất (nhãn `hidden`, `outside`, hoặc `lost`, `several`) và sau đó còn nhãn đã chấm |

**Theo nguồn độc lập** (đơn vị: nguồn): số nguồn có ít nhất một clip sai trên số nguồn được chấm. Nhiều bản cắt của một cú sút là một.

Thiếu nhãn người thực hiện: cả khối là `NOT EVALUATED` với lý do; các chỉ số cũ (góc, pha, chân sút) vẫn được tính.

## 6. Công cụ gán nhãn và so sánh

- Trang gợi ý một bộ khung hình cố định, tính chỉ từ thời gian của clip, để hai người đánh dấu cùng khung mà không nhìn nhãn của nhau.
- Bản nháp và bản xuất lên phiên bản 2. Bản phiên bản 1 vẫn đọc được: nháp cũ mở ra với phần người thực hiện để trống; bản xuất cũ được kiểm theo quy tắc cũ.
- So sánh từng khung hình cả hai người đã đánh dấu: trạng thái, ba câu hỏi, và IoU so với giới hạn người chạy tự nêu. Khung hình chỉ một người đánh dấu, hoặc `unknown`: `not_compared`. Không có khung chung nào: `insufficient_data`. Kết quả giống nhau khi đổi A và B.
- Nhãn `disputed` không bao giờ được chấm.

## Thay đổi sau khi viết

28/12/2026, sau khi cài hợp đồng (gói A), trước khi có mã tính chỉ số:

- `manual_boxes` chỉ chứa khung người; có thêm mốc, góc hay chân sút thì dùng `manual_times` hoặc `manual_points`.
- Nhãn chỉ toàn `unknown` không được tính là một nhãn. Đi cùng câu trả lời khác thì được giữ.
- `uncertainty_px` không lớn hơn cạnh dài của hình.
- Clip ghép không khai `made_from` vẫn được nhận (có thể chỉ gồm một cảnh), nhưng `check` liệt kê để người xem lại, vì có thể thiếu một nguồn.
- Bộ dữ liệu không có danh sách khung hình, nên việc mốc nằm đúng khung có thật do công cụ gán nhãn kiểm khi lưu, và `evaluate` đếm riêng nhãn không có khung tương ứng.

Sau khi cài chỉ số (gói B). Làm rõ câu chữ, không đổi định nghĩa theo kết quả:

- Nhãn `hidden` hoặc `outside` là một lần mất người, kể cả khi không có khung hình của engine ở thời điểm đó.
- Clip "có khung sai" tính cả `wrong_while_absent`.
- Chỉ số theo nguồn độc lập tên là `sources_any_wrong`.
- Lần mất mà sau đó không còn nhãn đã chấm được đếm riêng, không nằm trong mẫu số của `reacquisition`. Thời gian bám lại là mức **tối đa**.
- Giới hạn của phép chấm và lý do nằm trong `backend/app/tools/performer.py`; tình huống vẽ và đáp án viết trước ở [`prompt16-match-criteria.json`](prompt16-match-criteria.json), số đo ở [`prompt16-match.json`](prompt16-match.json).

Sau khi cài công cụ, so sánh và sau hai lượt kiểm chứng độc lập (gói C–F). Làm rõ chỗ trang này còn bỏ ngỏ:

- So sánh có bốn kết quả cho phần người thực hiện. `agreed` cần ít nhất một khung cả hai cùng thấy người đó và không có bất đồng. Hai người chỉ cùng nói `hidden` hoặc `outside`: `insufficient_data` (`never_seen_by_both`), vì chưa khung nào cho biết họ nói về cùng một người. Không ai đánh dấu: `not_labelled`, không ảnh hưởng tới các phần khác.
- Hai khung không chung phần nào luôn là `disputed`, dù giới hạn đặt thấp tới đâu.
- Khi một bản có đánh dấu mà người chạy không nêu giới hạn: từ chối với `performer_limit_missing`.
- Giới hạn cỡ người của phép chấm (mục 4) là tỷ lệ so với cạnh dài của khung, không phải so với chiều cao của người thực hiện. Người khác giơ tay, hoặc người thực hiện đang cúi, làm một người nhỏ hơn 0,58 lần vẫn lọt: trên hình vẽ là từ khoảng 0,28 lần (P16-17). Chỉ xảy ra khi câu `overlapped` bị trả lời sai; trả lời đúng thì 0 trên 120.000 tư thế vẽ của người khác được chấm đúng.
- Tên `shot_group` được so sau khi bỏ khác biệt về chữ hoa, khoảng trắng, ký tự ẩn và cách gõ dấu (P16-18, P16-19).
- Mọi kết quả so sánh khác `agreed`, kể cả `insufficient_data` và `not_compared`, đều ghi nhãn của cả hai người thành `disputed`. Trước đây chỉ `disputed` mới ghi, nên clip chưa so được vẫn có thể được chấm như đã đồng thuận.
- So sánh xong thì các file `*.disputed.dataset.json` của lần trước trong thư mục `--out` bị xóa, chỉ với đúng clip đó và đúng hai người đó, ở mọi phiên bản. Lần chạy bị từ chối không xóa gì.
- `check` và `evaluate` xóa báo cáo cũ ở `--out` trước khi đếm số bộ dữ liệu được đưa vào, nên lệnh gõ thừa một bộ dữ liệu cũng không để lại báo cáo cũ.
