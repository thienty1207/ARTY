# Đánh giá sẵn sàng cho SPEC-002 (chỉ đánh giá, chưa triển khai)

Ngày 16/12/2026 · Claude Code · HEAD tại thời điểm viết: xem [STATUS](../../../../docs/STATUS.md). Tài liệu này **không** mở SPEC-002. Không thêm dependency, màn hình, quyền Android/iOS hay logic nghiệp vụ. ADR-010 và ADR-011 vẫn **Proposed**. Chỉ owner cho phép bắt đầu S002.

Nguồn: [SPEC-002](../../../../docs/specs/SPEC-002-VIDEO-INPUT.md) (F09, F11, F25, B01), [ARCHITECTURE](../../../../docs/ARCHITECTURE.md) và kết quả chạy thật trong báo cáo S001. Mục nào là suy luận từ tài liệu gói thì ghi rõ "chưa chạy".

## 1. Những gì đã chứng minh được cho S002

| Điều kiện | Bằng chứng | Mức |
|---|---|---|
| Worker đọc được MP4/MOV, H.264 và HEVC, thêm HEVC 10-bit | Cổng `check_video_libs` (PyAV `codec_context`), 18 PASS trong image worker/dev | Dữ liệu tổng hợp |
| Mốc thời gian VFR được giữ (`[0,33,84,124,170]` ms) | Cùng cổng, cùng smoke của Codex | Dữ liệu tổng hợp |
| Metadata xoay 90° đọc được | Cùng cổng | Dữ liệu tổng hợp |
| File giả video bị từ chối | Cùng cổng (`pyav_rejects_invalid_input`) | Dữ liệu tổng hợp |
| Giới hạn "xác thực bằng probe, không tin extension/MIME" khả thi trong worker | PyAV mở container và đọc stream, không cần lệnh `ffprobe` | Dữ liệu tổng hợp |
| Cài và build app Android (debug) | APK debug 161.060.318 byte, chạy trên emulator API 37, 0 crash | Chỉ shell hiện tại, chưa có chọn file |

## 2. Những gì **chưa** chứng minh

- Video quay thật từ iPhone/Android (HEVC, HDR, Dolby Vision, Live Photo, slo-mo, nhiều track).
- Rotation hiển thị đúng trên thiết bị và trong `video_player` (mới đọc metadata ở worker).
- Bộ nhớ và thời gian khi probe clip 60 giây / 100 MB (giới hạn đề xuất của SPEC-002 §3). Không có benchmark.
- Thumbnail: chưa chọn cách (client hay worker), chưa đo.
- Hành vi trên iOS thật cho picker và quyền ảnh. Không build iOS trên Windows.

## 3. Phụ thuộc Flutter cần nhắc owner (chưa thêm)

`flutter pub add <gói> --dry-run` đã chạy để biết **có giải được** với Flutter 3.50.3 / Dart 3.14.3 hiện tại. Dry-run không sửa `pubspec.yaml` hay `pubspec.lock` (đã kiểm tra `git status`). Chưa cài, chưa build, chưa chạy.

| Gói | Giải được với SDK hiện tại | Dùng cho | Ghi chú cần quyết định |
|---|---|---|---|
| `image_picker` 1.2.4 | Có | Chọn video từ thư viện/camera (F09, F25); có adapter web | Trên Android 13+ dùng Photo Picker hệ thống nên thường không cần quyền đọc ảnh. Cần chốt có cho quay trực tiếp bằng camera trong PoC hay không (S002 chỉ nói "chọn clip"). |
| `file_picker` 13.6.3 | Có | Phương án thay thế khi cần chọn từ file (MP4/MOV) | Trùng chức năng với `image_picker`; chọn một. |
| `video_player` 2.14.1 | Có | Xem lại clip và thumbnail khung đầu | Khả năng giải mã HEVC/10-bit phụ thuộc phần cứng và hệ điều hành của máy, **không** do ARTY kiểm soát. Cần ma trận thiết bị. |
| `path_provider` 2.1.6 | Có | Thư mục tạm cho clip đã chọn và dọn file tạm | Cần quy tắc dọn file tạm (B01: video riêng tư mặc định). |
| `permission_handler` 13.1.1 | Có | Chỉ cần nếu có camera/mic hoặc đọc thư viện kiểu cũ | **Có thể không cần** nếu chỉ dùng picker hệ thống. Thêm quyền làm đổi manifest và Info.plist, nên cần ADR hoặc xác nhận của owner. |
| `video_thumbnail` 0.5.6 | Có | Tạo thumbnail phía client | Gói ít được bảo trì hơn nhóm trên; cân nhắc tạo thumbnail ở worker bằng PyAV (đã chạy được) hoặc dùng khung đầu của `video_player`. Cần quyết định. |

`dio` và `drift` chưa thêm vì S001 không cần; S002 PoC dùng file local nên có thể chưa cần mạng (SPEC-002 §2: "PoC dùng file local").

## 4. Quyết định cần owner trước khi bắt đầu S002

1. **Chọn clip từ đâu**: chỉ thư viện, hay thêm camera? (ảnh hưởng quyền và ADR.)
2. **Thumbnail ở đâu**: client (`video_player` hoặc gói thumbnail) hay worker (PyAV)? Với PoC dùng file local, client có thể đủ.
3. **Ma trận thiết bị tối thiểu** cho HEVC, 10-bit và xoay. Hiện chỉ có iPhone 17 Pro Max của owner, emulator Android API 37 và dữ liệu tổng hợp. Xem [ghi nhớ responsive](../../../../docs/STATUS.md) nếu có.
4. **Có cần `ffmpeg`/`ffprobe` CLI không** (ARCHITECTURE: worker dùng FFprobe cho bước upload ở S008). Hiện image **không có** hai lệnh này; PyAV đủ cho probe ở mức đã thử. CLI chỉ có lý do nếu cần cô lập tiến trình và giới hạn CPU/RAM/thời gian cho file không tin cậy. Đánh giá lại ở S008, không cài sớm.
5. **Dọn file tạm và bộ nhớ**: quy tắc xóa clip tạm khi huỷ, lỗi hoặc xong; trần kích thước (SPEC-002 đề xuất 60 giây/100 MB, "cấu hình được").
6. **ADR-010 và ADR-011** vẫn Proposed. Em không đổi trạng thái hai ADR này.

## 5. Rủi ro đã biết

- Import thư viện thành công không chứng minh runtime chạy được (bài học MediaPipe `libEGL.so.1`). Mọi thư viện native mới cần một thao tác thật trong cổng, không chỉ `import`.
- Flutter Web preview (iPhone qua Safari) dùng adapter khác nền tảng thật; chọn file trên web không chứng minh hành vi trên iOS/Android native.
- `video_player` trên emulator x86_64 không đại diện cho giải mã phần cứng HEVC của máy thật.
