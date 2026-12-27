# Hướng dẫn chạy thử 3–5 cú sút

Dành cho Owner và người gán nhãn. Đây là bài thử quy trình: 3–5 cú sút chưa đủ để nói engine chính xác bao nhiêu. Quy tắc của dữ liệu nằm ở [README](README.md).

**Cần có:** Docker Desktop đang chạy, image `arty-p3-dev:local`, model ở `models/pose/`, hai người gán nhãn. Các lệnh chạy trong PowerShell, ở thư mục gốc của repo, trừ khi ghi khác.

**Hai điều không được làm:** người B không xem nhãn của người A, và không ai xem kết quả của engine trước khi cả hai đã xuất nhãn.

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

Bảng này là đề xuất, HLV chưa duyệt. Hai người phải dùng cùng một bảng. Không thấy một mốc thì để trống.

**Một chỗ khác định nghĩa:** engine không thấy bóng, nên nó coi lúc cổ chân nhanh nhất là hết vung chân. Người gán thì dùng lúc chạm bóng. Sai số của hai mốc này gồm cả khoảng cách giữa hai cách định nghĩa.

### 7. Đánh dấu chạm bóng

**Chạm bóng → Đặt ở đây** tại khung đầu tiên chân chạm bóng. Bóng hoặc chân bị che lúc đó thì bấm **Không thấy**.

### 8. Gán góc

Tới khung có mốc quan trọng (gập gối sâu nhất, chạm bóng). Ở **Điểm khớp ở khung này**, chọn từng điểm rồi bấm lên hình. Góc tự tính khi đủ ba điểm:

- Góc gối: hông, gối, cổ chân.
- Góc hông: vai, hông, gối.
- Góc khuỷu: vai, khuỷu, cổ tay.

Trái và phải là của người trong hình, không phải của người xem. Khớp bị che thì bấm **Không thấy**.

### 9. Ghi sai số

- Mốc thời gian: **Sai số của mốc sắp đặt (ms)**. Không chắc giữa hai khung cách nhau thì ghi khoảng cách đó. Ít nhất là một khung hình.
- Điểm khớp: **Sai số (px)**, tức là điểm thật có thể lệch bao xa.

Ghi đúng mức mình không chắc. Sai số nhỏ hơn sự thật làm engine bị chấm oan.

### 10. Xuất kết quả

**Kiểm tra và xuất nhãn**. Còn lỗi thì trang liệt kê ở cuối. Hai file được ghi vào `.annotations\pilot-01\annotator-a\exports\`:

- `pilot-01.annotator-a.v1.annotation.json`: đủ mọi thứ đã gán, dùng để so hai người.
- `pilot-01.annotator-a.v1.dataset.json`: phần dùng để chấm.

Sửa rồi xuất lại thì có bản `v2`; bản cũ được giữ.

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

`combine` không ghi đè file nào. Hai nhãn của cùng một clip bị từ chối. Bộ này là dữ liệu về người thật: để trong `.annotations\`, không đưa vào Git và không chép vào `dataset.json` của repo.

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
