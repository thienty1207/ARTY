# Phép chấm phiên bản 2: ghép khung hình, độ bao phủ, số nguồn

28/12/2026 · Prompt 16C, W30–W32 · **viết trước khi sửa mã.** Bổ sung [hợp đồng nhãn người thực hiện](prompt16-performer-contract.md), không thay trang đó. Thay đổi về sau ghi ở [cuối trang](#thay-đổi-sau-khi-viết).

**Phiên bản.** Báo cáo của `evaluate` có thêm `evaluation_method`: `arty.dataset_evaluation`, phiên bản 2. Báo cáo không có trường này là phiên bản 1 (tới Prompt 16B); không sửa, không tính lại dưới tên cũ. Phép so tư thế với khung người, `arty.performer_match`, vẫn là phiên bản 1: luật và giới hạn không đổi. Dung sai ghép vẫn là 1 ms.

## 1. Ghép nhãn với khung hình (W30)

**Một câu hỏi** là: phần người thực hiện của một clip; hoặc một góc (`metric_id`) của một clip. Trong một câu hỏi, mỗi khung hình của engine trả lời nhiều nhất một nhãn. Hai câu hỏi khác nhau được dùng chung khung hình: nhiều góc ở cùng một khung là hợp lệ.

Theo thứ tự:

1. Nhãn có thời điểm bằng đúng PTS của một khung thì lấy khung đó.
2. Nhãn còn lại xét các khung lệch đúng 1 ms:
   - không có khung nào: `without_frame`;
   - có đúng một khung chưa ai lấy ở bước 1, và không nhãn nào khác còn lại cũng với tới khung đó: lấy khung đó;
   - mọi trường hợp khác (khung đã bị nhãn khớp đúng lấy, hai khung cách đều, hai nhãn tranh một khung): `ambiguous_frame`. Có khung ở gần nhưng không nói được là của nhãn nào, nên không chấm.

Nhãn `unknown` vẫn tham gia ghép, vì nó cũng nói về một khung có thật; nó chỉ không được chấm. Kết quả không phụ thuộc thứ tự nhãn hay thứ tự clip. Không nội suy, không tăng dung sai, không bỏ nhãn nào mà không đếm.

Số lần đổi người, độ liền mạch và lần bám lại tính trên các nhãn đã ghép như trên. `ambiguous_frame` được xử lý như `without_frame`: không chấm, không phải là một lần mất người, trừ khi nhãn là `hidden` hoặc `outside`.

Mốc pha và mốc chạm bóng so theo thời gian, không theo khung hình, nên không đổi.

## 2. Độ bao phủ (W31)

Kết quả của một nhãn có thêm `ambiguous_frame` và `without_prediction` (clip có nhãn nhưng không có kết quả của engine).

Gọi **C** là mọi nhãn `visible`, `hidden`, `outside`; **S** là mọi nhãn `visible`; **V** là nhãn `visible` ghép được khung hình. C và S tính cả clip không có kết quả của engine.

| Chỉ số, trong khối `coverage` | Tử số | Mẫu số |
|---|---|---|
| `frame_match_coverage` | nhãn ghép được khung hình | C |
| `missing_frame` | `without_frame` | C |
| `ambiguous_frame` | `ambiguous_frame` | C |
| `missing_prediction` | `without_prediction` | C |
| `judgement_coverage` | `correct` + `wrong` | S |
| `conditional_subject_coverage` | `correct` | V |
| `end_to_end_subject_coverage` | `correct` | S |

- Bốn dòng đầu cộng lại bằng C.
- `conditional_subject_coverage` là `subject_coverage` của phiên bản 1, giữ nguyên định nghĩa, đổi tên để không ai đọc nó là độ bao phủ của cả clip.
- **Không dùng `conditional_subject_coverage` một mình.** Ví dụ 8 nhãn, engine chỉ có 1 khung và đúng: 1/1 có điều kiện, 1/8 đầu cuối.
- Mẫu số bằng 0: null kèm lý do. Tử số bằng 0 trên mẫu số khác 0 là số 0 thật.
- Khối `coverage` có mặt mỗi khi có nhãn người thực hiện, kể cả khi khối `subject` là `NOT EVALUATED`.

Lý do `NOT EVALUATED` của khối `subject`: `no_performer_label`, `only_unknown_labels`, `no_prediction`, `no_label_met_a_frame`.

| Tình huống | Đọc ở đâu |
|---|---|
| Không có nhãn | `no_performer_label` |
| Người gán không xác định được | `outcomes.unknown` |
| Cả clip không có kết quả | `without_prediction`, `missing_prediction` |
| Không có khung ở thời điểm đó | `without_frame`, `missing_frame` |
| Engine mất dấu | `lost` |
| Engine thấy nhiều người | `several`, chỉ số `abstention` |
| Phép chấm không đủ bằng chứng | `undecided` |
| Bám sai người | `wrong`, `wrong_while_absent` |
| Bám đúng, không ra số đo | `correct_subject_rejected` |

## 3. Số nguồn của từng chỉ số (W32)

"Nguồn" là nguồn độc lập như [hợp đồng nhãn, mục 3](prompt16-performer-contract.md#3-loại-nguồn-và-phần-của-báo-cáo): nối qua `shot_group` và `made_from`.

**Mỗi tỷ lệ và mỗi phân bố sai số** có thêm `sources`, số nguồn góp vào mẫu số của chính nó, và `few_sources`, đúng khi số đó dưới 20. `subject_switches` đếm nguồn có ít nhất một cặp khung đã chấm.

**Mỗi nhóm chỉ số** có khối `sample`:

| Trường | Nghĩa |
|---|---|
| `sources_in_dataset` | mọi nguồn trong file bộ dữ liệu |
| `sources_labelled` | nguồn có nhãn của nhóm này, trong phần đang báo cáo (phần, split, điều kiện...) |
| `sources_predicted` | trong số đó, nguồn có một clip có nhãn của nhóm này và có kết quả của engine |
| `sources_eligible` | trong số đó, nguồn có ít nhất một nhãn của nhóm này gặp được câu trả lời để chấm |

| Nhóm | Có nhãn khi | Đủ điều kiện khi |
|---|---|---|
| `angles` | có nhãn góc | một nhãn góc ghép được khung hình |
| `phases` | có nhãn pha | có ít nhất một pha được xét |
| `kicking_side` | có nhãn chân sút | engine tự trả lời, không phải người dùng khai |
| `subject` | có nhãn `visible`, `hidden` hoặc `outside` | một nhãn ghép được khung hình |

`pose_coverage` và tỷ lệ số đo không cần nhãn, nên chỉ có `sources`.

Lời nhắc chung `note` nêu tên từng nhóm có nhãn mà `sources_eligible` dưới 20. Nhóm không có nhãn thì không nhắc. Con số 20 là quy ước đọc số của dự án: vượt 20 không chứng minh độ chính xác.

## 4. Bản đọc bộ dữ liệu

- File tự nhận phiên bản 2 mà có trường `performer` hoặc `made_from` thì bị từ chối (`version_mismatch`), kể cả khi giá trị là `null` hay `[]`: bản phiên bản 2 đã công bố từ chối mọi trường lạ.
- Tên `shot_group` không có ký tự nào nhìn thấy được thì bị từ chối (`shot_group_name`), cả trong `made_from`.
- Clip ghép phải có trường `made_from`. `[]` là lời khai "không có cảnh nào khác"; thiếu trường là chưa khai và bị từ chối (`made_from_missing`). `check` vẫn liệt kê các clip khai `[]`.

## Thay đổi sau khi viết

28/12/2026, sau khi QA viết test từ trang này, trước khi sửa mã. Làm rõ chỗ trang còn bỏ ngỏ:

- `evaluation_method` là `{"method": "arty.dataset_evaluation", "version": 2}`.
- Khối `sample` của mọi nhóm nằm chung trong `all.samples`, đủ bốn nhóm, kể cả nhóm không có nhãn (mọi số là 0). `subject.sample` là cùng khối với `samples.subject`.
- Nhãn góc có thêm `angle_labels.ambiguous_frame`.
- Phần có nhãn mà chưa nhãn nào được chấm vẫn là `NOT EVALUATED`, nhưng vẫn có khối `all` để thấy độ bao phủ và số nguồn.
- Nhãn `unknown` của clip không có kết quả vẫn là `unknown`.
- Chân sút: engine trả lời "không biết" vẫn là một câu trả lời, nên nguồn đó đủ điều kiện.
- Ký tự lấp chỗ như U+3164 không nhìn thấy được, dù Unicode xếp nó là chữ cái.

Sau khi sửa mã, trước lượt kiểm chứng độc lập:

- `subject.labels`, `labelled_clips` và `outcomes` tính cả clip không có kết quả của engine, để ba số khớp nhau. `items`, `angle_labels` và `kicking_side.labels` vẫn chỉ tính clip có kết quả; phần thiếu đọc ở `samples` và `without_prediction`.
- Chỉ có nhãn `unknown` và cũng không có kết quả: lý do là `only_unknown_labels`.
- Mọi tỷ lệ có mẫu số 0, kể cả của góc và pha, nay kèm `reason`.

Sau lượt kiểm chứng độc lập của QA (không đổi mã):

- File phiên bản 2 có `made_from` với tên cảnh, trên một clip không phải clip ghép, cũng bị từ chối, nhưng với lời báo của quy tắc `made_from` thay vì `version_mismatch`: quy tắc của từng mục chạy trước.
- Phần `NOT EVALUATED` có `all` nhưng không có các lát cắt `by_*`.
- `phases_that_should_not_exist` vẫn là chữ `not judged` khi không pha nào được xét, như phiên bản 1.

30/12/2026, sau lượt rà soát độc lập (P17-FIX-2, có đổi mã). Quy tắc về hai người gán là tạm thời, tới khi HLV duyệt quy trình gán nhãn:

- `delay_ms_upper_bound` là một phân bố, nên có `sources` và `few_sources` của riêng nó: số nguồn có ít nhất một lần engine theo lại được người sút. Trước đó chỉ `reacquisition` có. Ví dụ 25 nguồn mà 1 nguồn theo lại được: tỷ lệ có 25 nguồn, trung vị thời gian chỉ có 1 và `few_sources` là đúng. `evaluation_method` vẫn là phiên bản 2 vì chỉ thêm trường, không số nào đổi.
- `review` của báo cáo `evaluate` liệt kê thêm clip được chấm bằng nhãn của một người, mã `not_confirmed_by_a_second_person`. Nó dựa vào câu mà trang gán nhãn ghi vào `limits`; nhãn viết tay không có câu đó thì không bị liệt kê. Lệnh `check` không có mã này.
- File để chấm là `*.agreed.dataset.json` do `annotation.compare` ghi khi kết quả là `agreed`: giá trị của chính người đó, chỉ gồm nhãn cả hai cùng xét và không lệch quá ngưỡng. Hợp đồng bộ dữ liệu vẫn là phiên bản 3 và `status` vẫn là `human`. Báo cáo so sánh lên phiên bản 3, thêm dòng `occlusions`, `agreed_labels` và `open_disputes`. Còn một tranh chấp với người khác thì không ghi file `agreed`.
- Hai người cùng không đánh dấu đoạn bị che thì dòng `occlusions` là `agreed`, nhưng riêng dòng đó không làm cả clip thành `agreed`: trang không có câu trả lời "không bị che", nên danh sách trống không chứng tỏ đã có ai xem.
