# Prompt 19G: có nên chuyển sang Rust?

**KEEP CURRENT STACK.** Phần mã ARTY tự viết chỉ chiếm khoảng 3 % thời gian đo, tính rộng nhất là 11 %. Viết lại bằng Rust, dù nhanh vô hạn, vẫn không đưa clip 60 giây về dưới 90 giây. Chưa viết dòng Rust nào.

Số đo ngày 02/01/2027 trên emulator, mã cuối, ba lượt ([prompt19-trial-emulator.json](prompt19-trial-emulator.json)). Điện thoại thật: NOT RUN.

## Thời gian nằm ở đâu

Clip 60 giây, 30 hình/giây: 122,6 giây, tức 67,0 ms cho mỗi khung.

| Khâu | ms mỗi khung | Phần | Ai viết | Rust thay được không |
|---|---:|---:|---|---|
| Mô hình pose, kể cả cắt vùng | 48,6 | 73 % | MediaPipe (C++) | không |
| Chờ khung kế tiếp: giải mã, đổi màu | 11,2 | 17 % | Android, libyuv (C) | không |
| Lưới màu phần thân | 4,9 | 7 % | ARTY (Kotlin), gồm một lượt gọi qua kênh | một phần |
| Theo người | 2,3 | 3,4 % | ARTY (Dart) | có |
| Tính góc, giai đoạn, độ tin cậy | 0,2 | 0,3 % | ARTY (Dart), chạy một lần ở cuối | có |

Trong app, máy ảo còn tốn thời gian vẽ màn hình bằng Flutter (C++). Phần đó cũng không đổi khi dùng Rust, nên tính theo bước đo ở trên là đã có lợi cho Rust.

## Nhanh hơn được bao nhiêu (định luật Amdahl)

| Phần thay bằng Rust | nhanh gấp 2 | gấp 5 | gấp 10 | nhanh vô hạn | Clip 60 s khi vô hạn |
|---|---:|---:|---:|---:|---:|
| Dart: theo người và tính góc (3,7 %) | 1,9 % | 3,1 % | 3,4 % | 3,8 % | 118 s |
| Thêm cả lưới màu (11,0 %) | 5,8 % | 9,6 % | 11,0 % | 12,4 % | 109 s |

Cột phần trăm là tốc độ tăng thêm. Chưa trừ chi phí gọi qua FFI, nên số thật còn thấp hơn. Mức dưới 15 % theo hướng dẫn của Prompt 19 là giữ nguyên công nghệ.

## Sáu câu trả lời

1. **Nút thắt là gì?** Mô hình pose, 73 %. Kế đến là giải mã và đổi màu, 17 %. Cả hai đã là mã C/C++.
2. **Rust thay được bao nhiêu?** 3,7 %, rộng nhất 11 %.
3. **Người dùng có thấy nhanh hơn không?** Không: nhiều nhất 4 tới 14 giây trên clip 60 giây.
4. **Có đạt mục tiêu 90 giây không?** Không. Riêng mô hình đã cần 87 giây.
5. **Giá phải trả?** Thêm một bản thứ ba phải khớp với Python và Dart trên 146 ca chung; thêm bộ dựng cho bốn loại chip Android và cho iOS; thêm gói nhị phân phải ký, kiểm và cập nhật.
6. **Khi nào xem lại?** Khi đo trên điện thoại thật mà mã ARTY chiếm trên 15 %, ví dụ nếu GPU làm mô hình nhanh hơn 4 lần: lúc đó phần Dart và lưới màu lên khoảng 24 %. Hoặc khi có thêm phép tính nặng (so khớp chuỗi của SPEC-004).

## Nếu sau này cần (đánh giá trên giấy)

| Việc | Nhận xét |
|---|---|
| Thư viện dùng chung cho Android, iOS và máy chủ | làm được: một crate, `dart:ffi` cho app, PyO3 cho Python |
| Chỗ cắm vào | đã có ranh giới: engine Dart nhận và trả tài liệu có phiên bản, không biết gì về màn hình hay native |
| Kiểm tra | dùng lại 146 ca chung; bản Python vẫn là chuẩn |
| Đóng gói | `.so` cho từng ABI (arm64, arm, x86_64) và XCFramework; Android 15 đòi trang nhớ 16 KB |
| Tương thích nhị phân | phải khóa C ABI và số phiên bản; sai lệch sẽ làm app văng, khác với Dart |
| Quay lại | giữ bản Dart sau một cờ cho tới khi hai bản khớp |

Các ý trong bảng này là hiểu biết chung, chưa thử trong dự án.
