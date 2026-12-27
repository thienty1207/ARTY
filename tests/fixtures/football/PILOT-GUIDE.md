# Hướng dẫn chạy thử 3–5 cú sút

Dành cho Owner và người gán nhãn. Đây là bài thử quy trình: 3–5 cú sút chưa đủ để nói engine chính xác bao nhiêu. Quy tắc của dữ liệu nằm ở [README](README.md).

**Chưa bắt đầu được:** [mẫu đồng ý](CONSENT-FORM.md) còn là bản nháp. Owner duyệt mẫu rồi mới quay người thật. Trong lúc chờ, có thể tập với clip có sẵn: thay phần từ `"C:\clips\one.mp4"` trở đi ở bước 4 bằng `lic-single-kick --annotator annotator-a`.

**Cần có:** `uv`, Docker Desktop đang chạy, image `arty-p3-dev:local`, model ở `models/pose/`, hai người gán nhãn. Thiếu image: `docker build --target dev -t arty-p3-dev:local backend`. Thiếu model: `uv run --no-project python scripts/prepare_pose_models.py --variant lite`. Các lệnh chạy trong PowerShell, ở thư mục gốc của repo, trừ khi ghi khác.

**Ba điều không được làm:**

- Người B không xem nhãn của người A.
- Không ai xem kết quả của engine trước khi cả hai đã xuất nhãn.
- Không nhờ agent AI mở, đọc hay kiểm tra các file trong `.annotations\` hoặc video. Nội dung agent đọc được gửi tới nhà cung cấp model, trái với lời hứa trong mẫu đồng ý. Owner tự chạy các lệnh dưới đây trong PowerShell.

## Chuẩn bị

### 1. Quay video

- Mỗi video một cú sút, một người lớn trong hình, thấy trọn người từ đầu tới chân.
- Máy đứng yên (chân máy hoặc kê chắc). Người cao ít nhất khoảng một phần ba cạnh dài của hình.
- Nên có cả sút chân trái và chân phải, và khác nhau một chút về góc máy, khoảng cách.
- Bản cắt, xoay, nén lại hay đổi fps của cùng một cú sút **vẫn là một cú sút**. Dùng file gốc.

### 2. Quyền sử dụng

Người trong hình ký [mẫu đồng ý](CONSENT-FORM.md) trước khi video được dùng. Giữ bản ký ngoài repo. Không dùng video có trẻ em, video tải từ mạng xã hội hay video người nổi tiếng.

### 3. Đặt mã cho clip

Dùng mã trung tính: `pilot-01`, `pilot-02`… Chỉ có chữ thường, số và dấu gạch ngang. Không ghi tên người vào mã, tên người gán nhãn hay ghi chú. Bảng nối mã với người thật giữ ngoài repo.

## Gán nhãn

### 4. Mở công cụ

Người A, clip đầu tiên (thay đường dẫn cho đúng):

```powershell
uv run --no-project python scripts/prepare_annotation.py "C:\clips\one.mp4" --annotator annotator-a --i-have-rights --fixture-id pilot-01 --sport football --skill shooting_basic
```

Mở địa chỉ được in ra bằng trình duyệt trên chính máy này. `Ctrl+C` trong PowerShell để đóng; bản nháp đã tự lưu.

- Làm tiếp bản nháp của chính mình: thêm `--resume`. Thiếu cờ này thì lệnh dừng, để người B không mở nhầm bản của người A.
- File là clip có sẵn của repo: lệnh báo mã của nó. Bỏ `--fixture-id` và dùng mã đó ở các bước sau.

### 5. Chọn khung hình

Nút **← Khung trước**, **Khung sau →**, **Phát**, và tốc độ 0,5× hoặc 0,25×. Lăn chuột để phóng to. Dòng chữ dưới hình cho biết số khung và thời điểm.

Mục **Hành động**: chọn "Một cú sút" và **Chân sút**. Không chắc thì chọn "Không xác định", không đoán.

### 6. Đánh dấu các giai đoạn

Tới đúng khung rồi bấm **Đặt ở đây** ở dòng tương ứng.

| Giai đoạn | Bắt đầu khi | Kết thúc khi |
|---|---|---|
| Chạy đà | bắt đầu bước tới bóng | chân sút bắt đầu gập gối ra sau |
| Chuẩn bị | chân sút bắt đầu gập gối | gối chân sút gập sâu nhất |
| Vung chân | gối gập sâu nhất | chân chạm bóng |
| Kết thúc động tác | chân chạm bóng (cùng khung với mốc trên) | chân sút hết đà |

Bảng này là đề xuất, HLV chưa duyệt. Hai người phải dùng cùng một bảng. Không thấy một mốc thì để trống. Cột **Trạng thái**: chọn "Không có" chỉ khi đã xem cả clip và chắc giai đoạn đó không xảy ra. Mục **Gập gối sâu nhất** đặt ở cùng khung với lúc bắt đầu vung chân.

**Một chỗ khác định nghĩa:** engine không thấy bóng, nên nó coi lúc cổ chân nhanh nhất là hết vung chân. Người gán thì dùng lúc chạm bóng. Sai số của hai mốc này gồm cả khoảng cách giữa hai cách định nghĩa.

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

Ghi đúng mức mình không chắc. Sai số nhỏ hơn sự thật làm engine bị chấm oan.

### 10. Xuất kết quả

**Kiểm tra và xuất nhãn**. Còn lỗi thì trang liệt kê ở cuối. Hai file được ghi vào `.annotations\pilot-01\annotator-a\exports\`:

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
uv run python -m app.tools.annotation.compare ..\.annotations\pilot-01\annotator-a\exports\pilot-01.annotator-a.v1.annotation.json ..\.annotations\pilot-01\annotator-b\exports\pilot-01.annotator-b.v1.annotation.json --max-mark-ms 80 --max-angle-degrees 10 --out ..\.annotations\compare
```

**Chốt hai ngưỡng trước khi so**, dùng chung cho mọi clip và ghi vào báo cáo. 80 ms và 10° chỉ là ví dụ, chưa ai duyệt.

### 14. Khi hai người lệch nhau

- Mã thoát 0: hai người khớp trong ngưỡng.
- Mã thoát 1: lệch quá ngưỡng, hoặc không có gì chung để so. Lệch thì công cụ ghi hai file `….disputed.dataset.json` vào `.annotations\compare\`.

Hai người có thể xem lại clip cùng nhau và mỗi người tự xuất bản mới nếu thấy mình đánh dấu nhầm. Không sửa để cho khớp. Vẫn không thống nhất thì giữ `disputed`: clip được đếm nhưng không được chấm. HLV là người duy nhất có thể nâng nhãn lên `coach_reviewed`; công cụ chưa có lệnh làm việc này.

### 15. Ghép thành một bộ

Chọn trước: **luôn lấy file của người A**; người B dùng để đo hai người lệch nhau bao nhiêu. Không chọn bản nào hợp với engine hơn. Clip không thống nhất thì lấy file `disputed` của A. Chạy trong `backend\`:

```powershell
uv run python -m app.tools.dataset combine ..\.annotations\pilot-01\annotator-a\exports\pilot-01.annotator-a.v1.dataset.json ..\.annotations\pilot-02\annotator-a\exports\pilot-02.annotator-a.v1.dataset.json --out ..\.annotations\pilot.json
uv run python -m app.tools.dataset check ..\.annotations\pilot.json
```

Đối chiếu trước khi đi tiếp:

- `items` bằng số clip đã gán. Thiếu một clip thì lệnh không biết để báo.
- `by_status` → `disputed` bằng số clip không thống nhất ở bước 14. Công cụ không tự biết điều này.

`combine` không ghi đè file nào. Hai nhãn của cùng một clip, hoặc nhãn đã có bản mới hơn, bị từ chối. Bộ này là dữ liệu về người thật: để trong `.annotations\`, không đưa vào Git và không chép vào `dataset.json` của repo.

### 16. Chạy engine và chấm

Ở thư mục gốc:

```powershell
uv run --no-project python scripts/predict_clips.py .annotations/pilot.json --clip pilot-01="C:\clips\one.mp4" --clip pilot-02="C:\clips\two.mp4" --out .annotations/predictions --i-have-rights
```

Engine chỉ nhận video: không nhận nhãn, mốc chạm bóng hay chân thuận. Nó chạy trong container không có mạng. Rồi trong `backend\`:

```powershell
uv run python -m app.tools.dataset evaluate ..\.annotations\pilot.json --predictions ..\.annotations\predictions --out ..\.annotations\report.json
```

### 17. Đọc kết quả

Điền [mẫu báo cáo](ACCURACY-REPORT-TEMPLATE.md). Các mục cần nhìn trước:

| Trong báo cáo | Nghĩa |
|---|---|
| `human` → `status` | `NOT EVALUATED` là chưa có gì được chấm, kèm lý do; không phải 0 lỗi |
| `shot_groups` | Số cú sút khác nhau. Dưới 20 thì các số chỉ nói về những clip này |
| `angle_error_degrees` | Engine lệch người gán bao nhiêu độ |
| `false_acceptance` | Engine đưa ra số nhưng sai quá mức |
| `false_rejection` | Engine nói "không biết" ở chỗ người thấy được |
| `phases_missed` | Giai đoạn có thật mà engine không thấy |
| `kicking_side` | Đúng, sai, và "không biết" được đếm riêng |
| `subject` | Chưa đo được engine có bám đúng người không ([ADR-031](../../../docs/DECISIONS.md#adr-031)) |

So sai số của engine với mức lệch giữa hai người ở bước 13. Engine lệch ít hơn hai người lệch nhau thì chưa phân biệt được ai đúng.

## Khi có người rút lại đồng ý

Làm như dưới đây khi có người rút lại đồng ý, và cả khi hết thời hạn giữ đã ghi trong mẫu đồng ý. Xóa đủ các chỗ sau cho clip đó (ví dụ `pilot-01`), rồi ghi ngày xóa vào bảng ngoài repo:

1. Video gốc, và bản còn trên điện thoại, thẻ nhớ hay ứng dụng dùng để chuyển file.
2. Thư mục `.annotations\pilot-01\`: ảnh từng khung, bản nháp và bản xuất của cả hai người.
3. Trong `.annotations\compare\`: mọi file có `pilot-01` trong tên.
4. `.annotations\pilot.json`, thư mục `.annotations\predictions\`, `.annotations\report.json` và bản báo cáo đã điền. Làm lại từ bước 15 với các clip còn lại.
5. Trong `%TEMP%`: thư mục `arty-annotate-…` và `arty-predict-…`, chỉ còn khi một lần chạy bị tắt ngang.
6. Bản sao lưu và thư mục đồng bộ đám mây có chứa các chỗ trên.
7. Sau cùng, làm trống Thùng rác của Windows: xóa trong Explorer mới chỉ chuyển file vào đó.

Xóa clip khác thì thay mã. Chưa có lệnh nào làm việc này tự động.
