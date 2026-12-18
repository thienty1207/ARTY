# SPEC-002 · Video Input

| Mục | Nội dung |
|---|---|
| Ngày, giờ và múi giờ | 18/12/2026, giờ Việt Nam (UTC+7) |
| Phiên bản được kiểm tra | Nhánh `main`, base `6a08a18`. SHA của commit cuối được ghi ở mục [Git và CI](#git-và-ci) và trong [STATUS](../../../docs/STATUS.md#handoff-log) (dòng `claude-s002-video-input-20261218`). |
| Phạm vi | F09, F11, F25, B01 — chọn hai clip local (video của bạn + video tham chiếu), quyền sử dụng và đồng ý xử lý, kiểm tra kỹ thuật + chất lượng, manifest v1 `ready`/`rejected` cho SPEC-003. Không upload, không backend, không AI, không bắt đầu SPEC-003. |
| Môi trường | Windows 11; Flutter 3.50.3 / Dart 3.14.3; Android Emulator API 37 x86_64 (`Medium_Phone_API_37.0`, `emulator-5554`, bản build **debug**); Brave/Edge cho bản web preview; Python 3.14.11 + PyAV (trong image `arty-worker`) chỉ để sinh fixture và đối chiếu |
| Gói mới (đã khóa trong `pubspec.lock`) | `image_picker 1.2.4` (Android impl `0.8.13+25`), `video_player 2.14.1` (Android impl `2.13.0`), `path_provider 2.1.7`, dev: `pigeon 31.0.0`, `integration_test` (SDK) |
| Dữ liệu và dịch vụ | Fixture video tổng hợp do PyAV tạo (`tests/fixtures/video/generate_fixtures.py`, git-ignore thư mục `generated/`); không video cá nhân; không gọi mạng; không backend/Docker khi chạy app |
| Trạng thái SPEC | IN_REVIEW (theo [STATUS](../../../docs/STATUS.md#s002)); UI: PENDING OWNER REVIEW |

Quyết định kiến trúc: [ADR-023](../../../docs/DECISIONS.md#adr-023). Giới hạn đã được Owner duyệt cho S002: mỗi clip tối đa **60 000 ms** và **100 000 000 byte** (bao gồm giá trị bằng giới hạn; vượt là từ chối), khuyến nghị 10–30 s (chỉ là lời khuyên, không bao giờ từ chối), đúng 2 clip, kỹ thuật duy nhất `shooting_basic`.

## Kết quả từng tiêu chí

| ID | Lệnh hoặc bước | Mong đợi | Thực tế | Kết quả | Bằng chứng |
|---|---|---|---|---|---|
| S002-T01 | Android emulator thật, `flutter drive … video_input_flow_test.dart`: chọn clip dọc 12 s + clip ngang 15 s, trả lời câu hỏi, đồng ý xử lý, bấm Chuẩn bị | Hiển thị thumbnail, thời lượng, trạng thái ready | Thumbnail thật (JPEG do Kotlin tạo), `12.0 s · … · portrait`, `15.0 s · … · landscape`, banner "Videos ready" và manifest `ready` | PASS (tự động, thiết bị ảo) | `ui/android-native-two-clips-need-answers.png`, `ui/android-native-ready.png`, `logs/android-flow-metrics.txt`; web: `ui/web-devicepreview-real-flow-after-pick.png` |
| S002-T02 | Cùng test: `fake_video.mp4` (văn bản đổi đuôi .mp4), `truncated.mp4`, `empty.mp4`, `duration_61s.mp4`, `size_over_100mb.mp4`; thêm 8 mốc biên thời lượng + 4 mốc biên dung lượng ở unit test | Từ chối, không tạo job | Từ chối đúng lý do (`notAVideo`, `corruptFile`, `emptyFile`, `durationExceeded`, `sizeExceeded`), có hướng dẫn cho người dùng; không có manifest `ready`, không có network | PASS | `logs/android-probe-matrix.json`, `ui/android-native-rejected-*.png`, `test/video_input/video_validator_test.dart` |
| S002-T03 | **Nhánh 1 — thiếu consent**: mọi thứ khác đủ, chưa tick consent, bấm Chuẩn bị. **Nhánh 2 — không đủ toàn thân**: trả lời "Không" cho câu toàn thân | Nhánh 1: không đi tiếp, không upload. Nhánh 2: cảnh báo rõ | Nhánh 1: danh sách "Còn thiếu: Hãy cho phép phân tích…", không có manifest, không có kết nối mạng. Nhánh 2: cảnh báo "Bạn cho biết không thấy đủ cả cơ thể…" nhãn **Bạn cho biết** (user_reported), chặn `ready` | PASS (tự động, thiết bị ảo) | `ui/android-native-missing-consent-blocks.png`, `ui/android-native-full-body-not-visible-warning.png`, test `video_input_controller_test.dart` + `video_input_screen_test.dart` |

Ghi chú T03: Owner đã chấp nhận cho PoC rằng "đủ toàn thân" là **tự đánh giá của người dùng** (nhãn `user_reported`), vì S002 chưa có pose (S003). Văn bản gốc của T03 không đổi. ARTY không tuyên bố đã đo được toàn thân; chỉ độ sáng (`measured`, chỉ cảnh báo, ngưỡng heuristic 0,12 luma trung bình) và các số liệu kỹ thuật là đo được.

PASS ở đây là kết quả kiểm tra tự động và thao tác trên **emulator**; chưa có thiết bị Android vật lý và chưa có iPhone/iOS native (xem giới hạn). Chọn file bằng trình chọn hệ thống thật không thể điều khiển trong test: test thay đúng một thứ là picker bằng bản trả về file fixture; mọi thứ còn lại (probe Kotlin, thumbnail, đo độ sáng, `video_player`, UI) là thật.

## Lệnh đã chạy và kết quả

Thư mục `frontend/` trừ khi ghi khác.

| Kiểm tra | Lệnh | Kết quả |
|---|---|---|
| Khóa phụ thuộc | `flutter pub get --enforce-lockfile` | PASS |
| L10n | `flutter gen-l10n` | PASS (en + vi, không còn chuỗi cứng) |
| Định dạng | `dart format --output=none --set-exit-if-changed lib/main.dart lib/app.dart lib/core lib/features lib/shared lib/platform test tool integration_test test_driver` | PASS (59 file, 0 thay đổi) |
| Phân tích | `flutter analyze` | PASS, No issues found |
| Test đơn vị + widget | `flutter test` | PASS: 220 test (193 nằm trong `test/video_input`: validator + mốc biên, session, manifest golden, controller, màn hình, ma trận bố cục và accessibility) |
| Probe Android thật | `flutter test integration_test/android_probe_test.dart -d emulator-5554` (kèm `scripts/s002_android_fixtures.ps1 -WaitForApp`) | PASS 22/22 — `logs/android-probe-matrix.json` |
| Luồng đầy đủ Android thật | `flutter drive --driver=test_driver/integration_test.dart --target=integration_test/video_input_flow_test.dart -d emulator-5554` | PASS 11/11 — `logs/android-flow-metrics.txt` |
| APK debug | `flutter build apk --debug` | PASS |
| Web debug | `flutter build web --debug --output build/web-debug` | PASS |
| Web release | `flutter build web --release --output build/web-release` | PASS |
| Release không chứa preview | (thư mục gốc) `python scripts/check_release_build.py --release frontend/build/web-release --debug frontend/build/web-debug` | PASS — ALL CHECKS PASSED, gồm hai dấu mới của S002 (`preview-session`, `Video input (SPEC-002)`); bản debug vẫn chứa chúng (đối chứng dương) |
| Backend | không chạy | NOT RUN — S002 không đổi backend |

Test hồi quy S001 (`flutter test`) vẫn xanh; chuỗi Home đổi từ ghi chú nền tảng sang nút **Phân tích mới** nên test shell được cập nhật tương ứng.

## Ma trận tương thích media (theo nền tảng)

Cột Android = probe Kotlin thật trên emulator API 37 (`logs/android-probe-matrix.json`). Cột PyAV = tham chiếu độc lập (`tests/fixtures/video/reference_metadata.json`). Cột Web/iOS: xem chú thích.

| Fixture | PyAV (tham chiếu) | Android emulator (thật) | Web (`video_player`) | iOS |
|---|---|---|---|---|
| MP4 H.264 dọc 12 s | 12 000 ms, 360×640 | ACCEPT, mp4/h264, rot 0, 25 fps, thumbnail 270×480 | mở được; thời lượng + kích thước đọc đúng; không có codec/fps (xem dưới) | NOT RUN |
| MP4 H.264 ngang 15 s | khớp | ACCEPT | — | NOT RUN |
| MP4 HEVC 8-bit | khớp | ACCEPT, decode supported | không đo | NOT RUN |
| MOV H.264 / MOV HEVC | khớp | ACCEPT, container `mov` | không đo | NOT RUN |
| HEVC 10-bit | khớp | **REJECT codecUnsupported** (emulator không có decoder HEVC 10-bit; không có thumbnail). Đúng: không giả vờ hỗ trợ | không đo | NOT RUN |
| Xoay 90° | rot 90 | ACCEPT, rot **270** (quy ước chiều kim đồng hồ của Android) → hiển thị dọc 360×640, cùng hướng hiển thị | không đo | NOT RUN |
| VFR | 8 400 ms | ACCEPT, 24,286 fps trung bình | không đo | NOT RUN |
| Có tiếng | — | ACCEPT, audio=true | không đo | NOT RUN |
| Chỉ có tiếng | 0 video stream | REJECT noVideoTrack | không đo | NOT RUN |
| 3GP (brand `3gp6`, H.264) | — | REJECT containerUnsupported (container báo `3gp6`, không bị coi là MP4) | không đo | NOT RUN |
| Văn bản đổi đuôi .mp4 | InvalidData | REJECT notAVideo | không đo | NOT RUN |
| File cắt cụt (mất moov) | InvalidData | REJECT corruptFile | không đo | NOT RUN |
| File 0 byte | — | REJECT emptyFile | không đo | NOT RUN |
| 60,000 s / 61,000 s | 60 000 / 61 000 ms | ACCEPT / REJECT durationExceeded | không đo | NOT RUN |
| 100 000 000 B / 100 000 001 B | — | ACCEPT / REJECT sizeExceeded | không đo | NOT RUN |
| Độ sáng | — | tối 0,024; sáng 0,788 (luma trung bình 0–1) | không có (null) | NOT RUN |

Web: đã chạy luồng thật với trình chọn tệp của trình duyệt (clip dọc 12 s → "12.0 s · portrait · Needs your answers", `ui/web-devicepreview-real-flow-after-pick.png`). Probe web chỉ biết thời lượng, kích thước ảnh và dung lượng; container/codec/fps/xoay/độ sáng/thumbnail là `null` (không biết) — không bịa. Chưa chạy toàn bộ ma trận trên web (LIMITED); trường hợp từ chối của web chỉ được kiểm tra qua unit/widget test vì thử tự động thao tác file chooser lần thứ hai không thành công trong phiên này.

iOS native (AVFoundation): **NOT RUN / không viết** — không có Mac. Trên iOS, app sẽ dùng probe `video_player` như web (cùng giới hạn), cần xác minh trên thiết bị thật trong bước sau.

## Hiệu năng và tài nguyên (đo thật, bản debug, emulator, không phải thiết bị thật)

| Số đo | Giá trị | Cách đo |
|---|---|---|
| Probe Kotlin mỗi clip (không gồm UI) | thay đổi theo lần chạy: 110–300 ms khi máy ảo ổn định (lần chạy đầu tiên), tới ~2,5 s ở một lần chạy khác khi emulator đang bận; xem cột `ms` trong file | `logs/android-probe-matrix.json`, `ms` cho từng fixture |
| Từ lúc chọn đến lúc UI hiện clip | 2,2–2,7 s ở lần chạy đầu (emulator yên tĩnh); 6,3–16 s ở lần chạy cuối trên mã đã sửa, khi emulator hoặc máy đang bận (cùng mức chậm xuất hiện ở test probe độc lập). Gồm animation sheet và thời gian chờ của test. Dao động lớn giữa các lần chạy nghĩa là số đo này chưa đủ tin cậy để cam kết ngân sách hiệu năng | `logs/android-flow-metrics.txt` — không phải độ trễ người dùng cảm nhận được thuần túy |
| Thay clip 12 lần liên tiếp | RSS tiến trình 513 → 528 MB (+15 MB) ở lần 1 và 524 → 543 MB (+19 MB) ở lần cuối (bản debug, đo bằng `ProcessInfo.currentRss`); mỗi lần thay 2,1–2,2 s (lần 1) và 6,3–8,5 s (lần cuối) | cùng file; ngưỡng test < +80 MB |
| Bộ nhớ video | video không được nạp vào heap Dart; chỉ đường dẫn, thumbnail ≤ 480 px | thiết kế + test |

Không có số FPS hay độ chính xác nào được tuyên bố. Chưa đo trên thiết bị thật hoặc bản release.

## Quyền riêng tư và an toàn (đã kiểm chứng)

- Không kết nối mạng trong toàn bộ luồng (test với `HttpOverrides` ở unit test và trên emulator).
- Manifest không chứa đường dẫn, tên file, thumbnail hay media (golden `tests/contract/video_manifest.v1.example.json`, test riêng).
- Không log đường dẫn/PII; mã lỗi hiển thị cho người dùng là văn bản đã chọn sẵn.
- ARTY chỉ xóa tệp nằm trong thư mục tạm của chính nó (hai lớp kiểm tra `isPathInside`); fixture và video gốc của người dùng không bao giờ bị xóa (`ownedByArty=false`).
- Không xin quyền camera/mic/lưu trữ; picker hệ thống chỉ trả về file được chọn.
- Rút lại consent hủy phép đo độ sáng đang chạy, xóa kết quả đã đo và hủy manifest.
- Không có thay đổi backend, không Docker, không PostgreSQL, không lockfile Python.

## Giao diện

| Mục | Nội dung |
|---|---|
| Trạng thái UI | **PENDING OWNER REVIEW** |
| Mở preview | Từ thư mục gốc repo: `scripts\preview.ps1` (Brave: `http://localhost:8080`). Điện thoại cùng Wi-Fi: `scripts\preview.ps1 -Lan` (URL và QR hiện trong Preview gallery; không đưa IP riêng vào Git) |
| Đường vào | Home → **Phân tích mới** (route thật `/analysis/new`, picker và probe thật). Debug gallery: **Preview gallery → Video input (SPEC-002)** gồm "Màn hình thật" và 13 trạng thái synthetic: trống, đang chờ picker, đang kiểm tra, một clip cần trả lời, không phải video, codec không hỗ trợ, quá dài, quá lớn, không truy cập được, không thấy đủ cơ thể, thiếu sáng, thiếu consent, sẵn sàng |
| Ảnh Android emulator (thật, native) | `ui/android-native-*.png` — màn hình Home, màn hình trống, hai clip chờ trả lời, thiếu consent, sẵn sàng, bị từ chối (>60 s, >100 MB, không phải video), cảnh báo toàn thân, trình xem trước đang phát. Lưu ý: nút xanh tròn góc trên phải là thanh công cụ Device Preview của bản debug; bản release không có |
| Ảnh web (Device Preview, **không phải native**) | `ui/web-devicepreview-iphone-portrait-{light,dark}-en-<trạng thái>-{top,scrolled}.png`; luồng web thật: `ui/web-devicepreview-real-flow-*.png`. Preset iPhone, hướng dọc, ngôn ngữ en; giao diện tối chỉ chụp cho 4 trạng thái chính |
| Ma trận bố cục tự động | widget test: 13 trạng thái × en/vi × sáng/tối; 4 trạng thái × 5 kích thước (320×568, 390×844, 844×390 ngang, 768×1024 và 1024×768 tablet) × cỡ chữ 1× và 2×; không overflow; hướng dẫn tap target (Android + iOS), nhãn và tương phản của Flutter đều PASS |
| Release | `scripts/check_release_build.py` PASS: bản release không chứa gallery/scenario S002 |
| Duyệt giao diện | Chưa duyệt. Owner cần xem ảnh/preview và phản hồi. Chưa chụp ảnh Device Preview cho tiếng Việt, tablet và ngang (chỉ có trong test tự động) |

## Git và CI

| Commit | Nội dung |
|---|---|
| `90e224f` | ADR-023 và bắt đầu S002 (docs) |
| `618335f` | Domain, controller, adapters, probe Android, fixture, test probe |
| `9f168bc` | Màn hình Video Input, gallery, test widget và test trên thiết bị |
| commit tài liệu cuối | Báo cáo, ảnh chụp, STATUS (SHA: xem `git log`) |

GitHub Actions chạy trên `9f168bc`: run [`50275583974`](https://github.com/thienty1207/ARTY/actions/runs/50275583974) kết luận **success**, ba job đều xanh (Backend, Backend test isolation, Flutter: pub get --enforce-lockfile, format, analyze, test, build web debug + release, release smoke). CI không build APK và không chạy test trên thiết bị; hai việc đó chỉ có bằng chứng cục bộ ở trên. Kết quả CI của commit tài liệu cuối được ghi trong dòng bàn giao nếu khác.

## Giới hạn và việc còn mở

- Không có thiết bị Android vật lý, không có iOS native (NOT RUN). Mọi số đo là emulator + bản debug.
- Emulator không giải mã được HEVC 10-bit; kết quả từ chối là đúng cho emulator đó, **không** chứng minh thiết bị thật cũng vậy.
- Trình chọn video của hệ thống không điều khiển tự động được; chỉ ghi nhận luồng web với file chooser của trình duyệt. Luồng chọn thật trên điện thoại do Owner thử.
- Probe web/iOS không biết codec/container/fps/xoay/độ sáng; clip HEVC 10-bit có thể được chấp nhận ở đó nhưng S003 sẽ gặp lỗi giải mã — cần chặn ở S003 hoặc viết probe iOS native.
- "Đủ toàn thân", "một người", "đủ sáng" là câu trả lời của người dùng; S003 sẽ đo bằng pose.
- Ngưỡng độ sáng 0,12 chỉ là heuristic cảnh báo, chưa hiệu chuẩn trên dữ liệu thật.
- Chưa có Vietnamese/tablet/landscape trong ảnh chụp (đã có test tự động).
- Lockfile tăng ~480 dòng do 5 gói mới; đã soát cây phụ thuộc theo `pubspec.lock` nhưng chưa rà từng giấy phép gói con ngoài các gói chính (image_picker, video_player, path_provider: BSD-3 của flutter.dev/packages).
- `kotlin.incremental=false` trong `android/gradle.properties` là cách xử lý lỗi biên dịch Kotlin khi dự án (ổ D:) và pub cache (ổ C:) khác ổ trên Windows; tắt compile tăng dần chỉ làm build chậm hơn.

## Bàn giao cho SPEC-003 (chưa bắt đầu)

- Hợp đồng: manifest v1 (`tests/contract/video_manifest.v1.example.json`, `lib/features/video_input/domain/video_manifest.dart`). `status: ready` chỉ khi đủ hai clip hợp lệ, quyền, trả lời, consent, chân thuận, góc quay.
- Đường dẫn file không nằm trong manifest; SPEC-003 lấy qua `VideoInputController.mediaFor(clipId)` trong cùng phiên (`LocalMediaRef`).
- `measured_brightness` chỉ có khi đã consent; các câu trả lời là `user_reported`.

## Bàn giao

- Kết quả: T01–T03 PASS tự động trên emulator; UI **PENDING OWNER REVIEW**; SPEC ở IN_REVIEW. Chưa DONE (cần Owner duyệt UI và xác nhận trên thiết bị).
- Bước tiếp theo: Owner xem ảnh/preview, thử luồng trên điện thoại thật, phản hồi; sau đó mới quyết định DONE và bắt đầu SPEC-003.
