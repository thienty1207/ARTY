# Mẫu báo cáo độ chính xác trên video thật

Chép file này vào `arty-private` rồi điền; bản đã điền chỉ vào Git khi mọi số là số tổng hợp và Owner đã đọc lại từng dòng. Số lấy từ `dataset check` và `dataset evaluate` ([bước 15–16](PILOT-GUIDE.md#15-ghép-thành-một-bộ)). Chưa đo thì ghi `NOT EVALUATED` kèm lý do, không ghi 0.

**Trạng thái hiện nay: NOT EVALUATED.** Chưa có clip nào do người gán nhãn.

| | |
|---|---|
| Ngày, commit | |
| Model và bản engine (`predicted_by`) | |
| Ngưỡng so hai người, chốt ngày | |

## Dữ liệu

| | Số | Lấy từ |
|---|---|---|
| Video | | `check`: `licensed_or_owned_video` |
| Cú sút khác nhau | | `check`: `video_shot_groups` |
| Có quyền sử dụng (đã ký) | | bảng ngoài repo |
| Do người gán nhãn | | `check`: `video_labelled_by_people` |
| HLV đã duyệt | | `check`: `video_coach_reviewed` |
| Không thống nhất | | `check`: `by_status` → `disputed` |

## Hai người gán nhãn lệch nhau

**Bảng này chỉ ở trong `arty-private`: xóa nó trước khi đưa báo cáo vào Git**, vì mỗi dòng nói về một người. Bảng chia theo điều kiện ở dưới cũng vậy khi một nhóm chỉ có một clip.

Ghi lại từng cặp đã so, để biết đúng bản nào đã vào bộ dữ liệu. Độ lệch là số lớn nhất ở `difference` trong `*.comparison.json`.

| Clip | Bản của A, bản của B | Kết quả | Mốc lệch nhất (ms) | Góc lệch nhất (độ) |
|---|---|---|---|---|
| | v…, v… | | | |

## Engine so với nhãn

Lấy từ phần `human` (và `coach` nếu có), mục `all`. Không cộng hai phần. Không đưa phần `synthetic` vào đây.

| | Giá trị | Tử / mẫu |
|---|---|---|
| Góc: MAE | | |
| Góc: trung vị | | |
| Góc: P90 / P95 | | |
| Góc: lớn nhất | | |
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
- Bám đúng người: chưa có nhãn nào nói ai là người thực hiện ([ADR-031](../../../docs/DECISIONS.md#adr-031)).

## Chia theo điều kiện

Từ `by_fps`, `by_orientation`, `by_condition`. Ghi số clip bên cạnh mỗi số.

| Nhóm | Clip | Góc MAE | Thiếu số |
|---|---|---|---|
| | | | |

## Kết luận được phép

- Dưới 20 cú sút khác nhau: các số chỉ mô tả những clip này. Không viết "ARTY chính xác X%".
- Bộ 3–5 cú sút chỉ trả lời: quy trình có chạy được không, và lỗi lớn nhất nằm ở đâu.
- Ngưỡng đạt do HLV đặt **trước** khi đo. Chưa có ngưỡng thì không ghi đạt hay không đạt.
