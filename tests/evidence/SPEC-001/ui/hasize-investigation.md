# Cảnh báo `hasSize` / `didChangeViewFocus` trên Flutter Web (điều tra Prompt 3, 2026-12-16)

Trạng thái: **ĐÃ SỬA nguyên nhân trong mã ARTY; hành vi nền của Flutter chưa được xác nhận là lỗi upstream.**

## Triệu chứng

Bản debug `flutter run -d web-server` in một assertion lúc nạp trang (Chromium cô lập của Playwright, cũng thấy trên Brave và Safari iOS):

```
WidgetsBindingObserver.didChangeViewFocus
Assertion failed: .../rendering/box.dart:2256:12  hasSize
"RenderBox was not laid out: RenderSemanticsAnnotations#... NEEDS-LAYOUT NEEDS-PAINT ..."
  focus_manager.dart get rect  <-  focus_traversal.dart _ReadingOrderSortData  <-  sortDescendants
  <-  findFirstFocus  <-  view.dart didChangeViewFocus  <-  engine view_focus_binding.dart
```

App vẫn chạy. Chỉ có ở bản debug (assert không có trong release).

## Vòng phản hồi (Phase 1)

`hasize-loop.sh URL SESSION RUNS` mở trang bằng `playwright-cli` (Chromium headless-shell, hồ sơ tạm cô lập),
đợi `flt-glass-pane`, đếm số lần `hasSize` trong console. Có thể đỏ: trước sửa in `hasSize=1 errors=1`.
Xác định: 4/4 lần chạy cho kết quả giống nhau. Mất vài giây mỗi lần.

## Giả thuyết và phép thử (Phase 3 và 4)

| # | Giả thuyết | Dự đoán | Phép thử | Kết quả |
|---|---|---|---|---|
| 1 | Lỗi nền của Flutter/web, app nào cũng dính | app `flutter create` trần cũng lỗi | `flutter create` + vòng phản hồi | **Bác bỏ**: 0 lỗi/3 |
| 2 | Device Preview (bản vendor) gây ra | bỏ nó là hết | bản sao tạm của frontend, `DevicePreview.enable` không làm gì | **Bác bỏ**: vẫn lỗi 3/3 |
| 3 | Mã ARTY | bỏ từng phần ARTY sẽ chỉ ra phần gây lỗi | bỏ `PreviewToolbarHost` (builder của `MaterialApp.router`) | **Xác nhận**: bỏ toolbar thì 0 lỗi/3 |

Thu hẹp bằng app tối thiểu (`hasize-minimal-repro.dart.txt`, chọn biến thể bằng `?v=`):

| Biến thể | Cấu hình | Lỗi |
|---|---|---|
| A | `InkWell` nằm trong route của `MaterialApp` | 0 |
| B | `InkWell` nằm trong `MaterialApp.builder` (trên `Navigator`) | **có** |
| C, D | như B nhưng `MaterialApp.router` + go_router, có/không `Semantics(excludeSemantics)` | **có** |
| E | `InkWell` trong route của `MaterialApp.router` | 0 |
| G, H, I | như B nhưng bọc `FocusScope` / `FocusTraversalGroup` / `Overlay` | **có** (không cứu được) |
| J | như B nhưng chip đặt dưới child trong `Stack` | **có** |
| K | như B nhưng `InkWell(canRequestFocus: false)` | 0 |
| M | như B nhưng chip chỉ được gắn sau khung hình đầu | 0 |

## Nguyên nhân gốc

Engine web báo "view được focus" ngay khi nạp trang. `View.didChangeViewFocus` trả lời bằng
`findFirstFocus`, sắp xếp mọi node focus theo kích thước (`semanticBounds`). Nút toolbar của ARTY
(`InkWell` có thể focus, đặt trên `Navigator`) đã được dựng ở khung hình đầu nhưng chưa layout,
nên `size` ném `hasSize`. Nó chỉ phụ thuộc vào việc "node focus được dựng nhưng chưa layout khi sự kiện đến":
cùng chip, gắn sau khung hình đầu (M) hoặc không cho focus (K) thì hết lỗi.
Không phải do Device Preview, go_router, Semantics hay riverpod.

Chưa giải thích được: vì sao `InkWell` đặt trong route (A, E) không bị. Chưa đọc đến cùng mã duyệt focus để
kết luận; không suy đoán thêm.

## Sửa

`frontend/lib/features/preview/preview_toolbar.dart`: cờ `_ready` đặt trong `addPostFrameCallback` có sẵn;
nút chỉ được dựng khi `_ready`. Không nuốt lỗi, không lọc console, không tắt Device Preview hay semantics,
không động vào Flutter SDK hay pub cache. Chỉ debug (toolbar nằm sau `kPreviewEnabled`).
Hiệu ứng nhìn thấy: nút xuất hiện chậm một khung hình (ảnh `hasize-after-fix-1280x800.png`: nút vẫn hiện, preset iPhone vẫn tự áp dụng).

## Hồi quy

- Test widget `the focusable toolbar button is added only after the first frame` (đỏ trước sửa vì chip có mặt ở khung hình đầu; xanh sau sửa).
  Test này khoá cơ chế, không tái hiện sự kiện của engine web (không có trong `flutter test`).
- Phép đo thật: vòng phản hồi trên ARTY, trước sửa 4/4 lỗi, sau sửa 0/5 lỗi. `flutter analyze` sạch, `flutter test` 27/27.

## Giới hạn

- Một tìm kiếm web không thấy issue upstream trùng khớp (chưa xác nhận là có hay không). Chưa mở issue.
- Chỉ đo trên Chromium headless-shell 1259 (Flutter 3.50.3). Brave và Safari iOS chưa chạy lại sau sửa.
- Việc nút toolbar xuất hiện chậm một khung hình là thay đổi UI rất nhỏ ở khu vực đã duyệt; Owner có thể xem lại theo `docs/UI-REVIEW.md`.
