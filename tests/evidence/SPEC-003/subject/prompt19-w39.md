# W39: số "có chọn lại" chạy lại với đúng bản 3

**Kết luận.** Con số 367/426 của Prompt 18 được đo bằng bản 7 nhưng ghi như của bản 3. Đó là lỗi của báo cáo. Chạy lại với **đúng bản 3 mà app dùng** (01/01/2027): **367/426, 0 lần nhận nhầm người**. Số không đổi, nay nó có bằng chứng đúng tên.

## Cái gì đã chạy

| | |
|---|---|
| Cách theo người | `subject_select` bản 3, mã sha256 `166743a74649d86f…` |
| Mô hình | Pose Landmarker **Lite** trên **máy tính**, sha256 `59929e1d1ee95287…` |
| App trên Android | dùng mô hình **Full**: bộ 426 clip này **chưa chạy** với Full hay trên điện thoại |
| Người dùng | **mô phỏng**: chọn đúng người ngay từ lúc bị mất, tối đa ba lần chọn; không phải người thật bấm |
| Clip | cùng 450 clip ghép đã đăng ký giấy phép ở Prompt 18, vẽ lại từ đầu |

Mỗi kết quả nay tự ghi tên bản, mã và mô hình đã tạo ra nó. Chương trình chấm từ chối kết quả không tên, kết quả trộn hai bản, hoặc bản khác với bản được báo cáo.

## Các nhóm clip

| | Số clip | Vì sao |
|---|---:|---|
| Dự định | 496 | |
| Không vẽ được | 46 | người quá nhỏ, phải phóng to mới vẽ được |
| Đã chạy | 450 | |
| Ngoài bảng | 24 | 16 clip thử việc chưa chọn hoặc chọn vào chỗ trống; 8 clip cố ý chọn nhầm người |
| Trong bảng | **426** | 146 clip một người, 280 clip có người khác |

## Kết quả

| Trên 426 clip | Bản 3, chọn một lần | Bản 3, có chọn lại |
|---|---:|---:|
| Được nhận, đúng người | 322 | **367** |
| Được nhận, nhầm người | 0 | 0 |
| Khung hình đúng người, clip một người | 88,3 % | 96,2 % |
| Khung hình đúng người, clip có người khác | 78,3 % | 89,7 % |

Số lần chọn lại: 324 clip không cần, 69 clip một lần, 33 clip hai lần; trung bình 0,32 lần mỗi clip.

| Có chọn lại, theo nhóm | Được nhận, đúng người | Khung hình đúng người |
|---|---:|---:|
| Một người | 53 / 60 | 96,4 % |
| Áo trơn | 40 / 40 | 97,5 % |
| Người ở xa, nhỏ | 44 / 46 | 94,1 % |
| Hai người | 46 / 64 | 90,3 % |
| Người khác trong cảnh | 143 / 152 | 93,1 % |
| **Cùng áo** | 33 / 48 | 86,1 % |
| **Chỉ khác ở thân** | 8 / 16 | 78,2 % |

**Sau khi mất dấu** (riêng, vì số trung bình che mất nó): bản 3 không bao giờ tự bắt lại. Khi người dùng chọn lại, vẫn còn 3 lần ở clip một người và 18 lần ở clip có người khác không theo lại được tới hết clip.

## So với Prompt 18

- Tỉ lệ khung hình đúng của từng nhóm, số clip được nhận và số lần chọn lại trùng với bảng cũ.
- "Được nhận" còn hỏi engine chuyển động. Engine đổi trong Prompt 19 (ADR-034), nên với engine mới, cột "chọn một lần" là 321 thay vì 322 và Baseline là 94 thay vì 96; cột "có chọn lại" vẫn 367. Con số 322 ở trên là chấm bằng engine cũ.
- Cột "mất dấu quá 500 ms" của Prompt 18 **không lặp lại được chính xác** (bảng cũ 92 và 36; đếm lại cho 88–99 và 27–63 tùy cách đếm), vì bảng cũ không ghi cách đếm. Bảng mới ghi định nghĩa trong tệp số liệu. Cột cũ không nên dùng nữa.

Số đầy đủ: [prompt19-w39.json](prompt19-w39.json). Cách chạy lại: `tests.support.select_clips`, `select_run`, `select_judge17`, `select_summary` trong `backend/`.
