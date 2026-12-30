# Hướng dẫn chạy thử 3–5 cú sút

Dành cho Owner và người gán nhãn. Đây là bài thử quy trình: 3–5 cú sút chưa đủ để nói engine chính xác bao nhiêu. Quy tắc của dữ liệu nằm ở [README](README.md).

**Đang hoãn (Owner, 28/12/2026).** [Mẫu đồng ý](CONSENT-FORM.md) còn là bản nháp; tài khoản Windows riêng cho dữ liệu đã được chọn nhưng chưa tạo, chưa thử ([việc còn thiếu](../../../docs/agents/data-privacy.md#trước-clip-người-thật-đầu-tiên)). Trong lúc chờ, có thể tập với clip có sẵn: thay phần từ `"$P\clips\one.mp4"` trở đi ở bước 4 bằng `lic-single-kick --annotator annotator-a`; khi đó nhãn nằm trong `.annotations\` của repo.

**Cần có:** `uv`, Docker Desktop đang chạy, image `arty-p3-dev:local`, model ở `models/pose/`, hai người gán nhãn. Thiếu image: `docker build --target dev -t arty-p3-dev:local backend`. Thiếu model: `uv run --no-project python scripts/prepare_pose_models.py --variant lite`. Các lệnh chạy trong PowerShell, ở thư mục gốc của repo, trừ khi ghi khác.

**Thư mục `arty-private`.** Tạo một lần, ngoài repo, đúng tên này. Mọi thứ về người thật nằm trong đó; công cụ từ chối clip riêng đặt ở nơi khác. Làm mọi bước với video thật trong [tài khoản Windows riêng](../../../docs/agents/data-privacy.md#cách-ly-ở-mức-hệ-điều-hành) và đặt thư mục **trong hồ sơ của tài khoản đó** (`$env:USERPROFILE\arty-private`), không để ở gốc ổ D, vì thư mục ở đó thường cho mọi tài khoản đọc. Mỗi lần mở cửa sổ PowerShell, gõ trước dòng này:

```powershell
$P = "$env:USERPROFILE\arty-private"
```

Mở PowerShell từ menu Start, không từ cửa sổ của Claude Code hay Codex: công cụ nhận ra phiên của agent và từ chối.

**Ba điều không được làm:**

- Người B không xem nhãn của người A.
- Không ai xem kết quả của engine trước khi cả hai đã xuất nhãn.
- Không nhờ agent AI mở, đọc hay kiểm tra video và các file trong `arty-private`, cũng không dán ảnh chụp hay đoạn nhãn vào chat. Nội dung agent đọc được gửi tới nhà cung cấp model, trái với lời hứa trong mẫu đồng ý. Đóng Claude Code, Codex và tiện ích AI của trình duyệt trước khi bắt đầu.

## Chuẩn bị

### 1. Quay video

- Mỗi video một cú sút, một người lớn trong hình, thấy trọn người từ đầu tới chân.
- Máy đứng yên (chân máy hoặc kê chắc). Người cao ít nhất khoảng một phần ba cạnh dài của hình.
- Nên có cả sút chân trái và chân phải, và khác nhau một chút về góc máy, khoảng cách.
- Bản cắt, xoay, nén lại hay đổi fps của cùng một cú sút **vẫn là một cú sút**. Dùng file gốc.
- **Trước khi quay, tắt sao lưu và đồng bộ ảnh trên điện thoại** (iCloud, Google Photos…): nếu không, video tự lên mạng ngay khi quay.

### 2. Quyền sử dụng

Mọi người nhận ra được trong hình ký [mẫu đồng ý](CONSENT-FORM.md) trước khi video được dùng. HLV chỉ được xem video của người đã đánh dấu ô cho phép HLV; không đánh dấu nghĩa là không. HLV xem tại máy của người giữ video và không nhận bản sao. Bản ký dạng file để trong thư mục riêng tên `arty-private-consent`, ngoài repo và ngoài `arty-private`: tên này cũng được các lớp bảo vệ che. Không dùng video có trẻ em, video tải từ mạng xã hội hay video người nổi tiếng.

### 3. Đặt mã cho clip

Dùng mã trung tính: `pilot-01`, `pilot-02`… Chỉ có chữ thường, số và dấu gạch ngang. Không ghi tên người vào mã, tên người gán nhãn hay ghi chú. Bảng nối mã với người thật giữ cùng chỗ với bản ký, có cột **ngày quay**, **phải xóa trước ngày** (chậm nhất 6 tháng sau) và **đã xóa ngày**. Đặt lời nhắc cho ngày phải xóa: không công cụ nào tự nhắc.

Chép video bằng cáp vào `arty-private\clips\`. Tắt đồng bộ đám mây cho thư mục này. Mở thử bản đã chép, rồi xóa video trên điện thoại và thẻ nhớ, cả trong mục "Đã xóa gần đây".

## Gán nhãn

### 4. Mở công cụ

Người A, clip đầu tiên (thay đường dẫn cho đúng):

```powershell
uv run --no-project python scripts/prepare_annotation.py "$P\clips\one.mp4" --annotator annotator-a --i-have-rights --fixture-id pilot-01 --sport football --skill shooting_basic
```

Lệnh hỏi người trong clip đã ký mẫu đồng ý chưa: gõ `signed` để đi tiếp. Mở địa chỉ được in ra bằng trình duyệt trên chính máy này. `Ctrl+C` trong PowerShell để đóng; bản nháp đã tự lưu.

- Làm tiếp bản nháp của chính mình: thêm `--resume`. Thiếu cờ này thì lệnh dừng, để người B không mở nhầm bản của người A.
- Một lần chạy bị tắt ngang (tắt máy, đóng hẳn cửa sổ) có thể để lại container còn chạy và một bản sao video. Trong Docker Desktop, dừng container có tên bắt đầu bằng `arty-local-`; rồi xóa các thư mục nêu ở [mục 5 của phần rút lại](#khi-có-người-rút-lại-đồng-ý). Công cụ chỉ tự xóa bản sao cũ hơn 24 giờ. Nhãn đã lưu không mất.
- File là clip có sẵn của repo: lệnh báo mã của nó. Bỏ `--fixture-id` và dùng mã đó ở các bước sau.

### 5. Chọn khung hình

Nút **← Khung trước**, **Khung sau →**, **Phát**, và tốc độ 0,5× hoặc 0,25×. Lăn chuột để phóng to. Dòng chữ dưới hình cho biết số khung và thời điểm.

Mục **Hành động**: chọn "Một cú sút" và **Chân sút**. Không chắc thì chọn "Không xác định", không đoán.

**Người thực hiện.** Bấm **Người thực hiện** (hoặc phím P). Làm hết danh sách **Khung gợi ý**; phím G tới khung chưa xong. Hai người được gợi ý cùng khung.

- Kéo trên hình để vẽ khung quanh **phần nhìn thấy** của người sút. Không đoán phần bị che. Kéo cạnh, góc hoặc bên trong khung để sửa.
- Trả lời ba câu: có phần cơ thể bị che, có phần cơ thể ngoài hình, có **người khác** trong khung. Câu cuối quan trọng nhất: bỏ sót nó thì engine bám nhầm người vẫn có thể được chấm đúng.
- Không vẽ được: chọn **Bị che hết**, **Ra khỏi hình** hoặc **Không xác định được**. Đừng vẽ khung đoán chừng.

### 6. Đánh dấu các giai đoạn

Tới đúng khung rồi bấm **Đặt ở đây** ở dòng tương ứng.

| Giai đoạn | Bắt đầu khi | Kết thúc khi |
|---|---|---|
| Chạy đà | bắt đầu bước tới bóng | chân sút bắt đầu gập gối ra sau |
| Chuẩn bị | chân sút bắt đầu gập gối | gối chân sút gập sâu nhất |
| Vung chân | gối gập sâu nhất | chân chạm bóng |
| Kết thúc động tác | chân chạm bóng (cùng khung với mốc trên) | chân sút hết đà |

Bảng này là đề xuất, HLV chưa duyệt. Hai người phải dùng cùng một bảng. Không thấy một mốc thì để trống. Cột **Trạng thái**: chọn "Không có" chỉ khi đã xem cả clip và chắc giai đoạn đó không xảy ra. Mục **Gập gối sâu nhất** đặt ở cùng khung với lúc bắt đầu vung chân.

**Một chỗ khác định nghĩa:** engine không thấy bóng, nên nó coi lúc cổ chân nhanh nhất là hết vung chân. Người gán thì dùng lúc chạm bóng. Sai số của hai mốc này gồm cả khoảng cách giữa hai cách định nghĩa. Trong kết quả của engine, `end_event` của pha vung chân ghi rõ mốc nào đã dùng: `peak_ankle_speed` là cổ chân nhanh nhất, `user_contact_mark` là mốc chạm bóng do người dùng đánh dấu. Khi chạy thử, engine không nhận mốc của người dùng nên luôn là `peak_ankle_speed`.

### 7. Đánh dấu chạm bóng

**Chạm bóng → Đặt ở đây** tại khung đầu tiên chân chạm bóng. Bóng hoặc chân bị che lúc đó thì bấm **Không thấy**.

### 8. Gán góc

Tới khung có mốc quan trọng (gập gối sâu nhất, chạm bóng). Ở **Điểm khớp ở khung này**, chọn từng điểm rồi bấm lên hình. Góc tự tính khi đủ ba điểm:

- Góc gối: hông, gối, cổ chân.
- Góc hông: vai, hông, gối.
- Góc khuỷu: vai, khuỷu, cổ tay.
- Độ nghiêng thân: hai vai và hai hông.

Trái và phải là của người trong hình, không phải của người xem. Khớp bị che thì bấm **Không thấy**. Cả người bị che trong nhiều khung thì đánh dấu ở **Đoạn bị che**.

### 9. Ghi sai số

- Mốc thời gian: **Sai số của mốc sắp đặt (ms)**. Không chắc giữa hai khung cách nhau thì ghi khoảng cách đó. Ít nhất là một khung hình.
- Điểm khớp: **Sai số (px)**, tức là điểm thật có thể lệch bao xa.
- Khung người: **Mỗi cạnh có thể lệch (px)**.

Ghi đúng mức mình không chắc. Sai số nhỏ hơn sự thật làm engine bị chấm oan.

### 10. Xuất kết quả

**Kiểm tra và xuất nhãn**. Còn lỗi thì trang liệt kê ở cuối. Hai file được ghi vào `arty-private\labels\pilot-01\annotator-a\exports\`:

- `pilot-01.annotator-a.v1.annotation.json`: đủ mọi thứ đã gán, dùng để so hai người.
- `pilot-01.annotator-a.v1.dataset.json`: phần dùng để chấm.

Sửa rồi xuất lại thì có bản `v2`; bản cũ được giữ. Từ đây về sau **luôn dùng số lớn nhất**: xem thư mục `exports\` và thay `v1` trong các lệnh dưới. Dùng nhầm bản cũ thì lệnh dừng với `newer_export_exists`.

### 11. Người A làm hết các clip

Lặp lại bước 4–10 cho `pilot-02`, `pilot-03`…

### 12. Người B làm độc lập

Cùng các lệnh, chỉ đổi `--annotator annotator-b`. Trang của B không hiện nhãn của A. Hai người không trao đổi cho tới khi cả hai xuất xong mọi clip.

## Sau khi cả hai xuất xong

### 13. So hai người

Chạy trong `backend\`, mỗi clip một lần:

```powershell
uv run python -m app.tools.annotation.compare "$P\labels\pilot-01\annotator-a\exports\pilot-01.annotator-a.v1.annotation.json" "$P\labels\pilot-01\annotator-b\exports\pilot-01.annotator-b.v1.annotation.json" --max-mark-ms 80 --max-angle-degrees 10 --min-performer-overlap 0.5 --out "$P\compare"
```

**Chốt ba ngưỡng trước khi so**, dùng chung cho mọi clip và ghi vào báo cáo. 80 ms, 10° và 0,5 (phần chung của hai khung người) chỉ là ví dụ, chưa ai duyệt.

### 14. Khi hai người lệch nhau

- Mã thoát 0: những gì **cả hai** cùng xét thì khớp trong ngưỡng. Nó không có nghĩa là mọi nhãn đã được hai người xem: đọc thêm số `not_compared` ở dòng kết quả. Công cụ ghi cho mỗi người một file `….agreed.dataset.json` vào `arty-private\compare\`: đúng giá trị của người đó, chỉ gồm những nhãn cả hai cùng xét. Nhãn chỉ một người đánh dấu bị bỏ ra khỏi file này, không được chấm, và được đếm ở `agreed_labels` → `left_out` trong báo cáo so sánh. Không có file `agreed` nghĩa là không còn nhãn nào để chấm; `reason` ở cùng chỗ nói vì sao. Quy tắc này là tạm thời, tới khi HLV duyệt quy trình gán nhãn (P16-28).
- Mã thoát 1: lệch quá ngưỡng, hoặc không đủ để so (`insufficient_data`: ví dụ chỉ một người đánh dấu người thực hiện, hoặc không có khung hình chung). Cả hai trường hợp công cụ đều ghi hai file `….disputed.dataset.json` vào `arty-private\compare\`: chưa so được thì cũng chưa phải là thống nhất. Còn thiếu đánh dấu thì người đó đánh dấu cho đủ, xuất bản mới rồi so lại; lần so mới của chính hai người đó xóa file `disputed` của lần so trước.
- Có người gán thứ ba thì so vào một thư mục `--out` khác. Người thứ ba thống nhất với A không gỡ được tranh chấp giữa A và B. Dòng kết quả có chữ `open dispute(s)` nghĩa là thư mục đó còn một tranh chấp như vậy, và chưa có file `agreed` nào được ghi; tên nằm ở `open_disputes` trong báo cáo.

Hai người có thể xem lại clip cùng nhau và mỗi người tự xuất bản mới nếu thấy mình đánh dấu nhầm. Không sửa để cho khớp. Vẫn không thống nhất thì giữ `disputed`: clip được đếm nhưng không được chấm. HLV là người duy nhất có thể nâng nhãn lên `coach_reviewed`; công cụ chưa có lệnh làm việc này.

### 15. Ghép thành một bộ

Chọn trước: **luôn lấy file của người A**; người B dùng để đo hai người lệch nhau bao nhiêu. Không chọn bản nào hợp với engine hơn. Lấy file trong `arty-private\compare\`, không lấy file trong `exports\`:

- Mã thoát 0 ở bước 14: file `agreed` của A.
- Mã thoát 1, hoặc clip còn một file `disputed` của A: file `disputed` đó, kể cả khi cũng có file `agreed`.
- Mã thoát 0 mà không có file `agreed`: clip không có gì để chấm, bỏ qua và ghi vào báo cáo.

Có ai xuất bản mới sau lần so thì so lại trước khi ghép: `combine` không biết file trong `compare\` đã cũ. Ví dụ với hai clip đều thống nhất, chạy trong `backend\`:

```powershell
uv run python -m app.tools.dataset combine "$P\compare\pilot-01.annotator-a.v1.agreed.dataset.json" "$P\compare\pilot-02.annotator-a.v1.agreed.dataset.json" --out "$P\pilot.json"
uv run python -m app.tools.dataset check "$P\pilot.json"
```

Đối chiếu trước khi đi tiếp:

- `items` bằng số clip đã gán, trừ những clip không có gì để chấm. Thiếu một clip thì lệnh không biết để báo.
- `by_status` → `disputed` bằng số clip không thống nhất ở bước 14. Công cụ không tự biết điều này.

`combine` không ghi đè file nào. Hai nhãn của cùng một clip, hoặc nhãn đã có bản mới hơn, bị từ chối. Bộ này là dữ liệu về người thật: để trong `arty-private`, không đưa vào Git và không chép vào `dataset.json` của repo.

### 16. Chạy engine và chấm

Ở thư mục gốc:

```powershell
uv run --no-project python scripts/predict_clips.py "$P\pilot.json" --clip "pilot-01=$P\clips\one.mp4" --clip "pilot-02=$P\clips\two.mp4" --out "$P\predictions" --i-have-rights
```

Lệnh hỏi lại từ `signed`. Engine chỉ nhận video: không nhận nhãn, mốc chạm bóng hay chân thuận. Nó chạy trong container không có mạng. Rồi trong `backend\`:

```powershell
uv run python -m app.tools.dataset evaluate "$P\pilot.json" --predictions "$P\predictions" --out "$P\report.json"
```

### 17. Đọc kết quả

Điền [mẫu báo cáo](ACCURACY-REPORT-TEMPLATE.md). Các mục cần nhìn trước:

| Trong báo cáo | Nghĩa |
|---|---|
| `human` → `status` | `NOT EVALUATED` là chưa có gì được chấm, kèm lý do; không phải 0 lỗi |
| `review` | Clip cần xem lại. `not_confirmed_by_a_second_person` là đang chấm bằng nhãn của một người: đã lấy nhầm file ở bước 15 |
| `shot_groups` | Số cú sút khác nhau |
| `samples` | Với từng loại (góc, pha, chân sút, người thực hiện): bao nhiêu nguồn độc lập có nhãn, bao nhiêu chấm được. Dưới 20 nguồn chấm được thì các số chỉ nói về những clip này |
| `coverage` | Trong **mọi** nhãn người thực hiện, bao nhiêu gặp được khung hình của engine và bao nhiêu là đúng người. Đọc `end_to_end_subject_coverage` trước: 1 nhãn đúng trên 8 nhãn là 1/8, dù engine chỉ trả lời đúng một khung |
| `angle_error_degrees` | Engine lệch người gán bao nhiêu độ |
| `false_acceptance` | Engine đưa ra số nhưng sai quá mức |
| `false_rejection` | Engine nói "không biết" ở chỗ người thấy được |
| `phases_missed` | Giai đoạn có thật mà engine không thấy |
| `kicking_side` | Đúng, sai, và "không biết" được đếm riêng |
| `subject` | Engine có theo đúng người sút không: `correct_subject_tracking`, `wrong_subject_tracking`, và `wrong_subject_accepted` (bám nhầm mà vẫn đưa số). Phép so này là thử nghiệm; đọc kèm `undecided` |

So sai số của engine với mức lệch giữa hai người ở bước 13. Engine lệch ít hơn hai người lệch nhau thì chưa phân biệt được ai đúng.

## Khi có người rút lại đồng ý

Owner là người xóa. Làm như dưới đây khi có người rút lại đồng ý, và cả khi hết thời hạn giữ ghi trong mẫu đồng ý (chậm nhất 6 tháng từ ngày quay). Xóa đủ các chỗ sau cho clip đó (ví dụ `pilot-01`), rồi ghi ngày xóa vào bảng ngoài repo:

1. Video gốc, và bản còn trên điện thoại, thẻ nhớ hay ứng dụng dùng để chuyển file. Cả bản đã cắt, bản có khung xương chồng hình, và mọi bản chép hay file nén của `arty-private`.
2. Trong `arty-private\labels\`: thư mục `pilot-01`, gồm ảnh từng khung, bản nháp và bản xuất của cả hai người.
3. Trong `arty-private\compare\`: mọi file có `pilot-01` trong tên.
4. Trong `arty-private\`: `pilot.json`, thư mục `predictions`, `report.json` và bản báo cáo đã điền. Làm lại từ bước 15 với các clip còn lại.
5. Trong `%TEMP%`: thư mục `arty-annotate-…` và `arty-predict-…`, chỉ còn khi một lần chạy bị tắt ngang.
6. Thư mục đồng bộ đám mây và bản sao lưu, nếu lỡ có: trong pilot không được tạo bản sao lưu nào.
7. Bộ nhớ ảnh thu nhỏ của Explorer (Cài đặt → Hệ thống → Lưu trữ → Tệp tạm thời → Hình thu nhỏ) và ảnh chụp màn hình đã lưu.
8. Sau cùng, làm trống Thùng rác của Windows: xóa trong Explorer mới chỉ chuyển file vào đó.

Đã công bố số gộp có clip này thì **không công bố bản tính lại** sau khi rút: so hai bản sẽ lộ kết quả của đúng người đó.

Xóa clip khác thì thay mã. Chưa có lệnh nào làm việc này tự động. Trên ổ SSD, xóa file không bảo đảm xóa sạch dữ liệu bên dưới; đó là lý do nên bật mã hóa ổ đĩa.
