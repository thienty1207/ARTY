# Mẫu báo cáo độ chính xác trên video thật

Chép file này vào `arty-private` rồi điền; bản đã điền chỉ vào Git khi mọi số là số tổng hợp và Owner đã đọc lại từng dòng. Số lấy từ `dataset check` và `dataset evaluate` ([bước 15–16](PILOT-GUIDE.md#15-ghép-thành-một-bộ)). Chưa đo thì ghi `NOT EVALUATED` kèm lý do, không ghi 0.

**Trạng thái hiện nay: NOT EVALUATED.** Chưa có clip nào do người gán nhãn.

| | |
|---|---|
| Ngày, commit | |
| Model và bản engine (`predicted_by`) | |
| Cách chấm (`evaluation_method`) | |
| Ngưỡng so hai người, chốt ngày | |

## Dữ liệu

| | Số | Lấy từ |
|---|---|---|
| Video | | `check`: `licensed_or_owned_video` |
| Cú sút khác nhau | | `check`: `video_shot_groups` |
| Nguồn độc lập | | `check`: `independent_sources` |
| Số người thực hiện khác nhau | | bảng ngoài repo; công cụ **không đếm được người** |
| Có quyền sử dụng (đã ký) | | bảng ngoài repo |
| Nguồn chấm được: góc; pha; chân sút; người thực hiện | | `evaluate`: `samples` → `sources_eligible` của từng nhóm |
| Do người gán nhãn | | `check`: `video_labelled_by_people` |
| Có nhãn người thực hiện | | `check`: `items_with_performer_marks` → `real` |
| HLV đã duyệt | | `check`: `video_coach_reviewed` |
| Không thống nhất | | `check`: `by_status` → `disputed` |

**Trước khi đưa số nào ra ngoài `arty-private`:**

- Đếm số người khác nhau đứng sau số đó. Dưới mức tối thiểu trong [mẫu đồng ý](CONSENT-FORM.md) (Owner chưa chốt) thì không công bố: nhiều cú sút của một người vẫn là kết quả của riêng người đó.
- Bỏ các dòng "lớn nhất": số lớn nhất luôn là của một người.
- Không công bố hai bản khác nhau một clip.

## Hai người gán nhãn lệch nhau

**Bảng này chỉ ở trong `arty-private`: xóa nó trước khi đưa báo cáo vào Git**, vì mỗi dòng nói về một người. Bảng chia theo điều kiện ở dưới cũng vậy khi một nhóm chỉ có một clip.

Ghi lại từng cặp đã so, để biết đúng bản nào đã vào bộ dữ liệu. Độ lệch là số lớn nhất ở `difference` trong `*.comparison.json`.

| Clip | Bản của A, bản của B | Kết quả | Mốc lệch nhất (ms) | Góc lệch nhất (độ) | Người thực hiện: kết quả, phần chung nhỏ nhất |
|---|---|---|---|---|---|
| | v…, v… | | | | |

## Engine so với nhãn

Lấy từ phần `human` (và `coach` nếu có), mục `all`. Không cộng hai phần. Không đưa phần `synthetic`, `composed` hay `practice` vào đây.

| | Giá trị | Tử / mẫu |
|---|---|---|
| Góc: MAE | | |
| Góc: trung vị | | |
| Góc: P90 / P95 | | |
| Góc: lớn nhất (chỉ xem trong `arty-private`) | | |
| Đưa ra số nhưng sai quá mức | | |
| Thiếu số ở khung có nhãn | | |
| Mốc giai đoạn: MAE (ms) | | |
| Giai đoạn bỏ lỡ | | |
| Sai chân sút | | |
| Không xác định chân sút | | |
| Tỷ lệ `unknown` | | |
| Khung hình có một người | | |

Mốc hết vung chân và bắt đầu kết thúc động tác: engine lấy lúc cổ chân nhanh nhất, người gán lấy lúc chạm bóng. Ghi rõ điều này cạnh sai số mốc.

P90 và P95 cần nhiều mẫu: dưới 20 phép đo thì ghi số phép đo thay cho phân vị.

**Không chấm:**

- Chạm bóng: engine không tự đoán; mốc của người dùng là dữ liệu vào.
- Chân do người dùng khai (`given_by_user`) và mốc pha lấy từ chạm bóng (`phase_boundaries_from_user_mark`).

## Engine có theo đúng người không

Từ `subject` của phần `human` (hoặc `coach`). `NOT EVALUATED` thì chép lý do. Phép so là thử nghiệm (`arty.performer_match`), chưa ai duyệt; [định nghĩa](../../evidence/SPEC-003/subject/prompt16-performer-contract.md#5-chỉ-số).

| | Giá trị | Tử / mẫu |
|---|---|---|
| **Đúng người, trên mọi nhãn thấy người** (`end_to_end_subject_coverage`) | | |
| Nhãn gặp được khung hình (`frame_match_coverage`) | | |
| Nhãn được phân xử (`judgement_coverage`) | | |
| Nhãn không có kết quả của engine (`missing_prediction`) | | |
| Đúng người, theo khung hình đã chấm | | |
| Nhầm người, theo khung hình đã chấm | | |
| Nhầm người mà vẫn đưa số đo | | |
| Đúng người mà không đưa số đo | | |
| Mất dấu; nhiều người | | |
| Không phân xử được (`undecided`) | | |
| Clip có ít nhất một khung nhầm | | |
| Nguồn độc lập có ít nhất một clip nhầm | | |
| Số lần đổi người (mức tối thiểu) | | |

Luôn ghi bốn dòng đầu và `undecided` cạnh hai dòng "theo khung hình đã chấm": hai dòng đó chỉ tính trên khung hình phân xử được. `conditional_subject_coverage` cũng vậy, đừng ghi nó một mình.

## Chia theo điều kiện

Từ `by_fps`, `by_orientation`, `by_condition`. Ghi số clip bên cạnh mỗi số.

| Nhóm | Clip | Góc MAE | Thiếu số |
|---|---|---|---|
| | | | |

## Kết luận được phép

- Dưới 20 nguồn chấm được **của chính chỉ số đó** (`few_sources`): số chỉ mô tả những clip này. Không viết "ARTY chính xác X%".
- Bộ 3–5 cú sút chỉ trả lời: quy trình có chạy được không, và lỗi lớn nhất nằm ở đâu.
- Ngưỡng đạt do HLV đặt **trước** khi đo. Chưa có ngưỡng thì không ghi đạt hay không đạt.
