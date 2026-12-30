# SPEC-003 · hợp đồng dữ liệu `arty.pose_motion` v1

Bản chính nằm ở `tests/contract/` và không sao chép sang đây.

| File | Nội dung |
|---|---|
| [`pose_motion.v1.schema.json`](../../../contract/pose_motion.v1.schema.json) | JSON Schema sinh từ model Pydantic bằng `python -m app.tools.export_pose_contract`. Test so bản commit với bản sinh lại. |
| [`pose_motion.v1.example.json`](../../../contract/pose_motion.v1.example.json) | Ví dụ tổng hợp (adapter giả, hai clip cá nhân và tham chiếu, mỗi clip 3 frame). Không phải kết quả đo. |

Cấu trúc chính:

- `clips[].pose` (**PoseSequence**): `source` (`python_reference`, `android_native`, `fake`), model (id, variant, version, SHA-256, runtime), decoder (tên, codec, góc xoay, kích thước mã hóa), ngưỡng có version và nguồn, tọa độ chuẩn hóa theo khung đã xoay đúng hướng, `frames[]` (PTS gốc `source_pts_ms`, `pts_ms` tính từ frame đầu, trạng thái `pose`/`no_pose`/`multiple_people`/`no_timestamp`/`bad_timestamp`, 33 landmark `[x, y, z, visibility, presence]`, landmark không dùng được kèm lý do) và `coverage`.
- `clips[].motion` (**ClipMotion**): chân đá (nguồn: người dùng chọn hoặc suy từ chuyển động, hoặc `unknown`), mốc chạm bóng (`user_marked` hoặc `unknown`), `series` góc theo frame, `observations` (**MetricObservation**, `value` là `null` khi thiếu dữ liệu, không bao giờ là 0) và `phases` (**PhaseInterval**: bốn giai đoạn, mỗi giai đoạn `observed` hoặc `unknown` kèm lý do).

Lý do của một giai đoạn `unknown` khi clip được đo và đã biết chân sút (P17-AI-7; lý do của chân sút hoặc của clip bị từ chối được giữ nguyên và đứng trước):

| Lý do | Khi nào | Giai đoạn |
|---|---|---|
| `landmarks_unusable`, `insufficient_coverage` | không đủ điểm khớp để đo; `insufficient_coverage` cũng dùng cho riêng một giai đoạn thiếu khung | cả bốn, hoặc một |
| `no_kick_motion`, `unclear_kick_motion`, `multiple_actions` | không thấy cú đá, không rõ có phải cú đá không, hoặc có nhiều động tác | cả bốn |
| `unclear_kick_motion` | sau mốc, trước khi chân dừng, gối lại gập sâu và bàn chân lại nhanh như lúc đá: phần kết thúc sẽ kéo vào một động tác khác (P17-QA-6) | chỉ kết thúc |
| `contact_not_marked` | người dùng chưa đánh dấu chạm bóng và không có lý do nào ở trên | cả bốn |
| `contact_mark_conflicts_with_motion` | mốc không gần động tác đá nào (cả bốn); hoặc mốc không khớp thứ tự với các biên tìm được (chỉ vung chân và kết thúc) | cả bốn, hoặc hai |
| `no_approach_motion_observed`, `no_knee_flexion_observed`, `no_backswing_observed`, `no_motion_after_peak` | thiếu một biên của giai đoạn đó. Điểm gập gối sâu nhất và điểm bắt đầu gập cũng là thiếu khi khung thấy được góc gối gần nhất ở một trong hai phía cách điểm đó quá 100 ms | giai đoạn đó |

Android spike xuất đúng `PoseSequence` v1. Python đọc bằng `PoseSequence.model_validate_json` rồi chạy cùng engine tính góc và giai đoạn (`app.tools.pose_parity`). `VideoManifest` v1 của S002 không đổi: engine chỉ đọc manifest, đường dẫn file là tham số lúc chạy và không được ghi vào kết quả.

Từ Prompt 12, hợp đồng kiểm thêm (schema JSON không đổi): các giai đoạn `observed` phải theo thứ tự và không chồng nhau (`ClipMotion`); `VideoManifest` v1 được kiểm chặt như bộ kiểm của Dart và đối chiếu với file thật (`file_mismatch`). Xem [báo cáo Prompt 12](../prompt12-report.md), mục A.

## Kiểm tra tính nhất quán (từ Prompt 14)

Schema JSON v1 không đổi. Bộ đọc Python (`pose/domain.py`) và Dart (`pose_sequence.dart`) từ chối tài liệu **tự mâu thuẫn**, cùng một mã lỗi nằm trong nội dung lỗi của cả hai. Dữ liệu hợp lệ nhưng **thiếu bằng chứng** thì vẫn nhận, phép đo liên quan là `unknown`/`null` kèm lý do, coverage chỉ đếm mẫu dùng được.

| Mã lỗi | Từ chối khi |
|---|---|
| `invalid_dimensions` | `display_width/height` hoặc `coded_width/height` không dương |
| `invalid_thresholds` | `min_visibility`, `min_presence` ngoài [0, 1] hoặc `edge_margin` âm |
| `invalid_num_poses` | `num_poses` (số người **tối đa** được hỏi, không phải số người thấy) nhỏ hơn 1 |
| `invalid_clip_id` | `clip_id` rỗng |
| `invalid_sampling` | `coverage.sampling` khác `all_frames` (v1 chỉ có cách này) |
| `invalid_confidence` | visibility hoặc presence có giá trị ngoài [0, 1] |
| `invalid_unusable` | chỉ số ngoài 0–32, hoặc một landmark được liệt kê hai lần (kể cả ở hai lý do) |
| `unusable_mismatch` | lý do trong `unusable` không phải lý do mà giá trị và `thresholds` cho ra |
| `pose_count_mismatch` | `poses_detected` không khớp trạng thái: `pose` = 1, `no_pose` = 0, `multiple_people` từ 2 tới `num_poses`, `no_timestamp`/`bad_timestamp` = `null` |
| `source_time_mismatch` | xem dưới |

- **`unusable`:** mỗi landmark có tối đa một lý do, theo thứ tự `non_finite` → `low_presence` → `low_visibility` → `out_of_frame` → `upside_down`, so sánh `<` với ngưỡng như bộ trích xuất. File ghi giá trị làm tròn 5 chữ số còn bộ trích xuất so trước khi làm tròn, nên giá trị cách ngưỡng không quá 0,000005 được phép mang cờ theo cả hai hướng.
- **`upside_down` (P17-19):** xét cả tư thế, chỉ trên các landmark không có lý do khác. Khi y trung bình của hông (23, 24; ít nhất một) nhỏ hơn y trung bình của vai (11, 12; ít nhất một), mọi landmark đó mang cờ này; bằng nhau thì không. Giá trị, trạng thái khung và coverage của khung giữ nguyên. Bộ đọc trả `unusable_mismatch` khi cờ thiếu ở một landmark không có lý do khác, khi không còn hông hoặc vai nào mang cờ, hoặc khi hông thấp hơn vai quá 0,00001 (hai độ cao, mỗi độ cao làm tròn tối đa 0,000005). Khung hông cao hơn vai mà không có cờ vẫn được đọc: tài liệu có thể được ghi trước quy tắc này.
- **Giá trị `null` trong một hàng** là thiếu bằng chứng: landmark đó không được đo dù có cờ hay không, tài liệu vẫn nhận. Cờ `non_finite` trên hàng không có `null` là mâu thuẫn; cờ khác `non_finite` trên hàng có `null` cũng vậy.
- **Thời gian:** `no_timestamp` khi và chỉ khi `source_pts_ms` là `null`. `start_source_pts_ms` là `source_pts_ms` đầu tiên khác `null`, hoặc `null` khi không có. Frame được phân tích có `pts_ms = source_pts_ms − start_source_pts_ms`. Frame `bad_timestamp` phải thật sự xấu: hiệu đó âm hoặc không lớn hơn `pts_ms` đã phân tích ngay trước. Một frame `bad_timestamp` đúng nghĩa không làm hỏng cả video.
- **Kiểu dữ liệu** (không có mã riêng): không ép kiểu. Số nguyên không nhận `true`, `"1280"` hay `1280.0`; số thực nhận số nguyên JSON; `NaN` và vô cực bị từ chối. Hai trường hợp sau cũng bị từ chối ở cả hai ngôn ngữ (P14-16):
  - **Số nguyên ngoài 64 bit có dấu:** `invalid_integer`. Dart không giữ được số đó; hiệu của hai thời điểm vẫn được so đúng dù hiệu vượt 64 bit.
  - **Chuỗi có nửa cặp surrogate** (ví dụ `"\ud800"` trong `clip_id`, `codec` hay phiên bản model): không ghi được thành UTF-8. Dart, và Python khi đọc từ đối tượng, báo `invalid_text`; khi Python đọc file, bộ đọc JSON đã từ chối cả tài liệu trước đó nên lỗi không mang mã. Cặp surrogate đủ (biểu tượng cảm xúc) vẫn nhận.

**Phiên hai clip** (Python `analysis/session.py` và `PoseMotionResult`; Dart `analyzeSession` và isolate):

| Mã lỗi | Từ chối khi |
|---|---|
| `role_mismatch` | phiên không phải đúng một `personal` rồi một `reference`. Tài liệu kết quả có một clip (chế độ `--single`, vai trò bất kỳ) không phải phiên và vẫn đọc được; không có clip nào hoặc từ ba clip trở lên thì bị từ chối |
| `clip_id_invalid` | ID không theo `[A-Za-z0-9-]{1,64}` của VideoManifest v1 |
| `clip_id_duplicate` | hai clip cùng ID. Hai ID khác nhau với cùng nội dung vẫn hợp lệ |
| `contact_unknown_clip` | mốc chạm bóng của clip không có trong phiên |
| `contact_mark_outside_clip` | mốc ngoài `[0, duration_ms]` của chính clip đó |
| `motion_clip_mismatch` | trong tài liệu kết quả, `motion` không thuộc `pose` bên cạnh: `motion.clip_id` hoặc `clip_id` của một `observation` hay `phase` khác `pose.clip_id`, hoặc một `series` không có đúng một giá trị cho mỗi frame |

**Phần `motion` của tài liệu kết quả** (P14-02, P14-07, W25, P14-19; Python đọc, Dart chỉ ghi). Bộ đọc từ chối điều engine không bao giờ viết ra; nó không lặp lại ngưỡng của engine.

Bộ đọc tính lại từ các điểm khớp được phép dùng: từng giá trị của `series`, số khung dùng được, `min_visibility` và số khung thấy đủ chân sút trong mỗi pha. Nó **không** tính lại biên của pha, chân sút, tên sự kiện ở biên (chỉ từ chối tên trống), `kicking_side.image_side`, ngưỡng hay lý do `unknown` của engine; clip có dù chỉ một khung `multiple_people` cũng được phép ghi cả phần đo là `unknown`. Nó cũng không nhận ra tọa độ đã đổi mà góc vẫn như cũ. Đạt kiểm tra này nghĩa là số đo khớp với `pose` trong cùng tài liệu, không có nghĩa là số đo đúng với cơ thể thật.

**Phiên bản của `trunk_lean_image_plane`** (P14-20). Mỗi tài liệu được đọc theo đúng phiên bản nó ghi:

- Phiên bản 1: trung vị thường. Quanh ±180° (người lộn ngược) số này sai, ví dụ −179° và 179° cho 0°. Tài liệu cũ vẫn đọc được theo quy tắc này và không được sửa lại.
- Phiên bản 2 (engine hiện ghi): hướng có tổng khoảng cách theo vòng tròn tới các giá trị nhỏ nhất, trong (−180°, 180°]; −180° và 180° là một hướng. Khi các giá trị nằm gọn trong một cung dưới 180° thì đây chính là trung vị thường, nên clip thông thường giữ nguyên số. Hướng nào gần nhất được quyết định trên giá trị đã làm tròn 3 chữ số, giống nhau ở Python và Dart.
- Không có hướng duy nhất (ví dụ 0° và 180°): giá trị `null`, `unknown`, lý do `no_unique_median_direction`. Bộ đọc không tính lại lý do này, giống các lý do `unknown` khác; nó chỉ từ chối khi tài liệu ghi một con số mà các giá trị không có hướng duy nhất.

Cách tính từng khung không đổi. Các góc khớp vẫn ở phiên bản 1 với trung vị thường. Trường hợp mẫu cho cả hai ngôn ngữ: `tests/contract/motion_median_cases.v1.json`.

| Mã | Từ chối khi |
|---|---|
| `unknown_metric` | mã chỉ số hoặc phương pháp không phải của engine, hoặc `method_version` của phép đo khác của `series` cùng chỉ số; phiên bản không có trong danh sách đã biết (`METRIC_METHODS`, `PHASE_METHODS` ở `motion/domain.py`; pha hiện chỉ có `kick_leg_speed` phiên bản 0), kể cả với pha `unknown` |
| `value_out_of_range` | góc ngoài khoảng của chỉ số (0–180°, riêng `trunk_lean_image_plane` −180–180°) |
| `coverage_mismatch` | tử số ngoài `[0, mẫu số]`, hoặc tỷ lệ không khớp hai số đếm; mẫu số khác số khung trong phạm vi (cả clip, pha hoặc khung tại mốc); tử số của phép đo khác số khung mà các điểm khớp cần thiết cho ra giá trị, kể cả ở clip bị từ chối đo (riêng tại mốc của clip đó là 0); tử số của pha khác số khung thấy đủ hông, gối và cổ chân của chân sút |
| `value_mismatch` | giá trị của `series` lệch quá 0,0005 (nửa chữ số cuối, cộng 10⁻⁶ sai số số thực) so với giá trị tính lại từ điểm khớp, có giá trị khi thiếu điểm khớp, hoặc thiếu giá trị khi đủ điểm khớp; mọi `series` đều `null` dù điểm khớp cho ra giá trị mà không khung nào có nhiều người; `min_visibility` khác mức thấp nhất của các điểm khớp đã dùng; giá trị tại mốc khác giá trị của khung đó; trung vị lệch quá 0,001 so với trung vị tính lại từ `series` (hai bên được làm tròn 3 chữ số; `trunk_lean_image_plane` phiên bản 2 dùng trung vị theo hướng và so theo vòng tròn) |
| `series_incomplete`, `observations_incomplete` | thiếu `series` của một chỉ số; thiếu, hoặc thừa, phép đo so với danh sách engine luôn viết: cả clip, từng pha `observed` và mốc chạm bóng |
| `observation_inconsistent` | `measured` mà không có giá trị hay khung dùng được; `unknown` mà có giá trị hoặc thiếu lý do |
| `observation_duplicate`, `series_duplicate` | một khóa (pha, chỉ số, thống kê) hoặc một chỉ số xuất hiện hai lần |
| `observation_scope` | thời gian của phép đo không phải của clip (`0` tới `duration_ms`), của pha hoặc của khung gần mốc chạm bóng nhất (bằng nhau thì khung trước); các phép đo tại mốc chỉ khung khác nhau |
| `phase_inconsistent`, `phases_incomplete`, `phases_overlap` | pha không khớp trạng thái của nó, tên sự kiện ở biên để trống, hoặc biên của pha không phải thời điểm của một khung hay mốc chạm bóng; pha `observed` khi không biết chân sút hoặc khi clip bị từ chối đo; thiếu, lặp hoặc sai thứ tự; chồng nhau |
| `contact_inconsistent` | `unknown` mà có thời điểm, hoặc `user_marked` mà không có |
| `side_inconsistent` | chân sút, nguồn và lý do mâu thuẫn nhau |

Mọi lỗi của phiên được báo trước khi phân tích clip đầu tiên. Python chưa giải mã lúc đó nên so mốc với `duration_ms` của manifest, rồi so lại với thời lượng đo được của chính clip; lỗi ở lần hai cũng không công bố gì. Mốc chạm bóng chỉ áp cho clip có ID đó; chân thuận chỉ áp cho clip cá nhân; clip đơn vẫn phân tích riêng được. Python đọc phiên từ manifest nên ID sai hoặc trùng ở đó mang mã `manifest_invalid` của bước đọc manifest.

Ca dùng chung cho hai ngôn ngữ: [`pose_input_cases.v1.json`](../../../contract/pose_input_cases.v1.json).

Đổi hợp đồng phải qua ADR.
