# Chuẩn bị cho máy đo trên iPhone (Prompt 19, phase 19E)

Ngày 01/01/2027. **Chưa có dòng mã iOS nào được viết, dựng hay chạy.** Máy của Owner là Windows, không có Xcode. Build iOS, trình giả lập iPhone và iPhone thật: **NOT RUN**.

Tài liệu này nói phần nào của ARTY dùng lại được nguyên vẹn, phần nào phải viết mới, và phải đo gì trước khi tin kết quả.

## Cái gì dùng lại, cái gì viết mới

| Phần | Nằm ở đâu | iOS |
|---|---|---|
| Bám theo người, tính góc, pha, độ tin cậy, kết quả | Dart (`features/motion`, `features/person_selection`) | **dùng lại nguyên**, không biết nền tảng |
| Hợp đồng giữa Dart và native | `frontend/pigeons/pose_session.dart` | dùng lại; thêm `swiftOut` để sinh mã Swift |
| Màn hình, đồng ý, chọn người, kết quả | Dart | dùng lại |
| Mở file, giải mã, dựng đứng hình, chạy mô hình | Kotlin `android/pose_engine`, khoảng 1.600 dòng viết tay | **viết mới bằng Swift** |
| Mô hình `pose_landmarker_full.task` | tệp có checksum | cùng tệp, kiểm cùng checksum |

Hợp đồng chỉ có tám lời gọi: `open`, `showFrame`, `startFollowing`, `next`, `look`, `colours`, `cancel`, `close`. Qua cầu chỉ có số và một ảnh JPEG nhỏ cho màn hình; không có khung hình thô.

## Cách đi được đề xuất

Hai đường. Chưa chọn đường nào; chọn là việc của một ADR khi có máy Mac.

| | A. Viết Swift theo hợp đồng đang có | B. Dùng gói Flutter chính thức [`mediapipe_vision`](https://pub.dev/packages/mediapipe_vision) |
|---|---|---|
| Là gì | `AVAssetReader` giải mã, `MediaPipeTasksVision` chạy mô hình | gói của Google, Apache-2.0, chạy Android, iOS, web, máy tính |
| Được gì | giữ nguyên hợp đồng, kiểm soát từng khung hình, hủy nhanh | ít mã native hơn |
| Mất gì | khoảng 1.000–1.600 dòng Swift phải giữ cho khớp với Kotlin | bản 0.7.0, còn dưới 1.0; đổi cả đường Android đã kiểm; **vẫn phải tự giải mã video**; khung hình thô phải đi vào Dart, trái quy tắc hiện tại của ARTY |
| Khuyên | **nên đi trước** | xem lại khi gói lên 1.0 |

## Ánh xạ từng phần của đường A

| Việc | Android hôm nay | iOS | Điểm phải cẩn thận |
|---|---|---|---|
| Liệt kê thời điểm mọi khung hình | `MediaExtractor` | `AVAssetReaderTrackOutput` với `outputSettings: nil`, đọc `CMSampleBufferGetPresentationTimeStamp` | đổi `CMTime` sang micro giây bằng phép tính số nguyên, không qua số thực; sắp theo thứ tự hiện, không theo thứ tự giải mã |
| Giải mã từng khung | `MediaCodec` + `ImageReader` | `AVAssetReader` + `CVPixelBuffer` | máy đọc của Apple chỉ đi tới. Muốn lùi phải tạo cái mới với `timeRange` |
| Dựng đứng hình | góc xoay trong file | `preferredTransform`, đọc bằng `load(.preferredTransform)` (bản đồng bộ đã bị bỏ từ iOS 16) | chỉ nhận 0/90/180/270; phép lật hoặc nghiêng thì trả `unsupported_rotation` |
| Đổi YUV sang màu | libyuv, theo bảng màu của file | xin `kCVPixelFormatType_32BGRA` hoặc tự đổi bằng vImage | **nguồn lệch lớn nhất có thể có.** Android đã phải khớp từng giá trị với Python. Xem "So khớp" |
| Chạy mô hình | `PoseLandmarker`, `IMAGE`, CPU | `PoseLandmarker`, `.image`, `MPImage(pixelBuffer:)` | giữ `IMAGE` ("Resets temporal tracking state on every call") để mỗi vùng được nhìn độc lập như trên Android |
| Cắt một vùng | tự cắt rồi đưa vào mô hình | cắt `CVPixelBuffer` rồi tạo `MPImage` | cùng quy tắc làm tròn, cùng đệm viền |
| Một luồng riêng | `arty-pose` | một `DispatchQueue` nối tiếp | không chạy trên luồng giao diện; không dùng `.liveStream` vì chế độ đó **bỏ khung hình khi bận** |
| Hủy | `cancel` trả lời ngay | `cancelReading()` cộng với cờ kiểm giữa hai bước | Android hủy dưới 0,2 giây; đặt cùng mức |
| Bộ nhớ | tối đa 2 khung đang giữ | `autoreleasepool` quanh từng khung; `alwaysCopiesSampleData = false` | vùng đệm của `CVPixelBuffer` chỉ có ít chỗ: giữ quá lâu thì bộ đọc đứng |
| Chạy nền | phiên bị dừng khi app xuống nền | `AVError.operationInterrupted` | iOS có thể cắt bộ giải mã phần cứng khi app xuống nền. Phải trả `cancelled`, không trả "video hỏng" |
| GPU | không dùng | Metal qua `delegate` | chỉ thử sau khi CPU đã khớp; đo riêng, vì số có thể khác |

**Điều kiện dựng** (theo trang cài đặt của Google, đọc 01/01/2027): `MediaPipeTasksVision` qua Swift Package Manager từ bản 1.5.0, iOS 15.0 trở lên, Xcode 26, trình giả lập arm64 trên máy Mac Apple Silicon. Dự án đã đặt mức iOS 15.0. ARTY đang khóa MediaPipe **1.4.0** trên Android; hai bên phải cùng một bản trước khi so số, nên cần quyết định nâng Android hoặc tìm đúng bản 1.4.0 cho iOS.

## Lỗi phải giống nhau

Dart chỉ biết mã lỗi, không biết nền tảng. Swift trả đúng các mã Kotlin đang trả, không kèm lời hay đường dẫn:

- File: `file_missing`, `file_empty`, `file_too_large`, `not_a_video`, `no_video_track`, `unsupported_container`, `unsupported_rotation`, `unsupported_pixel_aspect`, `unsupported_pixel_format`, `duration_invalid`, `clip_too_long`, `too_many_frames`, `no_frames`.
- Giải mã: `decode_unsupported`, `decode_failed`, `decode_stalled`, `convert_failed`, `preview_failed`, `frame_missing`, `frame_unknown`.
- Mô hình: `model_missing`, `model_unknown`, `model_size_mismatch`, `model_checksum_mismatch`, `model_load_failed`, `inference_failed`.
- Gọi sai: `not_open`, `busy`, `not_following`, `no_frame`, `invalid_region`, `invalid_positions`, `invalid_size`, `cancelled`.

"Máy này chưa có bộ đo" là chuyện khác với "mô hình không mở được". App phân biệt hai việc này ở phía Dart, trước khi gọi xuống native.

## Dữ liệu riêng tư

- Android đã bỏ phần gửi số liệu sử dụng của MediaPipe và không xin quyền mạng. iOS không có quyền mạng để bỏ: **phải đọc mã và bắt gói tin** để chứng minh `MediaPipeTasksVision` không gửi gì, trước khi dùng với video người thật.
  Chưa chứng minh được thì không dùng với video người thật.
- Chọn video bằng `PHPicker`: app chỉ nhận video người dùng chọn, không xin quyền xem cả thư viện.
- Video nằm trong vùng riêng của app, không vào iCloud (`isExcludedFromBackup`), khóa cùng máy (`NSFileProtectionComplete`) và bị xóa khi kết thúc phiên.
- Khai bản kê riêng tư (`PrivacyInfo.xcprivacy`) cho app và cho MediaPipe. Ba mục này là kiến thức chung, chưa tra lại tài liệu của Apple.
- Máy Mac thuê: không đưa clip người thật hay khóa bí mật lên đó.
- Không ghi đường dẫn, tên file hay khung hình vào nhật ký.

## So khớp trước khi tin

Làm theo đúng thứ tự này; bước sau chỉ chạy khi bước trước đạt.

1. **Thời gian:** cùng danh sách thời điểm với Python trên các clip trong `tests/fixtures/pose/generated` (kể cả nhịp không đều, xoay, HEVC).
2. **Màu:** so từng khung với Python như `prompt13-frame-parity.json`.
3. **Mô hình:** lệch điểm khớp so với Android trên cùng khung.
4. **Cả quãng:** cùng `answers_sha256`, hoặc mức lệch góc do Owner duyệt nếu không thể bằng nhau từng bit.
5. **Hủy, đóng, xuống nền, hết bộ nhớ, video hỏng:** các ca của `PoseSessionTest`.
6. **iPhone thật:** thời gian, bộ nhớ, nhiệt độ.

Phần Dart đã kiểm được mà không cần iPhone: các phép thử dùng một phía native giả nói đúng hợp đồng này.

## Cần gì để bắt đầu

| Cần | Ai |
|---|---|
| Máy Mac Apple Silicon có Xcode 26, hoặc dịch vụ dựng thuê | Owner (có chi phí) |
| Tài khoản Apple để cài lên iPhone | Owner |
| Một ADR chọn đường A hay B và bản MediaPipe | Owner duyệt |

Ước lượng cỡ việc: phần Swift khoảng bằng phần Kotlin đang có; phần mất thời gian nhất là so khớp màu và thời gian, không phải chạy được mô hình.

## Nguồn

Đọc ngày 01/01/2027: [Pose Landmarker](https://developers.google.com/edge/mediapipe/solutions/vision/pose_landmarker), [cài đặt iOS](https://developers.google.com/edge/mediapipe/solutions/setup_ios), [mediapipe_vision](https://pub.dev/packages/mediapipe_vision), [AVAssetReader](https://developer.apple.com/documentation/avfoundation/avassetreader), [alwaysCopiesSampleData](https://developer.apple.com/documentation/avfoundation/avassetreaderoutput/alwayscopiessampledata) (bị bỏ từ iOS 27), [preferredTransform](https://developer.apple.com/documentation/avfoundation/avassettrack/preferredtransform), [operationInterrupted](https://developer.apple.com/documentation/avfoundation/averror-swift.struct/operationinterrupted). Các ý về vùng đệm `CVPixelBuffer`, `autoreleasepool` và việc bị cắt khi xuống nền là hiểu biết chung, **chưa kiểm trên máy**.
