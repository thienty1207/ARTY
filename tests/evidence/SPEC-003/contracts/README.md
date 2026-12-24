# SPEC-003 · hợp đồng dữ liệu `arty.pose_motion` v1

Bản chính nằm ở `tests/contract/` và không sao chép sang đây.

| File | Nội dung |
|---|---|
| [`pose_motion.v1.schema.json`](../../../contract/pose_motion.v1.schema.json) | JSON Schema sinh từ model Pydantic bằng `python -m app.tools.export_pose_contract`. Test so bản commit với bản sinh lại. |
| [`pose_motion.v1.example.json`](../../../contract/pose_motion.v1.example.json) | Ví dụ tổng hợp (adapter giả, hai clip cá nhân và tham chiếu, mỗi clip 3 frame). Không phải kết quả đo. |

Cấu trúc chính:

- `clips[].pose` (**PoseSequence**): `source` (`python_reference`, `android_native`, `fake`), model (id, variant, version, SHA-256, runtime), decoder (tên, codec, góc xoay, kích thước mã hóa), ngưỡng có version và nguồn, tọa độ chuẩn hóa theo khung đã xoay đúng hướng, `frames[]` (PTS gốc `source_pts_ms`, `pts_ms` tính từ frame đầu, trạng thái `pose`/`no_pose`/`multiple_people`/`no_timestamp`/`bad_timestamp`, 33 landmark `[x, y, z, visibility, presence]`, landmark không dùng được kèm lý do) và `coverage`.
- `clips[].motion` (**ClipMotion**): chân đá (nguồn: người dùng chọn hoặc suy từ chuyển động, hoặc `unknown`), mốc chạm bóng (`user_marked` hoặc `unknown`), `series` góc theo frame, `observations` (**MetricObservation**, `value` là `null` khi thiếu dữ liệu, không bao giờ là 0) và `phases` (**PhaseInterval**: bốn giai đoạn, mỗi giai đoạn `observed` hoặc `unknown` kèm lý do).

Android spike xuất đúng `PoseSequence` v1. Python đọc bằng `PoseSequence.model_validate_json` rồi chạy cùng engine tính góc và giai đoạn (`app.tools.pose_parity`). `VideoManifest` v1 của S002 không đổi: engine chỉ đọc manifest, đường dẫn file là tham số lúc chạy và không được ghi vào kết quả.

Từ Prompt 12, hợp đồng kiểm thêm (schema JSON không đổi): các giai đoạn `observed` phải theo thứ tự và không chồng nhau (`ClipMotion`); `VideoManifest` v1 được kiểm chặt như bộ kiểm của Dart và đối chiếu với file thật (`file_mismatch`). Xem [báo cáo Prompt 12](../prompt12-report.md), mục A.

Đổi hợp đồng phải qua ADR.
