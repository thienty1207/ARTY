# SPEC-003 · dữ liệu thử

Ba loại, không trộn kết luận giữa chúng.

| Loại | Dùng để | Nằm ở | Không chứng minh |
|---|---|---|---|
| Landmark số học (tổng hợp) | Góc khớp, coverage, giai đoạn trên hình học biết trước | `backend/tests/support/pose_synthetic.py` | Model nhìn thấy người; độ chính xác trên video thật |
| Video tổng hợp cho decoder | PTS, VFR, xoay 0/90/180/270, H.264/HEVC, MP4/MOV, file lỗi | Sinh trong test (`test_pyav_source.py`) và [`tests/fixtures/video/generate_fixtures.py`](../../../fixtures/video/generate_fixtures.py) của S002 | Nhận diện người |
| Video người thật có giấy phép | Inference thật của MediaPipe, đo thời gian, nhiều người | [`tests/fixtures/pose/sources.json`](../../../fixtures/pose/sources.json) | Độ chính xác (không có nhãn chuẩn); đúng kỹ thuật sút |

Video thật tải bằng `uv run --no-project python scripts/prepare_pose_fixtures.py` vào `tests/fixtures/pose/generated/` (Git bỏ qua). Script chỉ tải đúng URL đã ghi, kiểm tra dung lượng và SHA-256, rồi cắt clip trong container không mạng.

| Nguồn | Giấy phép, tác giả | SHA-256 bản gốc | Được commit |
|---|---|---|---|
| [Punt aussie rules GFC Gnangarra](https://commons.wikimedia.org/wiki/File:Punt_aussie_rules_GFC_Gnangarra.ogv) | CC BY 2.5 AU, Gnangarra | `0703c3c40b13dd2256b8497960b07d073bcf58c65ee746feb62f5c13d4a015b8` | Chỉ số liệu (nền có người khác, có thể có trẻ em) |
| [U.S. Army · All-Star Soccer Tour](https://commons.wikimedia.org/wiki/File:U_S_and_U_K_soldiers_participate_in_Armed_Forces_Entertainment_All-Star_Soccer_Tour_(1014554).webm) | Public domain (tác phẩm của Chính phủ Mỹ), U.S. Army video by Staff Sgt. Olivia Lauer | `ca069413a83e1b007ba8f49e803134ecc4ea0380654b86688b9401d3bdae63bf` | Vài ảnh overlay của cảnh một người, đã làm mờ mặt |

Việc dùng hình ảnh của Bộ Quốc phòng Mỹ không ngụ ý Bộ xác nhận hay ủng hộ ARTY. Không dùng video riêng tư của Owner, video mạng xã hội hay video cầu thủ nổi tiếng.

## Thêm ở Prompt 12

- Số đọc lại của mọi clip sau khi sửa `cut_clip` (clip lặp không dài hơn mức yêu cầu): [`../benchmarks/prompt12-fixtures.json`](../benchmarks/prompt12-fixtures.json). `real_punt_hevc10` là HEVC Main 10 `yuv420p10le`, SDR. Từ Prompt 13 có thêm `real_punt_hevc8` (HEVC Main 8-bit, cùng đoạn punt).
- [`backend/tests/support/device_clips.py`](../../../../backend/tests/support/device_clips.py) sinh clip biên 60 s và 100.000.000 byte (`limit_*`) cùng file lỗi (`bad_*`: cắt cụt, đổi kích thước giữa chừng, pixel không vuông khai ở `pasp` hoặc SPS, …), dùng chung cho Python và Android. Các file này là dữ liệu tổng hợp. Từ Prompt 13 có thêm file chỉ spike Android từ chối (bản Python đọc được): HEVC Main 10 và ProRes, MJPEG (`decode_unsupported`), H.264 khai HLG (`unsupported_pixel_format`).
- `python -m tests.support.device_clips THU_MUC --bench` sinh `no_person_3000ms.mp4` (1280×720, 90 khung, nền chuyển màu và các hộp di chuyển, không có người) cho benchmark.

## Thử ở Prompt 14, không đăng ký

Năm clip trận đấu có giấy phép mở đã được thử rồi bỏ khỏi bộ dữ liệu. Lite chạy trên mọi khung ([số đầy đủ](../benchmarks/prompt14-dataset-pose-coverage.json)): không clip nào có pha được nhận ra, chân sút đều là `null`; chỉ một clip có khung một người phần lớn là người đá; ở ba clip, không khung một người nào là riêng người đá; clip còn lại đạt `pose_ratio` 0,70 (56/80 khung) nhưng mọi khung đã xem (xem mẫu) là một khán giả. Đây là coverage do AI agent xem ảnh overlay, không phải nhãn hay độ chính xác. Clip không được đăng ký vì người trong hình là cầu thủ chuyên nghiệp nhận ra được: dự án không dùng video cầu thủ nổi tiếng, và giấy phép mở chỉ nói về bản quyền, không phải đồng ý của người trong hình. Ngày 27/12/2026 Owner chọn xóa: năm clip, bản gốc và ảnh, pose sinh ra từ chúng đã được xóa khỏi máy ([cách kiểm](../prompt15-report.md#năm-clip-trận-đấu)). Số đo tổng hợp ở trên được giữ.
