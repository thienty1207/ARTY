# Bộ dữ liệu đánh giá bóng đá (SPEC-003)

`dataset.json` liệt kê từng mục đánh giá theo `dataset.schema.json`; cả hai do `python -m tests.support.dataset_build tests/fixtures/football` sinh ra (chạy trong `backend/`). Kiểm tra và xem khoảng trống:

```bash
cd backend
uv run python -m app.tools.dataset check ../tests/fixtures/football/dataset.json
uv run python -m app.tools.dataset evaluate ../tests/fixtures/football/dataset.json --predictions <thư mục PoseMotionResult>
```

## Loại đáp án

| `status` | Nghĩa | Được chấm |
|---|---|---|
| `synthetic` | Góc và mốc lấy từ công thức của bộ sinh khung xương, không qua engine hay model | Có, nhưng không phải độ chính xác trên video |
| `human` | Người gán nhãn theo quy trình dưới đây | Có |
| `coach_reviewed` | Nhãn người, HLV đã duyệt | Có |
| `model_prediction` | Kết quả của một model (kể cả bản Python tham chiếu) | Không: không bao giờ là đáp án |
| `unlabeled` | Chưa gán | Không |
| `disputed` | Hai người gán không thống nhất | Giữ lại, không chấm |

Không có mục được chấm thì chỉ số là `NOT EVALUATED`, không phải 0.

## Hiện có (24/12/2026)

13 mục tổng hợp và 5 clip có giấy phép (chưa gán nhãn), trong đó 2 clip bóng đá (cảnh sút của Army All-Star Soccer Tour, phạm vi công cộng) và 3 bản của cú punt bóng bầu dục Úc (CC BY 2.5 AU, chỉ dùng số). **Chưa có nhãn người hay HLV nào**, nên chưa đo được độ chính xác trên video. Thiếu: ánh sáng yếu, nhòe chuyển động, góc chéo trước/sau đã gán nhãn, sút bằng cả hai chân, nhiều cú sút trong một video.

## Nguồn được phép

- Video tự quay có đồng ý bằng văn bản của người trong hình (người lớn; trẻ em cần người giám hộ), ghi rõ được dùng để đánh giá và có được công bố không.
- Video có giấy phép mở hoặc phạm vi công cộng, ghi tác giả, giấy phép, URL trang và SHA-256.
- Không YouTube, TikTok, mạng xã hội hay video người nổi tiếng (validator từ chối các máy chủ này).
- Bộ dữ liệu học thuật chỉ khi giấy phép cho phép đúng mục đích này; ứng viên cần Owner kiểm giấy phép trước khi tải: CMU Motion Capture Database (có động tác đá bóng, dữ liệu 3D), chưa đưa vào repo.

Video không commit vào Git; chỉ manifest, checksum và số.

## Quy trình gán nhãn (đề xuất, chờ Owner/HLV duyệt)

1. Tính SHA-256, ghi độ phân giải, fps hoặc khung không đều, góc xoay, góc máy (`side`, `front_diagonal`, `rear_diagonal`…), chân thuận, điều kiện (`good_light`, `occlusion`…).
2. Người A và người B gán độc lập, theo thời gian của khung (ms kể từ khung đầu): bắt đầu chạy đà, bắt đầu gập gối, gập gối sâu nhất, chạm bóng (khung chân chạm bóng đầu tiên), hết đà. Độ bất định tối thiểu một khoảng khung.
3. Góc 2D trong mặt phẳng ảnh tại các mốc: gối, hông, khuỷu hai bên, nghiêng thân; đo bằng công cụ đánh dấu điểm khớp, ghi độ bất định. Không chép số từ model.
4. Lệch quá độ bất định → `disputed`; thống nhất được → `human`. HLV duyệt mốc pha và quy tắc → `coach_reviewed`, tăng `version`.
5. Ghi `annotator` bằng vai trò (`annotator-a`, `coach-1`), không ghi tên người.

## Chỉ số

Sai số góc (MAE, trung vị, p95, lớn nhất), sai số mốc pha (ms), pha bỏ lỡ hoặc bịa ra, coverage, tỷ lệ đo được và `unknown`, false accept (giá trị sai quá 10° vẫn đưa ra), false reject (có đáp án mà trả `unknown`), chia theo từng điều kiện. Ngưỡng đạt do HLV đặt trước khi đo; chưa có ngưỡng nào.
