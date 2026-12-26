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

## Thêm ở Prompt 14

Năm nguồn mới, mỗi nguồn một cú đá. Chi tiết (URL file, quyền thương mại, sửa đổi, phân phối, ghi công) ở [`sources.json`](../../../fixtures/pose/sources.json). Chỉ số liệu được commit, không commit ảnh hay video. Giấy phép là bản quyền, không phải đồng ý của người trong hình.

| Nguồn | Clip | Giấy phép, tác giả | SHA-256 bản gốc |
|---|---|---|---|
| [`beach-31`](https://commons.wikimedia.org/wiki/File:2021-08-29_-_FIFA_Beach_Soccer_World_Cup_-_Match_31_-_Switzerland_v_Senegal_-_No%C3%ABl_Ott_scores_a_penalty_kick.webm) | `lic-beach-penalty-a` | CC0 1.0, Voltmetro | `a4d163a5bcc54b62d9d09926b56278677e06436c4e9d2b01bd0e137ef8cdf131` |
| [`beach-32`](https://commons.wikimedia.org/wiki/File:2021-08-29_-_FIFA_Beach_Soccer_World_Cup_-_Match_32_-_Russian_Football_Union_v_Japan_-_Akaguma_scores_a_penalty_kick.ogv) | `lic-beach-penalty-b` | CC0 1.0, Voltmetro | `1bfb3e783730bde756911a74ed6174cca5f12420b12646eb79af0b54bfc6532e` |
| [`set-piece-60fps`](https://commons.wikimedia.org/wiki/File:JDT%27s_Romeo_Morales_scoring_a_bicycle_kick_against_Lion_City_Sailors.webm) | `lic-set-piece-60fps` | CC BY-SA 4.0, Pangalau | `8c19505778f6b96611a7fc72abf75f5be7fc782d090adf8a9ab34838a13578ad` |
| [`penalty-50fps`](https://commons.wikimedia.org/wiki/File:Penalty_Max-Alain_Gradel_%282018-04-21%29.ogv) | `lic-penalty-50fps` | CC BY-SA 4.0, Gaillac | `d5749077762ae85ac474decfc7caf84d771a7f1dc598420cc7e36f2858e3602f` |
| [`penalty-cup-2010`](https://commons.wikimedia.org/wiki/File:20100919-fc-blau-wei%C3%9F-linz-fc-red-bull-salzburg-%C3%B6fb-cup-david-wimleitner-h%C3%A4lt-elfmeter-von-roman-wallner.webm) | `lic-penalty-480p` | CC0 1.0, BikeMike | `9a139c9f726bc6ad301de83825acbc21e79a7c4cac6f27d82c52d86d33628d07` |

CC BY-SA 4.0: nếu công bố clip đã cắt hay ảnh từ clip thì phải ghi tác giả, dẫn giấy phép, nói rõ đã cắt và giữ cùng giấy phép.

**Nguồn thứ sáu để ngoài.** [Penalty năm 2008](https://commons.wikimedia.org/wiki/File:Lincoln-Penalty_kick_out.ogv) (phạm vi công cộng, SHA-256 `4d6146efe37ece98c321fa04984540310c8252aeaf1ad618301bb1cd904fc0c0`) là 720×576 với pixel không vuông (64:45). Pipeline từ chối video như vậy (`unsupported_pixel_aspect`), nhưng `cut_clip` bỏ mất khai báo đó khi cắt, nên clip ra bị bóp ngang 1,42 lần và mọi góc đều sai. Cần sửa `cut_clip` (kéo về pixel vuông hoặc từ chối) trước khi dùng.

### Model nhìn thấy ai

Lite chạy trên mọi khung ([số đầy đủ](../benchmarks/prompt14-dataset-pose-coverage.json)). Đây là coverage, không phải độ chính xác. Cột cuối do AI agent xem ảnh overlay, không phải nhãn.

| Clip | Khung | Một người | Nhiều người | Không ai | Khi thấy một người, đó là |
|---|---|---|---|---|---|
| `lic-beach-penalty-a` | 30 | 4 | 26 | 0 | Hậu vệ 3, thủ môn 1; không lần nào là người sút |
| `lic-beach-penalty-b` | 37 | 6 | 0 | 31 | Khung thành 3, người đứng cạnh hoặc lẫn 3 |
| `lic-set-piece-60fps` | 102 | 76 | 26 | 0 | Phần lớn là người đá; vài khung lẫn với hậu vệ phía sau |
| `lic-penalty-50fps` | 80 | 56 | 24 | 0 | Một khán giả ở mọi khung đã xem (xem mẫu) |
| `lic-penalty-480p` | 45 | 6 | 7 | 32 | Trọng tài 2, nền 1, lẫn người sút với trọng tài 3 |

Cả năm clip không có pha nào được nhận ra và chân sút là `null`. `pose_ratio` cao không có nghĩa là đúng người: `lic-penalty-50fps` đạt 0,70 (56/80 khung) trên một khán giả.

### Chấm bộ dữ liệu

[`prompt14-dataset.json`](../benchmarks/prompt14-dataset.json): `human` và `coach` là `NOT EVALUATED` (`no_labelled_item`). Phần tổng hợp không đổi so với trước khi thêm clip: 13 mục, 4 nhóm, 1.128 góc, MAE 0,002°, lớn nhất 0,016°. Số này chỉ cho biết engine khớp công thức sinh khung xương. Mười clip video bị loại với lý do `unlabeled`.
