# Màn hình chọn người: chữ sau Prompt 19

02/01/2027 · tiếp [Prompt 18](prompt18-person-screens.md) · **Chờ Owner duyệt** (PENDING OWNER REVIEW). Bố cục, màu và các bước không đổi. Chỉ đổi chữ và thêm ba dòng ghi chú. Trang chủ, thanh điều hướng và màn hình khác không đụng tới.

## Chữ mới

| Chỗ | Tiếng Việt | English |
|---|---|---|
| Chọn lúc chạm bóng | ARTY dựa vào mốc này. ARTY chỉ kiểm tra được chuyển động quanh đó có giống cú đá hay không: chọn sai lúc thì góc và các giai đoạn cũng sai. | ARTY relies on this mark. It only checks that the movement around it looks like a kick: a wrong moment gives wrong angles and phases. |
| Mốc, trên kết quả | Bạn đánh dấu lúc chạm bóng ở 3,23 giây | You marked ball contact at 3.23 s |
| **Thêm:** chuyển động quanh mốc | Chuyển động quanh lúc này giống một cú đá. ARTY không nhận ra quả bóng. | The movement around this moment looks like a kick. ARTY does not see the ball. |
| **Thêm:** chân thuận khác chân sút | Bạn đã chọn chân thuận là chân trái. Trong video này, ARTY thấy chân đá là chân phải. | You chose left as your dominant foot. In this video ARTY sees the right leg kicking. |
| **Thêm:** dưới góc gối chân đá | Lúc này chân vung rất nhanh. Chỉ cần đánh dấu lệch một khung hình, góc gối chân đá có thể đổi tới vài chục độ. | The leg moves very fast here. A mark one frame off can change the angle of the kicking knee by tens of degrees. |
| Tiêu đề phần góc | Góc tại khung hình bạn đánh dấu | Angles at the frame you marked |
| Mốc không khớp | Không nhận ra được cú đá tại lúc bạn đánh dấu. Có thể lúc đánh dấu chưa đúng. | No kick could be made out at the marked moment. The mark may be wrong. |
| Lý do: không thấy cú đá | Không thấy rõ chuyển động nào giống cú đá. | No movement could clearly be seen as a kick. |
| Lý do: nhiều cú đá | Có nhiều đoạn chuyển động nhanh giống nhau, nên không biết đoạn nào là cú đá. | Several fast movements look alike, so it is not known which one is the kick. |
| Lý do: thiếu chân | Quanh lúc đánh dấu không thấy đủ cả hai chân, hoặc video bắt đầu quá sát lúc đó. | Around the marked moment both legs were not seen long enough, or the video starts too close to it. |

Bỏ câu "Chân kia chuyển động nhanh hơn chân này": ARTY nay tự tìm chân sút từ chuyển động, không dựa vào chân thuận đã khai.

App dựng thiếu phần đo nay hiện "ARTY gặp lỗi" (`06`), không còn nói "Video này chưa dùng được".

## Ảnh

Mỗi số có hai ảnh, tiếng Việt (`-vi`) và tiếng Anh (`-en`), trong [prompt-19/](prompt-19/): app thật chạy ở chế độ xem thử trong Chromium, dữ liệu bịa, hình vẽ.

| Ảnh | Màn |
|---|---|
| `01` | Chọn lúc chạm bóng |
| `02`, `03` | Kết quả đủ; kết quả một phần, nền tối, có dòng về chân thuận |
| `04`, `05` | Một video chưa đo; thiếu nhiều số |
| `06`, `07` | Lỗi của ARTY; đang đo, nền tối |
| `08`, `09` | Máy rất nhỏ, 320×568 |
| `10`, `11` | Máy tính bảng 1024×768; điện thoại nằm ngang 844×390 |
| `12`, `13` | Cỡ chữ 200 % |

Tám ảnh trong [prompt-19-android/](prompt-19-android/) chụp từ app thật trên emulator Android 37, đo bằng mô hình thật, chữ tiếng Việt. Người trong ảnh là **nhân vật dựng bằng máy** từ Synthlete ([Zenodo 25752537](https://zenodo.org/records/25752537), CC BY 4.0, đã cắt và nén lại). Họ chạy bộ chứ không sút, nên ARTY nói đúng là không nhận ra cú đá. Nút tròn góc phải chỉ có ở bản dựng để phát triển.

## Xem và cuộn trên máy

```powershell
cd frontend
flutter run -d web-server --web-hostname localhost --web-port 8123
```

Mở `http://localhost:8123/#/__preview`, mục "Person selection (proposed)". Nút tròn góc phải đổi máy, chiều xoay, sáng tối, ngôn ngữ và cỡ chữ. Trên máy nhỏ hoặc chữ lớn, phần chữ cuộn được, nút luôn ở đáy.

## Chưa kiểm

Điện thoại thật và trình đọc màn hình: NOT RUN.
