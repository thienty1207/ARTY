# SPEC-002 · Video Input

| Mục | Nội dung |
|---|---|
| Ngày, giờ và múi giờ | 18/12/2026, giờ Việt Nam (UTC+7). Bản này **thay thế** báo cáo ngày 18/12 buổi trước (xem [Thay đổi so với báo cáo trước](#thay-đổi-so-với-báo-cáo-trước)). |
| Phiên bản được kiểm tra | Nhánh `main`. Các commit nằm ở mục [Git và CI](#git-và-ci); dòng bàn giao: [STATUS](../../../docs/STATUS.md#handoff-log) (`claude-prompt05-20261218`). |
| Phạm vi | F09, F11, F25, B01 — chọn hai clip local (video của bạn + video tham chiếu), quyền sử dụng và đồng ý xử lý, kiểm tra kỹ thuật + chất lượng, manifest v1 `ready`/`rejected` cho SPEC-003. Không upload, không backend, không AI, không bắt đầu SPEC-003. |
| Môi trường | Windows 11; Flutter 3.50.3 / Dart 3.14.3; Android Emulator API 37 x86_64 (`Medium_Phone`, `emulator-5554`, bản **debug**, khởi động `-no-snapshot`); Edge (Playwright) cho bản web; Python 3.14 + PyAV chỉ để sinh fixture và đối chiếu |
| Gói mới (khóa trong `pubspec.lock`) | `image_picker 1.2.4` (Android `0.8.13+25`, iOS `0.8.13+16`), `video_player 2.14.1`, `path_provider 2.1.7`, dev: `pigeon 31.0.0`, `integration_test` (SDK). **Đợt này không thêm gói nào** (`pubspec.yaml` và `pubspec.lock` không đổi; `flutter pub get --enforce-lockfile` PASS) nên không có giấy phép mới cần rà. |
| Dữ liệu và dịch vụ | Fixture video tổng hợp (`tests/fixtures/video/generate_fixtures.py`, `generated/` bị git-ignore); không video cá nhân; không gọi mạng; không backend/Docker khi chạy app |
| Trạng thái SPEC | IN_REVIEW (theo [STATUS](../../../docs/STATUS.md#s002)); UI: **PENDING OWNER REVIEW** (giao diện đã được thiết kế lại ở PROMPT-05, Owner chưa duyệt) |

Quyết định kiến trúc: [ADR-023](../../../docs/DECISIONS.md#adr-023) (giới hạn mỗi clip tối đa **60 000 ms** và **100 000 000 byte**, bao gồm giá trị bằng giới hạn; khuyến nghị 10–30 s chỉ là lời khuyên; đúng 2 clip; kỹ thuật duy nhất `shooting_basic`). Hướng sản phẩm mới: [ADR-024](../../../docs/DECISIONS.md#adr-024), thiết kế: [DESIGN](../../../docs/DESIGN.md).

## Thay đổi so với báo cáo trước

Codex rà báo cáo ngày 18/12 và nêu các điểm sau. Mỗi điểm có nguyên nhân gốc, test hồi quy viết trước khi sửa và bằng chứng chạy lại. Chi tiết nằm ở dòng bàn giao và commit `2e17cf1`.

| Mã | Phát hiện | Nguyên nhân gốc | Sửa ở nguồn | Test hồi quy | Kết quả |
|---|---|---|---|---|---|
| A1 | Rút consent không hủy việc đo độ sáng đang chạy bên native | Chỉ bỏ kết quả ở phía Dart; tác vụ Kotlin vẫn chạy tới hết | `CancelToken` thuần Dart + Pigeon `cancel(taskId)` + `Task` native có cờ cancelled/started/replied, một worker, `close()` từ `cleanUpFlutterEngine`; controller đua cuộc gọi native với `token.whenCancelled` | `test/video_input/video_input_remediation_test.dart`, `test/platform/android_media_probe_test.dart`, `integration_test/android_cancel_test.dart` (8 ca, emulator thật) | PASS. Đo thật: baseline 12 khung / 1 320 ms; hủy ở 30 % → 5 khung / 468 ms; hủy ở 20 % → 4 khung / 335 ms; tác vụ kế tiếp sau hủy đọc đủ 12 khung; tác vụ đang xếp hàng hủy trong 21 ms, 0 khung (`logs/android-cancel-evidence.json`) |
| A2 | Manifest `rejected` vẫn có thể bị hiểu là "sẵn sàng" | `prepare()` trả manifest thô; UI chỉ xét "có manifest" | Kiểu `SessionAssessment` (`SessionIncomplete` / `SessionReady` / `SessionRejected`); `VideoManifest.fromJson` kiểm tra nhất quán; UI chỉ hiện "Videos ready" khi `status == ready`; `rejected` có panel riêng | `video_manifest_test.dart` (25), `video_input_remediation_test.dart`, `s002_acceptance_test.dart`, `video_input_screen_test.dart` (rejected không bao giờ ready) | PASS |
| A3 | Blob URL trên web có thể rò | Không có chủ sở hữu rõ ràng cho `blob:` URL | `BlobUrlOwner` đếm tham chiếu, thu hồi qua import có điều kiện | `arty_clip_files_test.dart` (`BlobUrlOwner`) + chạy thật trong trình duyệt (`tests/e2e/web_blob_lifecycle.sh`) | PASS. 20 lần thay clip: tạo 21, thu hồi 20, còn sống 1; sau Remove còn 0 (`logs/web-blob-lifecycle.txt`, chạy lại trên giao diện mới) |
| A4 | Kiểm tra dung lượng đến muộn | Probe/thumbnail chạy trước khi kiểm size | Từ chối theo `sizeBytes` trước khi mở file, trước thumbnail | `android_cancel_test.dart` ("quá giới hạn bị từ chối trước khi mở"; "đúng 100 000 000 byte vẫn được đọc") | PASS |
| A5 | Vòng đời file tạm | Xóa file dựa trên chuỗi đường dẫn | `ArtyClipFiles`: chỉ file thường, thư mục cha chuẩn hóa bằng `resolveSymbolicLinks` nằm trong thư mục ARTY sở hữu, chỉ đúng dạng bản sao của picker (Android `<cache>/<uuid>/<tên>`, iOS `<tmp>/image_picker_<guid><tên>`), không đệ quy | `arty_clip_files_test.dart`: 22 PASS + 1 SKIP (tạo symlink cho file bị Windows từ chối trên máy này → **LIMITED**) | PASS / LIMITED. Đã đọc mã `image_picker_android 0.8.13+25` và `image_picker_ios 0.8.13+16` để xác định vị trí bản sao. iOS: **NOT RUN** (không có Mac) |
| A6 | Chạy lại T01/T02/T03 sau sửa | — | — | Xem [Kết quả từng tiêu chí](#kết-quả-từng-tiêu-chí) | PASS trên emulator |
| A7 | Toàn vẹn bằng chứng | Số đếm test và ảnh chụp không khớp | Đối chiếu số đếm; xóa ảnh trùng byte; đo lại; đánh dấu bằng chứng cũ | Xem [Toàn vẹn bằng chứng](#toàn-vẹn-bằng-chứng) | Xong |

## Kết quả từng tiêu chí

| ID | Lệnh hoặc bước | Mong đợi | Thực tế | Kết quả | Bằng chứng |
|---|---|---|---|---|---|
| S002-T01 | Emulator thật, `flutter drive … video_input_flow_test.dart`: Add (clip dọc 12 s + clip ngang 15 s, mỗi clip qua bảng quyền) → Review (trả lời câu hỏi) → Confirm (chân thuận, góc quay, đồng ý) → Chuẩn bị | Thumbnail, thời lượng, trạng thái ready | Thumbnail thật (JPEG do Kotlin tạo), `12.0 s · 0.03 MB · portrait`, `15.0 s · 0.04 MB · landscape`, "Videos ready", manifest `ready`; nút Chuẩn bị bị khóa trong lúc đo độ sáng rồi mở | PASS (tự động, thiết bị ảo) | `ui/after/android-native-two-clips-added.png`, `…-review-needs-answers.png`, `…-review-answered.png`, `…-ready.png`, `logs/android-flow-metrics.txt` |
| S002-T02 | Cùng test: `fake_video.mp4`, `truncated.mp4`, `empty.mp4`, `duration_61s.mp4`, `size_over_100mb.mp4`; thêm mốc biên ở unit test (8 thời lượng, 4 dung lượng) | Từ chối, không tạo job | Từ chối đúng lý do (`notAVideo`, `corruptFile`, `emptyFile`, `durationExceeded`, `sizeExceeded`), có hướng khắc phục và nút "Replace video"; không manifest `ready`, không mạng | PASS | `logs/android-probe-matrix.json` (22/22 chạy lại), `ui/after/android-native-rejected-*.png`, `test/video_input/video_validator_test.dart` |
| S002-T03 | **Nhánh 1 — thiếu consent**: mọi thứ khác đủ, chưa bật consent, bấm Chuẩn bị. **Nhánh 2 — không đủ toàn thân**: trả lời "No" cho câu toàn thân | Nhánh 1: không đi tiếp, không upload. Nhánh 2: cảnh báo rõ | Nhánh 1: khung "Still needed — Allow analysis on this phone.", không manifest, không mạng. Nhánh 2: cảnh báo "You said the whole body is not visible…" nhãn **You reported** (`user_reported`) | PASS (tự động, thiết bị ảo) | `ui/after/android-native-missing-consent-blocks.png`, `…-full-body-not-visible-warning.png`, `video_input_controller_test.dart`, `video_input_screen_test.dart` |

Ghi chú T03: Owner chấp nhận cho PoC rằng "đủ toàn thân" là **tự đánh giá của người dùng** (`user_reported`) vì S002 chưa có pose (S003). ARTY không tuyên bố đã đo được toàn thân; chỉ độ sáng (`measured`, chỉ cảnh báo, ngưỡng heuristic 0,12) và số liệu kỹ thuật là đo được.

PASS là kết quả tự động trên **emulator**, chưa có thiết bị Android vật lý và chưa có iOS native. Picker hệ thống không điều khiển được trong test: test chỉ thay picker bằng bản trả về file fixture; probe Kotlin, thumbnail, đo độ sáng, `video_player` và UI là thật.

## Lệnh đã chạy và kết quả

Thư mục `frontend/` trừ khi ghi khác. Tất cả chạy ngày 18/12/2026 trên cây làm việc sau commit `b1efd54`.

| Kiểm tra | Lệnh | Kết quả |
|---|---|---|
| Khóa phụ thuộc | `flutter pub get --enforce-lockfile` | PASS; `pubspec.yaml`/`pubspec.lock` không đổi |
| L10n | `flutter gen-l10n` | PASS (en + vi) |
| Định dạng | `dart format --output=none --set-exit-if-changed lib/main.dart lib/app.dart lib/core lib/features lib/shared lib/platform test tool integration_test test_driver pigeons` | PASS (74 file, 0 thay đổi) |
| Phân tích | `flutter analyze` | PASS, No issues found |
| Test đơn vị + widget | `flutter test` | **PASS 379, SKIP 1**, 0 lỗi (344 + 1 skip nằm trong `test/video_input`). Skip duy nhất: tạo symlink file bị Windows từ chối → LIMITED |
| Probe Android thật | `flutter test integration_test/android_probe_test.dart -d emulator-5554` (kèm `scripts/s002_android_fixtures.ps1 -WaitForApp`) | PASS 22/22 — `logs/android-probe-matrix.json` (chạy lại ngày 18/12) |
| Hủy native Android | `flutter test integration_test/android_cancel_test.dart -d emulator-5554` (kèm script fixture) | PASS 8/8 — `logs/android-cancel-evidence.json` |
| Luồng đầy đủ Android thật | `flutter drive --driver=test_driver/integration_test.dart --target=integration_test/video_input_flow_test.dart -d emulator-5554` | PASS: **9 ca test** (bộ chạy in "+11" vì đếm thêm `setUpAll` và `tearDownAll`) — `logs/android-flow-metrics.txt` |
| Blob URL web thật | `tests/e2e/web_blob_lifecycle.sh` (Edge + Playwright) | PASS — `logs/web-blob-lifecycle.txt` |
| APK debug | `flutter build apk --debug` | PASS |
| Web debug | `flutter build web --debug --output build/web-debug` | PASS |
| Web release | `flutter build web --release --output build/web-release` | PASS |
| Release không chứa preview | (gốc repo) `python scripts/check_release_build.py --release frontend/build/web-release --debug frontend/build/web-debug` | PASS — ALL CHECKS PASSED (bản debug vẫn chứa dấu hiệu preview: đối chứng dương) |
| Nhất quán tài liệu | `python scripts/check_docs_consistency.py` | 21/21 PASS |
| Backend (S001) | `uv run pytest` trong `backend/` | **NOT RUN** ở máy này (test tích hợp bắt buộc stack dùng một lần, cần Docker; S002 không đổi backend). **Chạy trong CI**: run `50327863236` success, job Backend (Linux, PostgreSQL/Redis dùng một lần) và Backend test isolation đều xanh |
| iOS native | — | **NOT RUN** (không có Mac) |

## Toàn vẹn bằng chứng

| Việc | Kết quả |
|---|---|
| Số đếm test | Báo cáo cũ ghi 220 test (193 trong `video_input`), Codex đo 221/194: số đó thuộc cây **trước** khi sửa. Số hiện hành (đo lại, xem bảng trên): 379 PASS + 1 SKIP, trong đó `video_input` 344 + 1 SKIP. |
| "11/11" của luồng Android | Là 9 ca test + `setUpAll` + `tearDownAll` do bộ chạy `flutter drive` đếm. Số ca thật là **9**. |
| Ảnh chụp trùng byte | Ảnh BEFORE `missingConsent` giống hệt `ready` đã bị xóa khỏi `ui/before/` (xem `ui/before/before-metrics.md`). Ảnh AFTER: kiểm `md5sum` trên toàn bộ `ui/after/`, không có hai tệp trùng. Các cặp trùng ở bộ ảnh cũ (`ui/web-devicepreview-*`) thuộc giao diện đã bị thay thế. |
| Mục 4 528 ms trong ma trận probe | Là lần đo đầu của phiên emulator bận. Đã chạy lại: 19 mục, chậm nhất **380 ms**, mọi mục ≤ 380 ms (`logs/android-probe-matrix.json`). |
| Độ trễ và RSS đo lại | Từ lúc chọn đến lúc UI hiện clip: 2 538 ms (clip 1), 2 237 ms (clip 2), 2 212 ms (đúng 100 MB). Thay clip 12 lần: 2 086–2 299 ms mỗi lần; RSS 525 → 538 MB (+13 MB, ngưỡng test < +80 MB). Bản debug, emulator; gồm hoạt ảnh sheet và thời gian chờ của test, không phải độ trễ người dùng cảm nhận thuần túy. |
| Bằng chứng cũ | Ảnh `ui/android-native-*.png` và `ui/web-devicepreview-*.png` ở thư mục `ui/` chụp **giao diện một trang cũ** và là **bằng chứng đã bị thay thế (superseded)**. Ảnh hiện hành nằm ở `ui/after/`; ảnh trước thiết kế lại ở `ui/before/`. |
| Giấy phép | Không có gói mới trong đợt này. Ba gói chính (image_picker, video_player, path_provider) là BSD-3 của flutter.dev/packages (đã ghi từ trước); chưa rà từng giấy phép gói con ngoài các gói chính (xem giới hạn). |

## Ma trận tương thích media (theo nền tảng)

Cột Android = probe Kotlin thật trên emulator API 37 (`logs/android-probe-matrix.json`). Cột PyAV = tham chiếu độc lập (`tests/fixtures/video/reference_metadata.json`).

| Fixture | PyAV (tham chiếu) | Android emulator (thật) | Web (`video_player`) | iOS |
|---|---|---|---|---|
| MP4 H.264 dọc 12 s | 12 000 ms, 360×640 | ACCEPT, mp4/h264, rot 0, 25 fps, thumbnail 270×480 | mở được; thời lượng + kích thước đúng; không có codec/fps | NOT RUN |
| MP4 H.264 ngang 15 s | khớp | ACCEPT | — | NOT RUN |
| MP4 HEVC 8-bit | khớp | ACCEPT, decode supported | không đo | NOT RUN |
| MOV H.264 / MOV HEVC | khớp | ACCEPT, container `mov` | không đo | NOT RUN |
| HEVC 10-bit | khớp | **REJECT codecUnsupported** (emulator không có decoder HEVC 10-bit; không giả vờ hỗ trợ) | không đo | NOT RUN |
| Xoay 90° | rot 90 | ACCEPT, rot **270** (quy ước Android) → hiển thị dọc 360×640 | không đo | NOT RUN |
| VFR | 8 400 ms | ACCEPT, 24,286 fps trung bình | không đo | NOT RUN |
| Có tiếng | — | ACCEPT, audio=true | không đo | NOT RUN |
| Chỉ có tiếng | 0 video stream | REJECT noVideoTrack | không đo | NOT RUN |
| 3GP (brand `3gp6`, H.264) | — | REJECT containerUnsupported | không đo | NOT RUN |
| Văn bản đổi đuôi .mp4 | InvalidData | REJECT notAVideo | không đo | NOT RUN |
| File cắt cụt (mất moov) | InvalidData | REJECT corruptFile | không đo | NOT RUN |
| File 0 byte | — | REJECT emptyFile | không đo | NOT RUN |
| 60,000 s / 61,000 s | 60 000 / 61 000 ms | ACCEPT / REJECT durationExceeded | không đo | NOT RUN |
| 100 000 000 B / 100 000 001 B | — | ACCEPT / REJECT sizeExceeded | không đo | NOT RUN |
| Độ sáng | — | tối 0,024; sáng 0,788 (luma trung bình 0–1) | không có (null) | NOT RUN |

Web: probe chỉ biết thời lượng, kích thước ảnh và dung lượng; container/codec/fps/xoay/độ sáng/thumbnail là `null` (không biết), không bịa. Chưa chạy toàn bộ ma trận trên web (LIMITED). iOS native (AVFoundation): **NOT RUN / không viết**; iOS sẽ dùng probe `video_player` như web.

## Quyền riêng tư và an toàn (đã kiểm chứng)

- Không kết nối mạng trong toàn bộ luồng: test `HttpOverrides` (tầng Dart) và trên emulator. `HttpOverrides` không thấy lưu lượng của plugin native, nên có thêm bằng chứng tĩnh: `AndroidManifest.xml` chính **không khai báo quyền INTERNET** (chỉ debug/profile có), nên bản release không mở được socket, kể cả từ mã native.
- Manifest không chứa đường dẫn, tên file, thumbnail hay media (golden `tests/contract/video_manifest.v1.example.json`).
- Không log đường dẫn/PII; thông báo lỗi là văn bản chọn sẵn, không chứa đường dẫn hay ngoại lệ.
- ARTY chỉ xóa bản sao tạm do picker tạo trong thư mục của chính nó (xem A5); fixture và video gốc không bao giờ bị xóa (`ownedByArty=false`).
- Không xin quyền camera/mic/lưu trữ.
- Rút lại consent hủy phép đo độ sáng đang chạy (kể cả bên native), xóa kết quả đã đo và hủy manifest.
- Không có thay đổi backend, không Docker, không PostgreSQL, không lockfile Python.

## Giao diện

Giao diện đã được thiết kế lại theo hướng Owner duyệt (tối trước, nhấn lime; tham chiếu `ARTY-UI-reference.png`): ba bước **Add videos → Review → Confirm**, nút hành động ghim cuối màn hình.

| Mục | Nội dung |
|---|---|
| Trạng thái UI | **PENDING OWNER REVIEW** (không tự duyệt) |
| Mở preview | Từ gốc repo: `scripts\preview.ps1` (Brave: `http://localhost:8080`). Điện thoại cùng Wi-Fi: `scripts\preview.ps1 -Lan` (URL và QR hiện trong Preview gallery; IP riêng không đưa vào Git) |
| Đường vào | Home → **New analysis** (route thật `/analysis/new`). Gallery: **Preview gallery → Video input (SPEC-002)**, 16 trạng thái synthetic, mỗi trạng thái mở đúng bước chứa nó |
| Ảnh hiện hành | `ui/after/` — 92 ảnh: `after-<trạng thái>-<W>x<H>-<dark\|light>-<en\|vi>.png` (web, Device Preview debug) và `android-native-*.png` (emulator, thật). Phủ: Home, trống, một video, hai video, xem trước, câu hỏi chất lượng, bảng quyền, thiếu consent, không đủ toàn thân, thiếu sáng, file không hợp lệ, codec không hỗ trợ, quá dài, quá lớn, bị từ chối (cặp), sẵn sàng; EN và VI; tối và sáng; 320×568, 390×844, tablet 820×1180, ngang 844×390; chữ 200 %. Số đo thao tác và so sánh với ảnh tham chiếu: `ui/after/after-metrics.md` |
| Ảnh trước thiết kế lại | `ui/before/` (17 ảnh + `before-metrics.md`) |
| Ma trận bố cục tự động | `video_input_matrix_test.dart`: 16 trạng thái × en/vi × sáng/tối; 8 trạng thái đại diện × 5 kích thước (320×568, 390×844, 844×390, 768×1024, 1024×768) × chữ 1× và 2×: không overflow; hướng dẫn tap target (Android + iOS), nhãn và tương phản của Flutter PASS ở cả hai giao diện |
| Phát hiện khi thiết kế lại | Ma trận bắt được 3 lỗi thật và đã sửa ở gốc: `DecoratedBox` có màu che hiệu ứng chạm của `SwitchListTile`; một `Row` tràn ngang ở chữ 2×; thanh nút ghim che hết nội dung ở 320×568 chữ 200 % (nay thanh nút cuộn theo trang khi thiếu chỗ) |
| Release | `scripts/check_release_build.py` PASS: bản release không chứa gallery/scenario S002 |

Số thao tác để tới "ready" với hai clip: trước 18 (16 chạm + 2 lần chọn picker), sau **24** (22 + 2). Số chạm **tăng 6**; đổi lại không có gì nằm dưới màn hình ở hai bước đầu, nút chính luôn thấy, và mỗi màn hình chỉ có một nhóm lựa chọn. Chi tiết trung thực và đề xuất giảm thêm: `ui/after/after-metrics.md`.

## Review mã cuối (PROMPT-05 E2)

Một lượt `code-review` mức high trên toàn bộ diff `3dba155..HEAD` (mã Flutter, Kotlin, script; tài liệu không thuộc phạm vi). Người rà là một tác tử phụ chạy riêng, không phải người ngoài dự án: nó đọc diff và mã, **không chạy** mã hay test. Kết quả 6 mục, không có Critical:

| Mức | Phát hiện | Xử lý |
|---|---|---|
| Important (High) | Đo độ sáng hết hạn backstop thì token tự hủy rồi bị coi như "rút consent" → `analyzing` kẹt `true`, Continue/Prepare khóa tới khi xóa clip | **Đã sửa**, test hồi quy viết trước (đỏ → xanh): `video_input_remediation_test.dart` "stops showing measuring…" |
| Nit | Luồng nhớ bước xa nhất sau khi bị đẩy lùi, clip mới đẩy người dùng tiến mà không bấm Continue (lỗi do giao diện mới) | **Đã sửa** + test `video_input_screen_test.dart` ("does not skip ahead") |
| Nit | Probe web/iOS bỏ qua `cancel` và `maxSizeBytes` | **Đã sửa** (+3 test `video_player_probe_test.dart`) |
| Nit | `VideoManifest.fromJson` kiểm lý do từ chối theo giới hạn mặc định, không theo giới hạn đã dùng khi ghi | **Chưa sửa, ghi nhận**: hiện không có chỗ nào ghi manifest với giới hạn khác mặc định (giới hạn là ADR-023); cần sửa khi giới hạn trở thành cấu hình |
| Nit | `check_docs_consistency.py` mục 05 so một giá trị với chính nó | **Đã sửa** (so với chủ sở hữu thật) |
| Nit | `slug()` bỏ dấu `_` mà GitHub giữ; tra cứu trực tiếp có thể `KeyError` | **Đã sửa** (cổng nay FAIL có thông báo thay vì ngoại lệ) |

## Git và CI

| Commit | Nội dung |
|---|---|
| `90e224f`, `618335f`, `9f168bc`, `3dba155` | S002 ban đầu: ADR-023, domain/controller/adapters/probe, màn hình + gallery, báo cáo |
| `2e17cf1` | A1–A5: hủy native, manifest bị từ chối, blob URL, kiểm size sớm, vòng đời file; test hồi quy |
| `87bec34` | Tài liệu sản phẩm: ADR-024, SPEC-027, SPEC-028, INDEX 28 SPEC, `check_docs_consistency.py` |
| `6792cb3` | DESIGN v1.1 và quy trình UI-REVIEW cho thiết kế lại |
| `e922f67` | Thiết kế lại giao diện Video Input |
| `b1efd54` | Sửa các phát hiện của `code-review` mức high trên toàn bộ diff: đo độ sáng hết hạn làm kẹt "đang đo" (lỗi thật, có test hồi quy), bước tự nhảy tới, probe web bỏ qua hủy/dung lượng, ba lỗi nhỏ của cổng tài liệu |
| `548912e`, `6e75f9f` | Bằng chứng (báo cáo này, ảnh, log) và bàn giao (STATUS, AGENTS §8, script dọn đĩa) |
| `8729576` | Ruff cho `check_docs_consistency.py` (CI đỏ ở lần đẩy đầu) |

CI: run `50326940283` (commit `6e75f9f`) đỏ chỉ ở Ruff của script mới `check_docs_consistency.py` (job Flutter xanh); sửa ở `8729576`, run [`50327863236`](https://github.com/thienty1207/ARTY/actions/runs/50327863236) **success** cả ba job. CI không build APK và không chạy test trên thiết bị; hai việc đó chỉ có bằng chứng cục bộ ở trên.

## Giới hạn và việc còn mở

- Không có thiết bị Android vật lý, không có iOS native (NOT RUN). Mọi số đo là emulator + bản debug.
- Emulator không giải mã được HEVC 10-bit; kết quả từ chối đúng cho emulator đó, **không** chứng minh thiết bị thật cũng vậy.
- Picker hệ thống không điều khiển tự động được; luồng chọn thật trên điện thoại do Owner thử.
- Probe web/iOS không biết codec/container/fps/xoay/độ sáng; clip HEVC 10-bit có thể được chấp nhận ở đó nhưng S003 sẽ gặp lỗi giải mã: cần chặn ở S003 hoặc viết probe iOS native.
- "Đủ toàn thân", "một người", "đủ sáng" là câu trả lời của người dùng; S003 sẽ đo bằng pose.
- Ngưỡng độ sáng 0,12 là heuristic cảnh báo, chưa hiệu chuẩn trên dữ liệu thật.
- Trình đọc màn hình (TalkBack/VoiceOver) **chưa chạy trên thiết bị**; ngữ nghĩa chỉ được kiểm bằng các guideline của Flutter. Reduced Motion: giao diện không dùng hoạt ảnh tùy biến ngoài chuyển cảnh mặc định của Flutter; chưa kiểm riêng.
- Backend S001: NOT RUN ở máy này (xem bảng lệnh); CI là nơi chạy lại.
- `kotlin.incremental=false` trong `android/gradle.properties` xử lý lỗi biên dịch Kotlin khi dự án (ổ D:) và pub cache (ổ C:) khác ổ trên Windows; chỉ làm build chậm hơn.

## Bàn giao cho SPEC-003 (chưa bắt đầu)

- Hợp đồng: manifest v1 (`tests/contract/video_manifest.v1.example.json`, `lib/features/video_input/domain/video_manifest.dart`). `status: ready` chỉ khi đủ hai clip hợp lệ, quyền, trả lời, consent, chân thuận, góc quay; `rejected` là kết quả, không phải đường đi tiếp.
- Đường dẫn file không nằm trong manifest; SPEC-003 lấy qua `VideoInputController.mediaFor(clipId)` trong cùng phiên (`LocalMediaRef`).
- `measured_brightness` chỉ có khi đã consent; các câu trả lời là `user_reported`.

## Bàn giao

- Kết quả: T01–T03 PASS tự động trên emulator sau các sửa A1–A5; giao diện thiết kế lại, **PENDING OWNER REVIEW**; SPEC ở IN_REVIEW. Chưa DONE.
- Bước tiếp theo: Owner xem `ui/after/` và preview, thử trên điện thoại thật, phản hồi; chỉ sau đó mới quyết định DONE và bắt đầu SPEC-003.
