# Bộ dữ liệu đánh giá bóng đá (SPEC-003)

`dataset.json` liệt kê từng mục đánh giá theo `dataset.schema.json` (hợp đồng `arty.evaluation_dataset`; công cụ ghi `schema_version` 3, đọc 2 và 3; bản 1 không còn đọc được). `dataset-v2-sample.json` là một file phiên bản 2 thật, giữ để thử việc đọc file cũ. Cả hai file do bộ sinh ghi ra, không sửa tay:

```bash
cd backend
uv run python -m tests.support.dataset_build ../tests/fixtures/football
uv run python -m app.tools.dataset check ../tests/fixtures/football/dataset.json
```

**Chạy thử với 3–5 cú sút đầu tiên:** [hướng dẫn 17 bước](PILOT-GUIDE.md), [mẫu đồng ý](CONSENT-FORM.md) (bản nháp, chờ duyệt), [mẫu báo cáo độ chính xác](ACCURACY-REPORT-TEMPLATE.md).

## Loại đáp án

| `status` | Nghĩa | `method` | Chỉ trên | Được chấm |
|---|---|---|---|---|
| `synthetic` | Góc, mốc và vị trí người lấy từ bộ sinh, không qua engine hay model | `generator_formula` | tư thế hoặc video do chương trình vẽ, clip ghép | Có, nhưng không phải độ chính xác trên video |
| `human` | Người gán nhãn theo quy trình dưới đây | `manual_points`, `manual_times`, `manual_boxes` (chỉ có khung người) | `video` | Có; trên video vẽ hay clip ghép chỉ là bài tập (`practice`) |
| `coach_reviewed` | Nhãn người, HLV đã duyệt | như trên | `video` | như trên |
| `model_prediction` | Kết quả của một model (kể cả bản Python tham chiếu) | `model`, `ai_generated` | `video` | Không: không bao giờ là đáp án, không có `reference` |
| `unlabeled` | Chưa gán | `null` | `video` | Không |
| `disputed` | Hai người gán không thống nhất, hoặc chưa so được với nhau | bất kỳ, trừ `generator_formula` | `video` | Giữ lại, không chấm |

Validator từ chối tổ hợp khác bảng này và bộ chấm kiểm tra lại lần nữa. Công cụ không phát hiện được người khai `manual_points` cho số chép từ model; quy trình gán nhãn phải ngăn việc đó.

## Quy tắc của một mục

- `media` cho biết `sha256` là checksum của cái gì: file video, hoặc tài liệu pose (`pose_checksum`, số thực làm tròn 6 chữ số). Một checksum là một mục: hai mục cùng `sha256` bị từ chối (`media_duplicate`), vì chúng đếm một mẫu hai lần.
- `shot_group` là một động tác đã quay. Bản cắt, nén lại, lật gương, xoay, làm chậm hay lặp của cùng động tác có cùng nhóm. Một nhóm không được nằm ở cả `tuning` và `holdout` (`split`); chưa chia thì ghi `unassigned`. Hai tên chỉ khác nhau ở chữ hoa, dấu cách, ký tự ẩn hay cách gõ dấu bị từ chối (`shot_group_name`); khác dấu câu hoặc dùng chữ cái của bảng chữ khác thì công cụ không nhận ra.
- `source.type` `composed_footage` là clip do chương trình dựng từ cảnh có giấy phép; `made_from` liệt kê `shot_group` của các cảnh đó. Clip ghép phải có trường này: `[]` là lời khai không dùng cảnh nào khác, thiếu trường thì bị từ chối (`made_from_missing`). Hai mục nối với nhau qua `shot_group` hoặc `made_from` là **một nguồn độc lập**, và cũng không được nằm ở hai phía. Clip ghép lấy giấy phép chặt nhất trong các cảnh của nó: công cụ không tự so.
- `width` và `height` là cỡ ảnh đã xoay đứng. Tọa độ `display_normalized`; mọi thời điểm tính bằng ms từ khung đầu (`first_frame`); `duration_ms` là thời điểm của khung cuối.
- `annotation.subject` ghi mục và checksum mà nhãn được gán trên đó; phải trùng với mục chứa nhãn, `coordinate_space` và `time_origin` cũng vậy.
- `phases`: `null` là chưa gán. `scope: "complete"` là đã xem cả bốn pha; `intervals` rỗng nghĩa là xác nhận không có cú sút. `scope: "partial"` phải ghi `labelled_phase_ids`; pha có tên ở đó mà không có khoảng nghĩa là xác nhận không có.
- Các khoảng theo thứ tự `approach`, `preparation`, `swing`, `follow_through`, không trùng, không chồng nhau. Một đầu chưa gán thì để `null`, không đoán. Video có nhiều cú sút: để `phases: null` và ghi lý do trong `limits`.
- `contact_ms` đi cùng độ bất định và không được trước lúc bắt đầu `swing`. Chạm bóng nằm hẳn sau `swing` (cả khoảng thời điểm ± độ bất định ở sau khoảng của mốc hết `swing`; thiếu mốc đó thì xét lần lượt mốc bắt đầu rồi mốc hết `follow_through`, thiếu cả ba thì không xét) là dấu hiệu cần xem lại, không phải lỗi: `check` và `evaluate` liệt kê mục trong `review` với mã `contact_after_swing` (theo số của mục, hoặc theo câu công cụ gán nhãn đã ghi trong `limits`), điểm số và mã thoát giữ nguyên. `kicking_side` là `left`, `right` hoặc `null`.
- `reference.performer` (phiên bản 3) nói ai là người thực hiện: ở từng thời điểm là `visible` kèm khung và ba câu trả lời, `hidden`, `outside` hoặc `unknown` ([từng trường](../../evidence/SPEC-003/subject/prompt16-performer-contract.md#2-trường-mới)). Khung bao phần nhìn thấy, tọa độ 0–1 trên hình đã dựng thẳng. Không ghi tên hay đặc điểm khuôn mặt.
- Góc chỉ dùng mã chỉ số của engine, trong khoảng của chỉ số đó (0 đến 180°; `trunk_lean_image_plane` từ -180 đến 180°), mỗi chỉ số một nhãn tại một thời điểm.

## Chấm một thư mục dự đoán

Thư mục dự đoán chỉ chứa `predictions.json` (`arty.prediction_set` v1) và các file kết quả được liệt kê trong đó. Dự đoán gắn với mục bằng checksum của file đầu vào, không bằng tên file:

```json
{
  "schema_name": "arty.prediction_set",
  "schema_version": 1,
  "entries": [
    {
      "fixture_id": "lic-punt",
      "input_sha256": "<SHA-256 của file video đã đọc>",
      "result_file": "lic-punt.json",
      "result_sha256": "<SHA-256 của file kết quả>",
      "clip_id": "single"
    }
  ]
}
```

Dữ liệu về người thật không nằm trong repo: clip riêng, nhãn, bộ dữ liệu và kết quả ở thư mục `arty-private` của Owner, và chỉ Owner chạy lệnh trên chúng ([quy tắc](../../../docs/agents/data-privacy.md)). Agent AI chạy các lệnh dưới đây với clip có giấy phép thì thay `.annotations` bằng một thư mục tạm.

`scripts/predict_clips.py` tạo cả thư mục này: chạy engine cho mọi video của một bộ trong container không mạng, không đưa nhãn nào cho engine. Không chạy `pose_spike` thẳng trên máy: thư viện MediaPipe có phần gửi thống kê sử dụng, nên nó từ chối chạy khi có mạng. Ở thư mục gốc, với các clip có giấy phép:

```bash
uv run --no-project python scripts/predict_clips.py tests/fixtures/football/dataset.json --out .annotations/licensed --i-have-rights
cd backend
uv run python -m app.tools.dataset evaluate ../tests/fixtures/football/dataset.json --predictions ../.annotations/licensed
```

`dataset combine` ghép các file `*.dataset.json` thành một bộ, không ghi đè file nào, và từ chối bản xuất đã có bản mới hơn. Bộ có clip riêng chỉ được ghi vào `arty-private` ngoài repo, và phiên của agent không dùng được. Clip riêng là clip có `redistribution` là `not_allowed` hoặc không rõ, hoặc `source.type` là `owner_recording` dù giấy phép ghi gì.

Hai dự đoán cho một mục, thiếu file, thừa file, sai checksum, hoặc khác cỡ ảnh, góc xoay, thời lượng (quá một khoảng khung ở cuối clip) hay loại nguồn đều là lỗi, mã thoát 2, kèm lý do trên stderr. Báo cáo cũ ở `--out` bị xóa trước khi chạm vào dữ liệu, nên lần chạy bị từ chối không để lại số của lần trước; `--out` không được là file đầu vào hay nằm trong thư mục dự đoán (`report_path`).

Nhãn thuộc về một khung: chỉ khớp với khung đã phân tích cách tối đa 1 ms (làm tròn), và trong một câu hỏi một khung trả lời nhiều nhất một nhãn. Không có khung như vậy thì đếm riêng là `without_frame`; có khung mà không nói được là của nhãn nào thì là `ambiguous_frame`. Không lấy khung gần nhất. [Cách ghép](../../evidence/SPEC-003/subject/prompt16c-evaluation.md#1-ghép-nhãn-với-khung-hình-w30).

## Hiện có (26/12/2026)

13 mục tổng hợp và 5 clip có giấy phép (chưa gán nhãn), trong đó 2 clip bóng đá (cảnh sút của Army All-Star Soccer Tour, phạm vi công cộng) và 3 bản của cú punt bóng bầu dục Úc (CC BY 2.5 AU, chỉ dùng số; nền có người có thể là trẻ em, đã ghi trong `limits`). **Chưa có nhãn người hay HLV nào**, nên chưa đo được độ chính xác trên video. Các mục video chỉ là 3 động tác khác nhau (3 bản punt là một nhóm); 13 mục tổng hợp là 4 nhóm. 12 mục tổng hợp có nhãn người thực hiện do bộ sinh ghi. **Chưa có tập giữ riêng nào:** cả ba cảnh có giấy phép đã được dùng khi làm engine và bản kiểm tra, nên không cảnh nào còn dùng làm `holdout` độc lập được. Thiếu: ánh sáng yếu, nhòe chuyển động, góc chéo trước/sau đã gán nhãn, sút bằng cả hai chân, nhiều cú sút trong một video.

## Nguồn được phép

- Video tự quay có đồng ý bằng văn bản của người trong hình (chỉ người lớn: công cụ gán nhãn không dùng cho video có trẻ em), ghi rõ được dùng để đánh giá và có được công bố không.
- Video có giấy phép mở hoặc phạm vi công cộng, ghi tác giả, giấy phép, URL trang và SHA-256.
- Không YouTube, TikTok, mạng xã hội hay video người nổi tiếng (validator từ chối các máy chủ này).
- Bộ dữ liệu học thuật chỉ khi giấy phép cho phép đúng mục đích này; ứng viên cần Owner kiểm giấy phép trước khi tải: CMU Motion Capture Database (có động tác đá bóng, dữ liệu 3D), chưa đưa vào repo.

Video không commit vào Git; chỉ manifest, checksum và số.

## Quy trình gán nhãn (đề xuất, chờ Owner/HLV duyệt)

1. Tính SHA-256, ghi độ phân giải, fps hoặc khung không đều, góc xoay, góc máy (`side`, `front_diagonal`, `rear_diagonal`…), chân thuận, điều kiện (`good_light`, `occlusion`…).
2. Người A và người B gán độc lập, theo thời gian của khung (ms kể từ khung đầu): bắt đầu chạy đà, bắt đầu gập gối, gập gối sâu nhất, chạm bóng (khung chân chạm bóng đầu tiên), hết đà. Ghi `method` (`manual_points` khi có đánh dấu điểm khớp, `manual_times` khi chỉ gán thời điểm) và `subject`. Độ bất định tối thiểu một khoảng khung.
3. Góc 2D trong mặt phẳng ảnh tại các mốc: gối, hông, khuỷu hai bên, nghiêng thân; đo bằng công cụ đánh dấu điểm khớp, ghi độ bất định. Không chép số từ model.
4. Lệch quá độ bất định → `disputed`; thống nhất được → `human`. HLV duyệt mốc pha và quy tắc → `coach_reviewed`, tăng `version`.
5. Ghi `annotator` bằng vai trò (`annotator-a`, `coach-1`), không ghi tên người.

## Công cụ gán nhãn

Công cụ nội bộ, chạy trên máy này: không phải app, không gửi gì ra ngoài. Cần Docker và image `arty-p3-dev:local` để đọc video; trang chỉ mở ở `127.0.0.1`. Chạy ở thư mục gốc:

```bash
uv run --no-project python scripts/prepare_annotation.py lic-single-kick --annotator annotator-a
```

Mở địa chỉ được in ra, `Ctrl+C` để dừng. Clip riêng phải nằm trong thư mục `arty-private` ngoài repo: thay `lic-single-kick` bằng đường dẫn, thêm `--i-have-rights --fixture-id <id>`, và `--sport football --skill shooting_basic` nếu đúng; lệnh hỏi một từ xác nhận tại bàn phím. `<id>` là mã trung tính, không phải tên người. Không dùng cho video có trẻ em. Video do repo tự vẽ (`tests/fixtures/video/generated`) dùng được như clip có giấy phép, không cần xác nhận.

- Bản nháp tự lưu sau mỗi thao tác, mở lại được, hoàn tác tới 200 bước. Mọi thứ nằm trong `.annotations/<fixture_id>/<annotator>/` (Git bỏ qua), hoặc `arty-private/labels/<fixture_id>/<annotator>/` với clip riêng. `--work-dir` khác chỉ được ở ngoài repo, và với clip riêng thì phải ở trong `arty-private`.
- Video được đọc trong container không mạng, không quyền root, chỉ ghi được vào thư mục kết quả và bị xóa khi xong hoặc quá 10 phút. Clip bị từ chối khi quá 1.200 khung, một ảnh quá 16 MB hoặc tổng ảnh quá 1 GB.
- Mốc thời gian là PTS của khung đang xem, không tính từ fps. Độ bất định tối thiểu một khoảng khung.
- Điểm khớp lưu theo pixel của ảnh đã xoay đứng. Góc gối, hông, khuỷu và nghiêng thân tính từ các điểm đó, cùng định nghĩa với engine, là góc 2D trong mặt phẳng ảnh. Thiếu điểm, điểm bị che hay hai điểm trùng nhau: không có góc, kèm lý do.
- **Người thực hiện** (nút "Người thực hiện" hoặc phím P): kéo để vẽ khung quanh phần nhìn thấy, kéo cạnh, góc hoặc bên trong để sửa; hoặc bấm "Bị che hết", "Ra khỏi hình", "Không xác định được". Mỗi khung phải trả lời ba câu hỏi thì mới xuất được. Trang gợi ý 5–12 khung hình, cách nhau khoảng 500 ms, tính chỉ từ thời gian của clip, nên hai người được gợi ý cùng khung. Trang gửi điểm trên màn hình, server tính tọa độ lưu.
- Trang không hiện kết quả của model hay nhãn của người khác. Người B chạy lệnh trên với `--annotator annotator-b` và không xem file của người A. Mở lại một bản nháp đã có nhãn cần `--resume`.
- Mốc chạm bóng nằm hẳn sau lúc vung chân: sửa mốc, hoặc ghi lý do ở Ghi chú thì mới xuất được. Nhãn giữ nguyên như đã nhập và `limits` có thêm một câu nói rõ điều này. Quy tắc chỉ dùng độ bất định của người gán, chưa được HLV duyệt.
- "Kiểm tra và xuất nhãn" liệt kê mọi lỗi trước khi ghi. Mỗi lần xuất với nhãn đã đổi là một phiên bản mới, không ghi đè. `*.annotation.json` là đủ mọi thứ đã gán (kể cả điểm gốc, đoạn bị che, gập gối sâu nhất); `*.dataset.json` là phần mà `app.tools.dataset` đọc được.

So hai người, chạy trong `backend/`:

```bash
uv run python -m app.tools.annotation.compare A.annotation.json B.annotation.json --max-mark-ms 80 --max-angle-degrees 10 --min-performer-overlap 0.5 --out ../.annotations/compare
```

Lệnh báo chênh lệch từng mốc (ms) và từng góc (độ). Kết quả khác `agreed` (vượt ngưỡng, hoặc chưa đủ để so) thì cả hai bản được ghi lại với `disputed` và mã thoát là 1. Bản đã có bản xuất mới hơn bên cạnh bị từ chối (`newer_export_exists`). Ba ngưỡng là thử nghiệm do người chạy đặt, chưa ai duyệt.

Kết quả là `agreed` thì mỗi người có thêm một file `<fixture_id>.<annotator>.v<N>.agreed.dataset.json`. **Đây là file để chấm điểm.** Nó giữ nguyên giá trị của chính người đó, nhưng chỉ còn những nhãn cả hai cùng xét và không lệch quá ngưỡng. Pha có một mốc chỉ một người đánh dấu thì bỏ cả pha. Phần bị bỏ được đếm trong báo cáo so sánh, ở `agreed_labels`. Không còn nhãn nào để chấm thì không có file, và `agreed_labels` ghi lý do. File `*.dataset.json` của riêng một người vẫn đọc được để tập, nhưng báo cáo của `evaluate` liệt kê clip đó trong `review` với mã `not_confirmed_by_a_second_person`.

Đoạn bị che được so theo có hay không, không so từ lúc nào tới lúc nào: chỉ một người đánh dấu thì là `not_compared`, và file `agreed` không có điều kiện `occlusion`.

Mỗi lần so xóa các file `agreed` và `disputed` mà lần trước để lại cho clip này và một trong hai người. Riêng file `disputed` được giữ khi trong `--out` còn một lần so chưa `agreed` có tên bản xuất đó hoặc bản mới hơn của cùng người. Chỉ chính hai người đó so lại bằng bản mới mới gỡ được: người thứ ba không giải quyết thay. Các lần so còn mở nằm trong `open_disputes` của báo cáo; còn mở thì không có file `agreed` nào được ghi. Nên dùng `--out` riêng cho từng cặp, vì file `agreed` của một người chỉ theo lần so cuối cùng.

`--min-performer-overlap` là phần chung tối thiểu của hai khung người (IoU, trên 0 tới 1), bắt buộc khi một trong hai bản có đánh dấu người thực hiện. Chỉ so ở cùng khung hình. `unknown` hoặc khung chỉ một người đánh dấu là `not_compared`; không có khung nào cả hai cùng thấy người đó thì kết quả là `insufficient_data`, mã thoát 1. Đổi chỗ A và B không đổi kết quả. Với clip riêng, `--out` phải ở trong `arty-private`; lệnh từ chối nơi khác. Lệnh không trộn nhãn và không ghi `coach_reviewed`.

## Chỉ số

Báo cáo tách năm phần `synthetic`, `composed`, `practice`, `human`, `coach`, không bao giờ gộp; chỉ hai phần cuối nói về video thật ([nghĩa từng phần](../../evidence/SPEC-003/subject/prompt16-performer-contract.md#3-loại-nguồn-và-phần-của-báo-cáo)). Phần không có gì để chấm là `NOT EVALUATED` kèm lý do, không phải 0. Mục bị loại được liệt kê với lý do ở `excluded`. Mỗi tỷ lệ có tử số, mẫu số, số nguồn độc lập góp vào (`sources`) và `few_sources` khi dưới 20 nguồn; mẫu số bằng 0 thì tỷ lệ là `null`. `evaluation_method` ghi cách chấm: báo cáo không có trường này là phiên bản 1, đừng so thẳng với phiên bản 2.

- Sai số góc (độ): MAE, trung vị, p90, p95, lớn nhất trên mọi phép đo, và cùng các số đó trên trung bình của từng clip, kèm số clip, số `shot_group` và số nguồn độc lập.
- `samples`: mỗi nhóm (góc, pha, chân sút, người thực hiện) có bao nhiêu nguồn trong bộ, có nhãn, có kết quả, và chấm được. Nhóm nào chấm được dưới 20 nguồn thì `note` nêu tên nhóm đó: các số chỉ mô tả những clip này.
- `false_acceptance`: giá trị đưa ra nhưng sai quá mức lớn hơn giữa 10° và độ bất định của nhãn. `false_rejection`: trả `unknown` tại khung có nhãn.
- Pha: sai số mốc (ms), pha bỏ lỡ, pha không nên có. Pha không nên có chỉ xét khi nhãn đầy đủ hoặc pha có trong `labelled_phase_ids`; còn lại là `not judged`.
- Chân sút: đúng, sai, `unknown`. Chân do người dùng khai (`given_by_user`), lần chạm bóng và mốc pha do người dùng đánh dấu là dữ liệu vào, không được chấm.
- Coverage, tỷ lệ đo được và `unknown`; tất cả chia thêm theo điều kiện, `split`, fps (gộp về mức thông dụng trong khoảng 2%) và chiều hình.
- `subject`: engine có theo đúng người thực hiện không, theo khung hình có nhãn, theo clip và theo nguồn độc lập ([định nghĩa](../../evidence/SPEC-003/subject/prompt16-performer-contract.md#5-chỉ-số); cũng nằm trong `definitions` của mỗi báo cáo). Đọc cùng khối `coverage`: trong mọi nhãn, bao nhiêu gặp được khung hình, bao nhiêu được phân xử, và bao nhiêu là đúng người (`end_to_end_subject_coverage`). Không nội suy giữa hai nhãn. Thiếu nhãn thì `NOT EVALUATED` kèm lý do, các chỉ số khác vẫn tính. Phép so `arty.performer_match` là thử nghiệm: người khác nằm trong khung mà không ai đánh dấu có thể bị tính là đúng.

Ngưỡng đạt do HLV đặt trước khi đo; chưa có ngưỡng nào.
