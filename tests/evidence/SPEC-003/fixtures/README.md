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
