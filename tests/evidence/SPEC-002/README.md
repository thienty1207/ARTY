# SPEC-002 · Video Input

| Mục | Nội dung |
|---|---|
| Ngày, giờ và múi giờ | 18/12/2026, giờ Việt Nam (UTC+7). Bản này **thay thế** báo cáo ngày 18/12 buổi trước (xem [Thay đổi so với báo cáo trước](#thay-đổi-so-với-báo-cáo-trước)). |
| Phiên bản được kiểm tra | Nhánh `main`. Các commit nằm ở mục [Git và CI](#git-và-ci); dòng bàn giao: [STATUS](../../../docs/STATUS.md#handoff-log) (`claude-prompt05-20261218`). |
| Phạm vi | F09, F11, F25, B01 — chọn hai clip local (video của bạn + video tham chiếu), quyền sử dụng và đồng ý xử lý, kiểm tra kỹ thuật + chất lượng, manifest v1 `ready`/`rejected` cho SPEC-003. Không upload, không backend, không AI, không bắt đầu SPEC-003. |
| Môi trường | Windows 11; Flutter 3.50.3 / Dart 3.14.3; Android Emulator API 37 x86_64 (`Medium_Phone`, `emulator-5554`, bản **debug**, khởi động `-no-snapshot`); Edge (Playwright) cho bản web; Python 3.14 + PyAV chỉ để sinh fixture và đối chiếu |
| Gói mới (khóa trong `pubspec.lock`) | `image_picker 1.2.4` (Android `0.8.13+25`, iOS `0.8.13+16`), `video_player 2.14.1`, `path_provider 2.1.7`, dev: `pigeon 31.0.0`, `integration_test` (SDK). **Đợt này không thêm gói nào** (`pubspec.yaml` và `pubspec.lock` không đổi; `flutter pub get --enforce-lockfile` PASS) nên không có giấy phép mới cần rà. |
| Dữ liệu và dịch vụ | Fixture video tổng hợp (`tests/fixtures/video/generate_fixtures.py`, `generated/` bị git-ignore); không video cá nhân; không gọi mạng; không backend/Docker khi chạy app |
| Trạng thái SPEC | **DONE** (theo [STATUS](../../../docs/STATUS.md#s002)); UI: **APPROVED** — Owner duyệt và đóng ngày 23/12/2026 ([Prompt 11](#prompt-11)). Bảng này và các mục trước Prompt 11 giữ đúng nội dung tại thời điểm viết. |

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
| Test đơn vị + widget | `flutter test` | **PASS 379, SKIP 1** (mốc Prompt 5; số mới nhất của Prompt 06 là 461, xem mục Prompt 06), 0 lỗi (344 + 1 skip nằm trong `test/video_input`). Skip duy nhất: tạo symlink file bị Windows từ chối → LIMITED |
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
| Trạng thái UI | **APPROVED** — Owner duyệt ngày 23/12/2026 ([Prompt 11](#prompt-11)); tại thời điểm viết mục này là PENDING OWNER REVIEW |
| Mở preview | Từ gốc repo: `scripts\preview.ps1` (Brave: `http://localhost:8080`). Điện thoại cùng Wi-Fi: `scripts\preview.ps1 -Lan` (URL và QR hiện trong Preview gallery; IP riêng không đưa vào Git) |
| Đường vào | Home → **Analyze technique** (route thật `/analysis/new`). Nhấn giữ logo → **Gallery → Video input (SPEC-002)**, 16 trạng thái synthetic, mỗi trạng thái mở đúng bước chứa nó |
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
| Nit | `VideoManifest.fromJson` kiểm lý do từ chối theo giới hạn mặc định, không theo giới hạn đã dùng khi ghi | **Chưa sửa ở Prompt 5 (đã xử lý ở Prompt 06, mục A2)**: hiện không có chỗ nào ghi manifest với giới hạn khác mặc định (giới hạn là ADR-023); cần sửa khi giới hạn trở thành cấu hình |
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

<a name="home-20261220"></a>
## Home · 20/12/2026

Đợt chỉnh Home theo ảnh số 5 của Owner. Nhánh `main`, nền `e995874` cộng thay đổi local của Prompt 06 và Home, chưa commit/push. Windows 11, Flutter 3.50.3. SPEC-002 `IN_REVIEW`, UI `PENDING OWNER REVIEW`. Không thay đổi nghiệp vụ Video Input.

- Trước đợt này, [Home Prompt 06](ui/prompt-06/p06-home-390x844-dark-en.png) dùng hình sân bóng và nút New analysis. Sau đợt này, [Home 390×844](ui/home/home-390.png) và [Home 430×932](ui/home/home-430.png) chụp từ Flutter Web trên Chromium qua Playwright CLI, dọc, dark, EN, chữ mặc định, lần lượt là banner giày và bóng. [Home nhỏ](ui/home/home-320.png) 320×568 EN, [Home tiếng Việt](ui/home/home-390-vi.png), [lịch sử](ui/home/history-390.png) và [chi tiết mẫu](ui/home/detail-390.png) 390×844, dọc, dark, chữ mặc định. [Banner ARTY Premium](ui/home/premium-430.png) 430×932, dọc, dark, EN. Đã mở Analyze từ bản web tĩnh, xác nhận màn chọn hai video xuất hiện. Home cũ và mới đều mở Analyze bằng một lần chạm, không cần cuộn. 20 chạm của Prompt 06 tính từ `/analysis/new`, cộng một chạm nếu tính từ Home.
- Bản xem tĩnh của đợt này dùng thư mục `frontend/build/web-debug`, phục vụ riêng trên loopback và IP LAN cổng 8080, không hot reload. Đã kiểm tra HTTP 200 từ máy phát triển. Để chạy lại với Hot Reload, mở bằng `.\scripts\preview.ps1 -Lan -NoBrowser -Port 8080` từ gốc repo khi cổng trống. Trong Brave vào http://localhost:8080/ hoặc dùng URL LAN do script in ra trên điện thoại cùng Wi-Fi. Nhấn giữ ARTY để mở thanh debug trên Home. Chọn Analyze technique hoặc tab Analyze để vào luồng hai video. Vuốt banner, chạm các chấm để tạm dừng hoặc tiếp tục, chạm banner để xem chi tiết, chọn See all và một kết quả để xem bản tóm tắt.
- Điểm, chuỗi 4 tuần, ảnh đại diện, quảng bá và lịch sử là dữ liệu mẫu debug tách ở `home_data.dart`. Hình ảnh do ImageGen tạo riêng cho ARTY. Không có giao dịch hoặc liên kết quảng cáo thật. Progress hiển thị tóm tắt, Training và Profile thông báo chưa khả dụng. Release có lịch sử trống khi chưa có dữ liệu. Ảnh tĩnh vẫn được đóng gói cùng app.
- Chạy từ `frontend` với `flutter analyze --no-pub` sạch và `flutter test --no-pub --concurrency=2 --reporter expanded` đạt 466, bỏ qua 1 ca symlink trên Windows. Baseline trước khi thay Home đạt 461 và bỏ qua 1 ca. Bộ `test/home_screen_test.dart` đạt 29/29, có 320×568, 390×844, 430×932, 844×390, 820×1180, chữ 1×/2×, cả hai theme hệ thống, chuyển banner, tạm dừng, CTA, chi tiết, tải/lỗi/thử lại và trống. `dart format` theo CI kiểm 83 file, không đổi file nào.
- Chưa thử trên điện thoại thật, TalkBack, VoiceOver, emulator hay chạy lại backend trong đợt Home. Trong lúc hot restart trên web có một lỗi `disposed EngineFlutterView` từ Device Preview, không lặp lại khi tải trang mới. Ảnh và widget test không chứng minh native.

### Kiểm tra lại Prompt 06

Đã đối chiếu 73 ảnh có hash khác nhau, chạy lại test từ UI đến manifest bị từ chối, kiểm tra danh sách lý do lặp và giới hạn tùy chỉnh. Còn các việc ngoài phạm vi trang chủ.

- `video_input_confirm_reveal_test.dart`, ca “editing never moves the page by itself” chạm hụt Right tại (173.8, 27.0) sau khi cuộn. Log [Prompt 06](logs/prompt06-flutter-test.txt) cũng có cảnh báo này. Kiểm tra nút hiện trong vùng bấm và xác nhận lựa chọn đã đổi trước khi so vị trí cuộn.
- Review đặt cảnh báo ngay sau Edit answers, chỉ có padding phía dưới. Đề nghị thêm 8–12 dp trước cảnh báo đầu tiên khi nhóm gập. Confirm ghép danh sách cảnh báo mà không giữ tên clip. Cần thêm tên từng clip hoặc gộp cảnh báo giống nhau với nhãn cả hai. Trên màn rộng, thanh tiến trình phủ toàn chiều ngang trong khi nội dung giới hạn ở 960 dp.
- Ảnh có lỗi trên 100 MB phù hợp kiểm tra sớm. Ở web, placeholder khi thiếu thumbnail chưa đủ chứng minh probe thất bại. Chưa sửa các màn này.

### Build và dọn đĩa

- Build web debug và release bằng `flutter build web --debug --no-pub --output build/web-debug` và `flutter build web --release --no-pub --output build/web-release`, so sánh bằng `uv run --offline --no-project python scripts/check_release_build.py --release frontend/build/web-release --debug frontend/build/web-debug`. Dò chuỗi Analyze technique trong release và VELOCITY riêng ở debug. Sau khi điều chỉnh điểm neo hai ảnh phụ, chạy lại hai build với `--no-wasm-dry-run`. Kết quả cả hai lần ALL CHECKS PASSED. Ruff check/format của scripts đạt. Kiểm tra tài liệu đạt 22/22.
- Dọn đĩa qua `scripts/cleanup_disk.ps1 -ReportOnly` rồi `scripts/cleanup_disk.ps1`. Lúc nhận việc ổ C trống 44,9 GiB. Lúc dọn 48,6 → 48,6 GiB. Docker VHDX 17,3 GiB, không compact. Giữ nguyên TEMP chung vì có 2 thư mục Flutter đang được dùng và 3 file thuộc preview 8081. Lượt dọn chạy với TEMP tách riêng, 0 byte thu hồi.

### File thay đổi trong đợt Home

- `docs/STATUS.md` ghi hiện trạng, kết quả và bàn giao. `docs/DESIGN.md` mô tả Home theo yêu cầu mới. `tests/evidence/SPEC-002/README.md` lưu bằng chứng và nhận xét về Prompt 06.
- `frontend/lib/features/shell/home_screen.dart` thay bố cục, điều hướng và bảng chi tiết. Thêm `frontend/lib/features/shell/home_data.dart` cho dữ liệu Riverpod mẫu, `frontend/lib/features/shell/home_score.dart` vẽ biểu đồ và `frontend/lib/features/shell/promotion_carousel.dart` cho banner. `frontend/lib/core/theme/app_theme.dart` thêm màu cục bộ.
- `frontend/pubspec.yaml` khai báo ảnh. Thêm `frontend/assets/home/velocity.jpg`, `frontend/assets/home/ball.jpg`, `frontend/assets/home/player.jpg`, `frontend/assets/home/shooting.jpg`, `frontend/assets/home/dribbling.jpg`. Bản dùng chung nằm tại đây, nguồn sinh bởi ImageGen trong thư mục generated_images của Codex ngoài Git.
- `frontend/lib/features/preview/preview_entry.dart`, `frontend/lib/features/preview/preview_strings.dart` và `frontend/lib/features/preview/preview_toolbar.dart` gỡ shortcut trên Home và chuyển thao tác mở công cụ sang nhấn giữ logo.
- `frontend/lib/l10n/app_en.arb`, `frontend/lib/l10n/app_vi.arb`, `frontend/lib/l10n/generated/app_localizations.dart`, `frontend/lib/l10n/generated/app_localizations_en.dart`, `frontend/lib/l10n/generated/app_localizations_vi.dart` thêm bản dịch và sinh lại bằng Flutter.
- `frontend/test/app_shell_test.dart`, `frontend/test/home_screen_test.dart`, `frontend/test/preview_gallery_test.dart`, `frontend/test/preview_localization_test.dart` kiểm tra Home và đường mở công cụ mới. `frontend/test/video_input/video_input_confirm_reveal_test.dart`, `frontend/test/video_input/video_input_rejected_flow_test.dart`, `frontend/test/video_input/video_input_screen_test.dart`, `frontend/integration_test/video_input_flow_test.dart` cập nhật nhãn CTA xuất phát từ Home. `scripts/check_release_build.py` cập nhật chuỗi nhận diện release và debug.
- Bổ sung ảnh tại `tests/evidence/SPEC-002/ui/home/` gồm `home-320.png`, `home-390.png`, `home-390-vi.png`, `home-430.png`, `premium-430.png`, `history-390.png`, `detail-390.png`.

## Prompt 06 (19/12/2026)


Số `flutter test` tại Prompt 06: **461 PASS + 1 SKIP** (đếm theo dòng kết quả cuối của `flutter test`, không đếm setUpAll/tearDownAll; skip duy nhất là symlink bị Windows từ chối → LIMITED). Các số cũ trong báo cáo/STATUS (374, 379) là lịch sử ở thời điểm của chúng: 374 là con số STATUS ghi sót ở Prompt 5, 379 là số đo thật lúc đó, mốc Prompt 06 là 379 → 461 (+82 test). Cổng `check_docs_consistency.py` (mục 22) nay bắt việc STATUS và báo cáo nêu hai số khác nhau; nó không ghi sẵn con số nào.

### Phát hiện của Codex và kết quả

| # | Phát hiện | Gốc rễ | Sửa | Test hồi quy (RED → GREEN) |
|---|---|---|---|---|
| A1 | Manifest `rejected` không bao giờ tới được từ giao diện thật | `prepare()` chỉ chạy ở bước Confirm, còn `VideoInputView._reachable()` trả về bước Add cho mọi clip bị từ chối nên người dùng không bao giờ tới Confirm; `_derive` chỉ tính blocker | `_derive` bọc `_withRejection`: có đủ hai clip, ít nhất một bị từ chối, hai ô không còn `activity` → dựng manifest `rejected` ngay. Chỉ `prepare()` tạo `ready` | `video_input_rejected_flow_test.dart` (9, từ màn hình thật, không gọi `prepare()`): RED 7/9 → GREEN 9/9; `video_input_rejected_controller_test.dart` (12, ca 1–4, 6–11, 7b) |
| A2 | `_checkConsistency` bỏ sót lý do lặp | So hai danh sách theo độ dài và tập con: `[durationExceeded, durationExceeded]` thay cho `[sizeExceeded, durationExceeded]` lọt qua | So theo tập: không lặp, cùng kích thước, `containsAll`; thứ tự không quan trọng; giới hạn tùy chỉnh được truyền vào `fromJson` | `video_manifest_consistency_test.dart` (22): RED đúng 1 ca (lý do lặp) → GREEN 22/22, gồm vòng khứ hồi với giới hạn tùy chỉnh |
| A3 | Số test lệch (374 vs 379) | STATUS không cập nhật sau lần chạy cuối | Hai nơi cùng ghi 461 + 1 skip; mục 22 của cổng tài liệu | `check_docs_consistency.py` 22/22 |
| A4 | Rà soát hồi quy vòng đời/hủy/race của Prompt 5 | — | Không phát hiện hồi quy; toàn bộ test của Prompt 5 vẫn xanh; thêm ca bản đồ trạng thái mới | 12 ca controller + luồng Android |

### Lỗi do Prompt 06 tự tìm thấy khi làm

| Lỗi | Sửa | Test |
|---|---|---|
| Hộp thoại quyền tràn 83 px ở chữ 2× (hàng nút Hủy/Tiếp tục) | `Wrap` thay `Row` | `video_input_confirm_reveal_test.dart`: tiếng Việt 320 và 390 px ở 2× |
| Kết quả của `Prepare` (Videos ready / Còn thiếu) nằm ngoài khung nhìn | `_revealResult` sau khi bấm nút, thử lại một khung hình | RED 3 ca → GREEN; ở 1× và 2× |
| Nút Back hệ thống ở Confirm/Review rời cả luồng và mất hai clip | `PopScope`: lùi một bước, giữ clip và câu trả lời | RED 2 ca → GREEN; 3 ca Back |
| Cảnh báo chất lượng nằm dưới cả danh sách câu hỏi | Cảnh báo ngay dưới câu gây ra nó | `video_input_screen_test.dart` (hit-testable, nằm trên câu kế tiếp) |
| Tiêu đề `viSummaryTitle` lặp "Video của bạn" | "Hai video đã chọn" / "Selected videos" | test màn hình + ảnh vi |

### Số bước (cùng bộ đo, `video_input_taps_test.dart`, bắt đầu ở `/analysis/new`, chọn clip tính 1, kết thúc ở "Videos ready", không tick sẵn consent, không trả lời hộ)

| | Prompt 5 (bottom sheet) | Prompt 06 (câu hỏi ngay trên trang) |
|---|---|---|
| Chạm 390×844, chữ 1× | 24 (22 + 2 picker) | **20** (18 + 2 picker) |
| Cuộn 390×844 | 2 (Review 1, Confirm 1) | 2 (Review 1, Confirm 1) |
| 320×568 | — | 20 chạm, 5 cuộn |
| 430×932 | — | 20 chạm, 2 cuộn |
| 844×390 (ngang) | — | 20 chạm, 4 cuộn |

Test giữ trần ≤ 20 chạm ở cả bốn khung. Log: `logs/prompt06-ux-baseline-sheet-flow.txt` (trước), `logs/prompt06-ux-after-inline-flow.txt` (sau). Mốc "trước" đo trên mã của Prompt 5 bằng cùng bộ đo.

### Bằng chứng giao diện

- `ui/prompt-06/`: 60 ảnh web thật (Flutter web debug, Playwright, fixture tổng hợp) ở 390×844 tối/sáng/vi, 320×568, 430×932, 844×390, 820×1180 và Home; `ui/prompt-06/android/`: 13 ảnh chụp trên emulator. Không ghi đè ảnh Prompt 5, không trùng byte. Không có ảnh chữ 2× trên web (phần đó do test widget phủ). Nút tròn lime góc trên là thanh Device Preview của bản debug.
- Script chụp: `tests/e2e/prompt06_capture.js`.
- Bốn chỗ giao diện đổi, **chờ Owner quyết**: (1) câu hỏi Review ngay trên trang thay vì bottom sheet; (2) Back lùi một bước; (3) Home có hình sân vẽ bằng vector (không ảnh mạng, không số liệu giả) và lối vào gallery thành nút phụ — đụng Home đã được Owner duyệt ở S001; (4) mục tiêu 20 chạm. Thanh 5 tab **chưa xây** (Planned).

### Kiểm tra đã chạy (Prompt 06)

| Kiểm tra | Kết quả | Log |
|---|---|---|
| `dart format --set-exit-if-changed` | PASS (0 file đổi) | — |
| `flutter analyze` | PASS | — |
| `flutter test` | **PASS 461 + SKIP 1** | `logs/prompt06-flutter-test.txt` |
| Probe Android thật (emulator API 37) | PASS 22/22 | `logs/prompt06-android-probe.txt` |
| Hủy native Android | PASS 8/8 | `logs/prompt06-android-cancel.txt` |
| Luồng đầy đủ Android (`flutter drive`) | PASS 10 ca (9 ca cũ + cặp 61 s bị từ chối → thay clip → hồi phục, probe Kotlin thật) | `logs/prompt06-android-flow.txt` |
| Bản release không chứa preview | ALL CHECKS PASSED | `logs/prompt06-release-check.txt` |
| `check_docs_consistency.py` | 22/22 PASS | — |

Giới hạn trung thực: luồng Android chạy **trước** lượt sửa nit cuối (khóa `_openByUser` theo id clip, thử lại `_revealResult`, bỏ ảnh trùng); các sửa đó có test widget riêng và `flutter test` 461 chạy sau cùng, nhưng luồng emulator không được chạy lại sau đó. Emulator và Gradle daemon do Prompt 06 khởi động đã tắt.

### Review mã (Prompt 06)

Một lượt `code-review` mức high bằng tác tử phụ, 7 ghi nhận (không có Important): comment `_withRejection` hứa giữ `createdAt` mà mã không giữ (**sửa comment**); `prepare()` ghi state không kiểm `_alive` (**sửa**); `RejectedPanel` có thể ra "Cần sửa: ." khi không có clip bị từ chối (**sửa**, bỏ câu khi rỗng); `_openByUser` theo vai trò nên clip thay thế thừa trạng thái mở (**sửa theo id clip** + test); `_revealResult` có thể chạy trước khung hình mới (**thử lại một lần**); `fromJson` giới hạn mặc định (**đã xử lý ở A2**, STATUS cũ ghi "chưa sửa"); dòng Handoff (**đã thêm**).

## Prompt 07 (20/12/2026)

Final S002 remediation and UI polish, sau kiểm toán độc lập của Codex Astra đối với Prompt 06. Nhánh `main`, nền `e995874` cộng thay đổi local của Prompt 06 và Home của Codex; lô này (Prompt 06 + Home + Prompt 07) được Owner cho phép commit và push, kết quả Git/CI ở [Git và CI của Prompt 07](#git-và-ci-của-prompt-07). Windows 11, Flutter 3.50.3 / Dart 3.14.3. SPEC-002 vẫn `IN_REVIEW`, UI `PENDING OWNER REVIEW`: Prompt 07 không tự duyệt UI và không đóng S002. Home của Codex **không bị chạm** (xem [SHA-256](logs/prompt07-homepage-sha256.txt)).

### Phát hiện và kết quả

| ID | Mức | Vấn đề | Nguyên nhân gốc | Cách sửa | Test hồi quy | Kết quả |
|---|---|---|---|---|---|---|
| A1 | High | Test "editing never moves the page by itself" chạm hụt nút Right mà vẫn PASS | Sau khi kéo 300 dp, nút Right nằm dưới AppBar; điểm chạm (173,8, 27) trúng tiêu đề "New analysis". Không có gì đổi, offset không đổi, test đạt mà không có thao tác nào xảy ra | Viết lại: đưa nút vào vùng bấm trước khi lấy offset, kiểm `hitTestable`, kiểm trạng thái chân thuận trước và sau (Right rồi Left), rồi mới so offset; chữ 1× và 2×; scrollable của trang chọn theo `SingleChildScrollView`, không theo `find.byType(Scrollable).first`. Thêm `test/support/strict_taps.dart` (`failOnMissedTaps()` đặt `hitTestWarningShouldBeFatal` rồi trả lại) cho năm file Video Input | `video_input_confirm_reveal_test.dart` | **FIXED**. RED: [log](logs/prompt07-red-missed-tap.txt) (bản cũ với cờ fatal fail đúng tại chạm hụt); GREEN: [log](logs/prompt07-green-missed-tap.txt) |
| A2 | Medium | Cần quét cảnh báo của cả bộ test | — | Chạy `flutter test` đầy đủ và đọc mọi dòng không phải tiến trình | — | Baseline [log](logs/prompt07-baseline-flutter-test.txt) có đúng **một** cảnh báo (A1). Sau sửa [log](logs/prompt07-flutter-test.txt) không còn cảnh báo nào. Dòng "this machine cannot create file symlinks" là lý do của 1 SKIP, có chủ đích |
| B1 | Medium | `Trying to render a disposed EngineFlutterView` khi Hot Restart | Xem [mục riêng](#device-preview-và-hot-restart) | **Không sửa được trong dự án.** Lỗi của Flutter Web 3.50.3, không do ARTY hay `device_preview` | — | **REPRODUCED, root cause ngoài dự án, chưa sửa** ([log](logs/prompt07-hot-restart-disposed-view.txt)) |
| C1 | High UX | Cảnh báo dính sát nút `Edit answers` | `notices()` chỉ có padding dưới; khi thu gọn, cảnh báo đầu tiên đặt ngay sau nút (khoảng cách 0) | `notices(flags, lead, trail)`: 12 dp trước cảnh báo đầu khi thu gọn, 8 dp giữa các cảnh báo, không dư khoảng trắng sau cảnh báo cuối; khi mở, cảnh báo vẫn nằm dưới câu trả lời của nó (12 dp sau chip, 12 dp trước câu kế) | `video_input_quality_notices_test.dart` nhóm "Review keeps a warning clear of Edit answers" (đo `getRect`, 1×/2×, 320×568) | **FIXED**. RED: [log](logs/prompt07-red-review-spacing.txt) (`Expected 12.0, Actual 0.0`) |
| C2 | High UX | Confirm lặp hai cảnh báo giống hệt, không biết thuộc video nào | `confirm_step.dart` nối danh sách cờ của hai clip rồi hiển thị chung, mất `VideoRole` ở lớp trình bày | `groupQualityFlags` (hàm thuần, `presentation/quality_notices.dart`): gộp **chỉ khi** hai clip có `QualityFlag` bằng nhau (mã, mức, nguồn), không so chuỗi; nhãn `Both videos`/`Your video`/`Reference video`/`The two videos compared`; giữ nguồn (Measured, You reported) và mức. Không đổi `QualityFlag`, manifest hay validation | cùng file test: 8 ca thuần + 8 ca giao diện (cả hai, chỉ một, khác nhau, đo vs khai, cấp phiên, hỗn hợp, không có, tiếng Việt) | **FIXED** |
| C3 | Medium UX | Màn rộng: thanh tiến trình tràn mép, nội dung 960 dp, nút ở khung khác (lệch 32 dp) | Ba khối dùng ba ràng buộc chiều rộng khác nhau | Một `_ContentColumn` và một hằng `VideoInputView.contentMaxWidth = 960` cho header, trang và thanh hành động; AppBar và nền thanh dưới vẫn full-width | nhóm "one column on a wide screen": cạnh trái/phải trùng ở 1920×1080, 1366×768, 820×1180, 390×844, 844×390, 320×568; cột rộng đúng 960 và ở giữa | **FIXED** |
| C4 | Medium UX | Lỗi >100 MB đẩy tên video và nút xuống | `VideoZone` vẽ thông báo lỗi **trên** tên của khung | Lỗi nằm dưới tên và trên nút (khung trống), hoặc dưới tóm tắt clip (thay clip lỗi). Không đổi giới hạn, không đổi kiểm tra dung lượng sớm | `video_input_add_error_test.dart` (6 ca): đúng khung, tên không dịch chuyển, tiêu đề hai khung thẳng hàng, file không được probe, đóng được, file tốt xóa lỗi, hủy picker giữ clip cũ | **FIXED** |
| C5 | Medium UX | "Still needed" có bị thanh dưới che? | — | Không sửa: thanh hành động nằm **ngoài** vùng cuộn; ở khổ cực nhỏ (`shortHeight`) thanh cuộn cùng trang. Chỉ thêm test | nhóm "nothing is hidden behind the action bar": 5 khổ × chữ, mọi blocker và cảnh báo cuộn tới được; ready không còn nút chính chết, vẫn có Back | **VERIFIED** (không phải lỗi) |
| C6 | — | Clip thật hiện biểu tượng thay vì ảnh | Web: probe `video_player` chỉ đọc siêu dữ liệu, `ThumbnailRef` là `null` theo thiết kế (không có khung hình, không Base64, không tải lên). Android: Kotlin tạo JPEG thật (đã kiểm ở Prompt 06) | Không sửa. Đây là **giới hạn nền tảng web**, không phải lỗi dispose: clip vẫn hợp lệ, có thời lượng, trạng thái và nút Preview. Phương án đề xuất (cần quyết định phạm vi, chưa làm): vẽ một khung hình từ phần tử `<video>` lên canvas ở web, không thêm gói | `arty_clip_files_test.dart` (thumbnail bị xóa khi release) | **LIMITED** (web); Android NOT RUN lần này |
| D4 | — | `step.index - 1` có thể âm? | `PopScope.canPop` là `step == add`; callback chỉ chạy `_go(step.index-1)` khi `!didPop`, tức là khi `canPop == false`, tức là khi `step != add` | Không sửa: không có đường thực thi tới chỉ số âm | "on the first step it leaves the screen" (đã có) | **VERIFIED** bằng phân tích đường chạy |

### Device Preview và Hot Restart

Môi trường: `flutter run -d web-server` (debug), Hot Reload/Restart qua Dart Tooling Daemon, Chromium qua `playwright-cli`, chỉ localhost. Ghi cụ thể ở [log](logs/prompt07-hot-restart-disposed-view.txt).

- Cold start: 0 lỗi. Tải lại trình duyệt: 0 lỗi. Hot Reload ×3: 0 lỗi. **Hot Restart: lỗi ngay từ lần đầu, và cộng dồn** (57 lỗi sau 3 lần; mỗi thế hệ cũ vẫn vẽ khung hình).
- **Đối chứng:** bản sao sạch của `frontend/` với `enableDevicePreview()` bị tắt cho **cùng lỗi** (assertion `!isDisposed`, `window.dart:121`, 181 lỗi sau 3 lần restart) và không có frame nào của `package:device_preview`. Vậy nguyên nhân không nằm ở ARTY hay `device_preview`: engine web của Flutter 3.50.3 giải phóng `EngineFlutterView` khi Hot Restart trong khi vòng vẽ của thế hệ trước còn chạy.
- Không sửa Flutter SDK, không đổi phiên bản, không thay package, không tắt `FlutterError.onError`, không đổi Home. **Giải pháp cho người dùng:** sau Hot Restart, tải lại trang (F5); Hot Reload (`r`) không bị. Chỉ ở debug; release không chứa Device Preview và không có Hot Restart.
- Giới hạn: chưa chạy riêng từng biến thể (đổi preset, xoay, locale, cỡ chữ, thay đổi cửa sổ) vì nguyên nhân đã tách khỏi Device Preview. Một ghi chú công cụ: `hot_restart` qua DTD báo `FormatException '<!DOCTYPE'` nếu chưa có Hot Reload nào trong phiên; làm Hot Reload trước thì Restart chạy.
- Ngoài phạm vi, ghi nhận: `image_picker_for_web` ném `Bad state: Future already completed` ở một lần chọn file trên web (log Prompt 06 `.playwright-cli`), không ảnh hưởng luồng; thuộc dependency.

### Hồi quy S002 (Phase D)

Chạy lại toàn bộ bộ test: luồng manifest `rejected` (hai clip, từ chối trước/sau, thay/xóa, callback muộn, không có `ready` ngoài ý muốn, không gọi `prepare()` trực tiếp trong test giao diện), nhất quán manifest (lý do lặp/thiếu/thừa, giới hạn tùy chỉnh, không có đường dẫn trong manifest rejected), consent mặc định tắt và rút consent hủy đo, điều hướng (Back từng bước, Back hệ thống, hủy picker, thay/xóa clip, dispose khi đang probe) và Home sau khi quay lại. Tất cả đạt trong 509 test; việc nhóm cảnh báo không chạm manifest (`groupQualityFlags` không đổi đầu vào; test dùng danh sách bất biến).

### Số bước (cùng bộ đo `video_input_taps_test.dart`, không đổi cách đếm)

| Khổ | Chạm trước (P06) | Chạm sau (P07) | Cuộn trước | Cuộn sau |
|---|---|---|---|---|
| 320×568 | 20 (18 + 2 picker) | 20 (18 + 2) | 5 | 5 |
| 390×844 | 20 | 20 | 2 | 2 |
| 430×932 | 20 | 20 | 2 | 2 |
| 844×390 | 20 | 20 | 4 | 4 |

Từ Home tính thêm 1 chạm (21). Nguồn: `UX_METRICS` trong [baseline](logs/prompt07-baseline-flutter-test.txt) và [lần chạy cuối](logs/prompt07-flutter-test.txt).

### Kiểm tra đã chạy (Prompt 07)

| Nhóm | Kết quả | Bằng chứng |
|---|---|---|
| `dart format --set-exit-if-changed` | 0 file đổi | — |
| `flutter analyze --no-pub` | No issues found | — |
| `flutter test --no-pub --concurrency=2` | **509 PASS + 1 SKIP** (baseline 466 + 1; thêm 43 ca: 1 ở `confirm_reveal`, 36 ở `quality_notices`, 6 ở `add_error`) | [log](logs/prompt07-flutter-test.txt) |
| `home_screen_test.dart` (Home của Codex) | 29/29 PASS, **không sửa file** | trong log trên |
| Debug web build | PASS | [log](logs/prompt07-build-web-debug.txt) |
| Release web build + `check_release_build.py` | PASS, ALL CHECKS PASSED (không có Device Preview, mock hay công cụ debug trong release) | [log](logs/prompt07-build-web-release.txt), [log](logs/prompt07-release-check.txt) |
| `check_docs_consistency.py` | 22/22 | — |
| Luồng emulator Android / probe / hủy native | **NOT RUN** (BLOCKED an toàn: RAM trống ~5 GB, `org.gradle.jvmargs=-Xmx8G`, từng có lần hệ thống dừng vì thiếu RAM). `integration_test` biên dịch (analyze sạch) và chỉ dùng finder theo chữ, không theo hình học | — |
| iOS native, Android vật lý, TalkBack/VoiceOver, chữ 2× trên web | NOT RUN (test widget phủ 2× bằng hình học) | — |

### Bằng chứng giao diện

[ui/prompt-07/](ui/prompt-07/) · 39 ảnh, **không trùng byte**. Tất cả là **Flutter Web chạy thật trong Chromium, luồng tương tác thật** (hộp quyền, bộ chọn file của trình duyệt, chạm chip), fixture video tổng hợp (`tests/fixtures/video/generated/`, bị git-ignore), kịch bản [`tests/e2e/prompt07_capture.js`](../../e2e/prompt07_capture.js). Ảnh 390/430 dùng **bản debug** (có nút công cụ lime của Device Preview ở góc). Ảnh 1920×1080, 1366×768, 820×1180, 844×390 và 320×568 dùng **bản release** (không có Device Preview), vì bản debug vẽ khung iPhone mô phỏng trên cửa sổ lớn và không cho thấy bố cục rộng thật. Không có ảnh mô phỏng, không có ảnh từ Android/iPhone thật.

| Trạng thái | Ảnh |
|---|---|
| Review, hai clip 8,4 s, thu gọn có `Edit answers` và cảnh báo | `p07-review-collapsed-390x844-dark-en`, `-430x932-`, `-390x844-dark-vi`, `-390x844-light-en`, `-320x568-`, `-844x390-`, `-820x1180-`, `-1366x768-`, `-1920x1080-` |
| Review mở có cảnh báo | `p07-review-expanded-*` (cùng bộ khổ) |
| Confirm, hai cảnh báo giống nhau gộp ("Both videos") | `p07-confirm-both-short-*` (cùng bộ khổ, VI, Light) |
| Confirm, hai cảnh báo khác nhau | `p07-confirm-different-390x844-dark-en` |
| Chỉ video của bạn / chỉ video tham chiếu | `p07-confirm-personal-only-…`, `p07-confirm-reference-only-…` |
| Cảnh báo cấp phiên (góc quay) | `p07-confirm-session-390x844-dark-en` |
| Thiếu đồng ý; nhiều blocker; Ready | `p07-confirm-missing-consent-…`, `p07-confirm-multi-blockers-…`, `p07-ready-390x844-dark-en` |
| Add: lỗi >100 MB; hồi phục sau khi thay file | `p07-add-over-100mb-390x844-…`, `-1920x1080-…`; `p07-add-recovered-…` |
| Home sau khi vào Analyze rồi quay lại | `p07-home-after-analyze-390x844-dark-en` |

**Chưa có ảnh "trước" chạy thật cho đúng các trạng thái này:** bản preview tĩnh cũ ở cổng 8080 đã dừng và không thể dựng lại bản cũ mà không dùng Git để ghi đè working tree. Bằng chứng "trước" là phép đo RED (khoảng cách 0,0 dp), báo cáo của Owner/Codex và [ảnh Prompt 06](ui/prompt-06/) (bố cục cũ). Không có ảnh chữ 2× trên web: phủ bằng test widget (hình học ở 2×).

### Review mã cuối (Prompt 07)

Đọc lại toàn bộ diff của Prompt 07 (`quality_notices.dart`, `confirm_step.dart`, `review_step.dart`, `video_input_view.dart`, `video_zone.dart`, `video_texts.dart`, ARB, năm test mới/sửa). Không có Critical hay High. Ghi nhận:

- **Low** — nhãn phạm vi "Both videos" dùng lại câu cảnh báo chung của từng clip ("Shorter than 10 seconds: a very short clip…") thay vì viết lại câu số nhiều ("Both clips are shorter…") cho mười mã cờ; làm vậy cần 20 chuỗi mới và câu số nhiều cho từng ngôn ngữ. Giữ nguyên, ghi để Owner quyết.
- **Low** — vùng chạm của `Edit answers` (48 dp) cao hơn nét vẽ; khoảng 12 dp đo giữa hai hộp bố cục, đúng ý thiết kế.
- **Nit** — AppBar "New analysis" vẫn nằm sát mép trái màn rộng (chủ ý: AppBar full-width).
- Không tạo vòng review mới.

### Git và CI của Prompt 07

Owner đã cấp quyền commit và push lô Prompt 06 + Home (Codex) + Prompt 07 lên `origin/main`, không force push, không deploy, không duyệt UI, không đóng S002.

| Commit | Nội dung |
|---|---|
| [`2ad9c71`](https://github.com/thienty1207/ARTY/commit/2ad9c71) | Home của Codex (mã, asset, l10n, test, ảnh `ui/home`) |
| [`d167f05`](https://github.com/thienty1207/ARTY/commit/d167f05) | Mã và test Video Input của Prompt 06 và Prompt 07 |
| [`4482fa5`](https://github.com/thienty1207/ARTY/commit/4482fa5) | Tài liệu, bằng chứng, log, 112 ảnh |

Đẩy bằng `git push origin main` (không force): `e995874..4482fa5`. CI run [`50597357458`](https://github.com/thienty1207/ARTY/actions/runs/50597357458) (commit `4482fa5`) **success** cả ba job: Backend test isolation, Backend (Linux, PostgreSQL/Redis dùng một lần), Flutter (analyze, test, build web, release smoke; mọi bước xanh gồm định dạng, `flutter test`, build debug và release, release smoke). Commit ghi kết quả này nằm ngay sau; CI của nó ghi ở dòng bàn giao [STATUS](../../../docs/STATUS.md#claude-prompt07-20261220).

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

## Prompt 08 — Final Hardening (21/12/2026)

SPEC-002 vẫn `IN_REVIEW`, UI `PENDING OWNER REVIEW`. SPEC-003 chưa bắt đầu. Không upload, không AI, không đổi backend, không thêm dependency (`pubspec.yaml`/`pubspec.lock` không đổi).

**Mốc bắt đầu:** `main` tại `551420465b2a19077dab056a506e774c57b74d3f`, cây sạch. Flutter 3.50.3 / Dart 3.14.3, Windows 11. Mốc test: analyze sạch, [509 PASS + 1 SKIP](logs/prompt08-baseline-flutter-test.txt).

**Ủy quyền của Owner (Prompt 08):** sửa lỗi và cảnh báo trong prompt, thêm test, tinh chỉnh UI Video Input, thumbnail Web thật, accessibility carousel Home, cập nhật tài liệu, commit, push `origin/main`, theo dõi CI. Không force push, không deploy, không chuyển `DONE`, không tự duyệt UI.

### Phát hiện, nguyên nhân và kết quả

Test hồi quy được chạy trên bản sao mã mốc trước khi công nhận: [domain/controller 9/9 RED](logs/prompt08-red-domain-controller.txt), [giao diện 20 RED](logs/prompt08-red-ui.txt), [bấm hai lần 3/3 RED](logs/prompt08-red-sheet-double-tap.txt).

| ID | Xác minh | Nguyên nhân gốc | Cách sửa | Trạng thái |
|---|---|---|---|---|
| B1 High | Đúng | `_failSlot` bỏ luôn clip đang dùng và xóa file của nó | Giữ clip; blocker `replacementUnresolved`; thông báo trên đúng video với `Try again` / `Keep current video`; không qua bước, không manifest khi đang đọc file | PASS |
| B2 High | Đúng | Bộ đọc manifest tin trường dẫn xuất (cờ, độ sáng, kích thước, id) | Một hàm `clipQualityFlags` cho ghi và đọc; `_checkConsistency`; `build` trả `null` thay vì ghi bản mâu thuẫn. Vẫn v1. Câu trả lời góc quay không được lưu nên chỉ kiểm được hình dạng cờ | PASS |
| B3 High | Đúng | Dùng lại kết luận lưu lúc nhận clip, không theo giới hạn đang dùng | `validationUnder(limits)` ở mọi nơi; assert cho giới hạn vô nghĩa. Nới giới hạn không khôi phục file của clip đã bị từ chối lúc nhận | PASS |
| B4 Medium | Đúng | "Chưa chắc" và "Không" cùng sinh một cờ | Cờ mới `low_light_unsure_reported`, không chặn | PASS (ma trận 27 ca) |
| B5 High | Đúng | Consent gắn với phiên; clip mới bị đo ngay | Consent gắn với cặp clip; đo cần cả quyền và consent; pick khôi phục phải chọn vai trò và xác nhận quyền | PASS |
| B6 Medium | Đúng, đo trên trình duyệt: Back ở Confirm nhảy thẳng về Home và mất phiên; mở thẳng URL không có nút Back | Các bước không có trong lịch sử trình duyệt; route không có cha | `FlowHistory` (web) và route `analysis/new` là con của `/`. Tải lại trang thì về Home hoặc Add trống (phiên không lưu) | PASS |
| B7 Medium | Đúng một phần: hai nhóm câu hỏi có thể mở cùng lúc | Mỗi clip giữ cờ mở riêng | Một `_openedId`; clip chưa trả lời được ưu tiên; không khóa clip nào | PASS |
| B8 | Rà state: còn kết luận `rejected` khi đang chọn/đọc file | `assessSession` không biết có file đang tới | `clipsChanging` trả `SessionIncomplete`; chuỗi ngẫu nhiên 600 bước kiểm bất biến | PASS |
| C1 | Đúng: hộp "Still needed" cách thanh dưới **0 dp** | `ensureVisible` đặt sát mép | Tự tính offset, cách 16 dp; 8 kích thước/cỡ chữ | PASS |
| C2 | Web chưa có thumbnail | — | Một khung hình do trình duyệt cắt (≤ 320 px, tổng tối đa 10 s), thu hồi object URL cùng clip | PASS trên Chromium |
| C3 | Đúng | Một nhãn "Needs attention" cho mọi cảnh báo | `Ready`, `Ready with suggestions`, `Action required`, `Processing`, có icon | PASS |
| C4 | Câu số ít dùng cho "Both videos" | Chuỗi không có số nhiều | Plural ICU trong ARB EN/VI | PASS |
| C5 | Đúng: nút tạm dừng cao **26 dp** | Chỉ bọc các chấm | `InkWell` ≥ 48 × 48, focus được, chấm giữ nguyên kích thước; Home cao thêm khoảng 22 dp. Home chỉ đổi 2 file ([đối chiếu SHA](logs/prompt08-homepage-sha256.txt)) | PASS |
| C6 | Đúng: tiêu đề bước thiếu kỹ thuật; nút lặp không phân biệt video | `ExcludeSemantics` | Nhãn đầy đủ; guideline tap target, nhãn và tương phản trong widget test sáng/tối | PASS tự động; **TalkBack/VoiceOver NOT RUN** (không có thiết bị) |
| C7 | Rà giao diện | — | Gợi ý Add nói rõ video còn thiếu; mỗi bước bắt đầu ở đầu trang; thêm khoảng trước `Edit answers` | PASS |
| D1 | Tái hiện. App tối giản (chỉ một `CircularProgressIndicator`, không code ARTY, không Device Preview) cũng ném đúng assertion sau Hot Restart: 2 939 dòng lỗi sau 5 lần; F5 và bản release: 0 ([log](logs/prompt08-engineflutterview-control.txt)) | Web engine Flutter 3.50.3 giải phóng view khi vòng vẽ của thế hệ trước còn chạy | Không sửa SDK, không nuốt lỗi; sau Hot Restart thì F5 | **Upstream**, chỉ debug |
| D2 | Đúng là có lỗi, thuộc plugin | `image_picker_for_web 3.1.1`: `oncancel` không kiểm tra `isCompleted` | Không sửa plugin, không nuốt lỗi ([bằng chứng](logs/prompt08-web-picker-double-completion.txt)) | Upstream; không tái hiện bằng thao tác người dùng |
| D3 | Xem [Android](#android-prompt-08) | Khung bị bỏ tập trung ở lúc mở app (debug JIT, emulator headless); không rơi vào chọn, probe, xem trước, thay clip | Không sửa: chưa thấy điểm nghẽn trong code ARTY | **LIMITED**: chưa đo trên thiết bị thật |
| D4 | Test bị skip: `links a symbolic link to a file is never followed or deleted` (máy Windows này không tạo được symlink file) | Quyền của Windows | Không đổi quyền hay Developer Mode. Trên CI Linux test chạy và PASS (run `50597808129`, 510 test) | SKIP tại máy, PASS trên CI |
| D5 | Log cũ có khoảng trắng cuối dòng | Đầu ra thô | Không sửa lịch sử; thay đổi mới qua `git diff --check` | Giữ nguyên |

### Lỗi tìm thêm khi làm

1. **Có từ trước:** khi bật trình đọc màn hình trên web, bấm đúp nhanh nút `Cancel`/`Continue` trong hộp quyền gọi `pop` hai lần, đóng luôn màn hình và mất phiên. Tái hiện trên trình duyệt và bằng test semantics; đã sửa.
2. Do chính đợt này (đã sửa trước commit): hai lần Back liên tiếp khi trình duyệt chưa kịp chuyển bỏ qua một bước; pick khôi phục đã xác nhận không được đo dù đã consent; thời gian tạo thumbnail có thể sát mức chặn probe 45 s.
3. `flutter drive` ghi ảnh Android vào thư mục bằng chứng Prompt 06; đã đổi sang `ui/prompt-08/android/` để không ghi đè lịch sử.

Ba test cũ bảo vệ hành vi trái yêu cầu mới được sửa, có ghi chú trong test: thay file không đọc được (trước: bỏ clip cũ), consent trước khi chọn clip (trước: đo ngay), pick khôi phục (trước: xác nhận quyền không cần vai trò). `readyUp` trong `test/support/video_world.dart` nay cấp consent sau khi chọn hai clip.

### Kiểm tra đã chạy

| Lệnh | Kết quả |
|---|---|
| `flutter analyze` | PASS, không vấn đề ([log](logs/prompt08-flutter-test.txt)) |
| `dart format --output=none --set-exit-if-changed lib test integration_test` | PASS |
| `flutter test` | **660 PASS + 1 SKIP** (mốc 509 + 1; thêm 151: regression 9, replacement 38, manifest 73, giao diện 30, Home 1). Log không có `Warning:`, chạm hụt, overflow, `after dispose`, `Unhandled Exception`, `Timer is still pending`, `Bad state` |
| `flutter build web --debug` và `--release` | PASS |
| `python scripts/check_release_build.py --release … --debug …` | PASS, 25 dòng kiểm tra, `ALL CHECKS PASSED` (bản build cuối) |
| `python scripts/check_docs_consistency.py` | PASS 22/22 |
| `uv run --no-project python scripts/verify_test_isolation.py` (gồm toàn bộ cổng backend) | PASS 17/17 |
| `uv run --locked ruff check .` / `uv run --locked pyright` (backend) | PASS / 0 lỗi |

### Android (Prompt 08)

Emulator `Medium_Phone_API_37.0` (Android 17, x86_64), `-no-snapshot-save`, bản **debug**. Picker giả, còn lại là app và probe Kotlin thật.

- `flutter drive … video_input_flow_test.dart`: **10 ca PASS** ([log](logs/prompt08-android-flow.txt), [số đo](logs/prompt08-android-flow-metrics.json), [ảnh](ui/prompt-08/android/)): hai clip tới `ready`; 61 s bị từ chối; cặp bị từ chối rồi phục hồi; file giả; file cắt cụt; "No" toàn thân; xem trước phát được; biên 100 000 000 byte; thay clip 12 lần; không mở kết nối mạng.
- Thời gian chọn tới lúc hiện clip: 3,2 s (clip đầu), 2,3 s (clip hai), 2,4 s (100 MB). Thay 12 lần: 2,1–2,6 s mỗi lần, RSS 526 → 535 MB.
- **Khung hình bị bỏ (D3):** `Skipped 39` lúc mở app, `66` và `164` ở lần dựng màn hình đầu tiên của ca đầu (debug JIT, khởi động lạnh), `32` lúc đóng. Không dòng nào rơi vào lúc chọn, probe, xem trước hay thay clip; không có `Davey!` trong lần chạy này.
- 10 dòng `sending message to a Handler on a dead thread` (MediaCodec của ExoPlayer sau khi đóng xem trước), lần chạy Prompt 06 có 6; không thấy ảnh hưởng.
- Probe Kotlin thật: `android_probe_test.dart` **22/22** ([ma trận](logs/prompt08-android-probe-matrix.json)); hủy đo native: `android_cancel_test.dart` **8/8** ([số đo](logs/prompt08-android-cancel-evidence.json): 12 khung 975 ms khi không hủy, 4 khung 332 ms khi hủy lúc đang chạy).
- Bản **profile** ([số đo](logs/prompt08-android-profile-start.txt)): khởi động lạnh trung vị **2,1 s** (6 lần, 1,95–2,74 s), mở lại từ nền trung vị **0,29 s** (5 lần); PSS 112 MB, RSS 231 MB ở Home; mỗi lần khởi động lạnh bỏ 35–48 khung. Số của emulator, không đại diện điện thoại thật; chưa đo thời gian khung trong luồng Video Input ở profile.

### Trình duyệt thật (bản release)

Chromium qua playwright-cli, fixture tổng hợp: hai thumbnail khác nhau (dọc xanh, ngang cam); 2 video + 2 ảnh tạo ra, xóa một clip giải phóng 2, rời màn hình thì còn 0; HEVC `.mov` không mở được trong Chromium headless và URL được thu hồi; Back/Forward/mở thẳng URL/tải lại như mô tả ở B6. Console bản release trong một lượt thêm và thay video: 6 dòng, không dòng nào chứa blob URL hay đường dẫn máy.

### Ảnh

**92 ảnh web** tại [ui/prompt-08/](ui/prompt-08/) (`p08-<số trạng thái>-<tên>-<W>x<H>-<dark|light>-<en|vi>[-2x].png`) và **14 ảnh Android** tại [ui/prompt-08/android/](ui/prompt-08/android/) (`android-native-home.png` do `flutter drive` chụp khi ảnh asset chưa giải mã xong nên trống thumbnail và nền banner; `android-native-home-settled.png` chụp bằng `adb screencap` 25 s sau khi mở app, đủ ảnh). Chụp bằng [prompt08_capture.js](../../e2e/prompt08_capture.js) ([cách điền chuỗi](../../e2e/prompt08_capture.py)); mỗi ảnh chỉ chụp sau khi tìm thấy chữ cần thấy, lỗi trang hay bấm hụt sẽ dừng lượt. Fixture tổng hợp.

| Nhóm | Trạng thái | Ghi chú |
|---|---|---|
| Home | 01, 02, 34 | 01 (debug) và 02 dùng bản **debug** vì carousel chỉ có dữ liệu mẫu ở debug; `01-home-release-no-mock` là bản release |
| Add | 03–10 | rỗng, một clip, hai thumbnail thật khác nhau, quá 100 MB, quá 60 s |
| Review | 11–14 | một nhóm mở, sửa câu trả lời khi clip kia chưa xong |
| Thay video | 15–18, 26 | 18 là **giả lập** sự kiện `cancel` của trình duyệt (không điều khiển được hộp thoại file) |
| Cảnh báo | 19–24, 31 | No / Not sure không gộp; câu chung số nhiều |
| Chặn và ready | 25, 27–30 | 29 ở mọi kích thước, sáng/tối, VI, 2× |
| Điều hướng | 32, 33a, 33b | Back trình duyệt; mở thẳng URL |

Kích thước: 320×568, 390×844, 430×932, 844×390, 820×1180, 1366×768, 1920×1080. Đã xem bằng mắt toàn bộ qua tấm ghép. Chụp lại một nhóm (thay video): script kỳ vọng sai trạng thái của clip mới, app hiển thị đúng. Trạng thái không tạo được bằng picker thật (từ chối quyền, pick khôi phục) nằm ở widget test, không có ảnh.

### Từng file và mục đích

Đường dẫn tính từ gốc repo. `A` thêm, `M` sửa; không xóa, không đổi tên.

| File | | Mục đích |
|---|---|---|
| `frontend/lib/features/video_input/domain/video_clip.dart` | M | Vai trò chưa xác nhận của pick khôi phục; kiểm lại theo giới hạn đang dùng; một hàm cờ chất lượng |
| `frontend/lib/features/video_input/domain/video_validation.dart` | M | Mã `low_light_unsure_reported` cho "Not sure" |
| `frontend/lib/features/video_input/domain/video_input_limits.dart` | M | Chặn cấu hình giới hạn vô lý |
| `frontend/lib/features/video_input/domain/video_session.dart` | M | Lần thay chưa xong chặn readiness |
| `frontend/lib/features/video_input/domain/video_manifest.dart` | M | Kiểm nhất quán khi dựng và đọc manifest; consent bắt buộc |
| `frontend/lib/features/video_input/application/video_input_controller.dart` | M | Giữ clip cũ khi thay lỗi; thu hồi consent theo cặp; đo sau khi xác nhận pick khôi phục |
| `frontend/lib/features/video_input/application/video_input_state.dart` | M | Trạng thái đang thay, thay chưa giải quyết |
| `frontend/lib/features/video_input/application/video_input_providers.dart` | M | Cấp lịch sử trình duyệt và chủ URL cho probe |
| `frontend/lib/features/video_input/data/flow_history.dart`, `flow_history_port.dart`, `flow_history_stub.dart`, `flow_history_web.dart` | A | Back trình duyệt lùi từng bước |
| `frontend/lib/features/video_input/data/web_thumbnail.dart`, `web_thumbnail_stub.dart`, `web_thumbnail_web.dart` | A | Thumbnail thật trên web |
| `frontend/lib/features/video_input/data/video_player_probe.dart`, `arty_clip_files.dart` | M | Gắn thumbnail web và vòng đời object URL |
| `frontend/lib/features/video_input/presentation/add_step.dart` | M | Gợi ý nói rõ video còn thiếu |
| `frontend/lib/features/video_input/presentation/review_step.dart` | M | Một nhóm câu hỏi mở; khoảng trước `Edit answers` |
| `frontend/lib/features/video_input/presentation/confirm_step.dart` | M | Cảnh báo No / Not sure; khoảng cách tới thanh dưới |
| `frontend/lib/features/video_input/presentation/video_zone.dart`, `video_widgets.dart`, `video_texts.dart`, `clip_thumbnail.dart` | M | Báo lỗi thay và nút Retry; trạng thái, nhãn theo từng video; thumbnail |
| `frontend/lib/features/video_input/presentation/rights_sheet.dart`, `clip_preview_sheet.dart` | M | Bấm đúp không đóng cả màn hình |
| `frontend/lib/features/video_input/presentation/video_input_actions.dart`, `video_input_screen.dart`, `video_input_view.dart` | M | Nút Back thống nhất, lịch sử, cuộn đầu bước, ngữ nghĩa tiêu đề |
| `frontend/lib/core/router/app_router.dart` | M | `analysis/new` là con của `/` để có đường về Home |
| `frontend/lib/features/shell/promotion_carousel.dart` | M | Nút tạm dừng 48×48, bàn phím, ngữ nghĩa |
| `frontend/lib/l10n/app_en.arb`, `app_vi.arb`, `generated/app_localizations*.dart` | M | Chuỗi mới EN/VI và mã sinh |
| `frontend/test/video_input/prompt08_regression_test.dart`, `prompt08_replacement_test.dart`, `prompt08_manifest_test.dart`, `prompt08_ui_test.dart` | A | 150 test hồi quy |
| `frontend/test/home_screen_test.dart` | M | Test nút tạm dừng |
| `frontend/test/support/video_world.dart`, `video_input/video_input_controller_test.dart`, `video_input_rejected_controller_test.dart`, `video_input_remediation_test.dart` | M | Theo hành vi mới (thay lỗi, consent, pick khôi phục) |
| `frontend/test_driver/integration_test.dart` | M | Ảnh Android ghi vào `prompt-08`, không đè Prompt 06 |
| `tests/e2e/prompt08_capture.js`, `prompt08_capture.py` | A | Chụp ảnh web |
| `tests/evidence/SPEC-002/logs/prompt08-*` (13 file) | A | Baseline, RED, test cuối, Android, D1, D2, SHA Home |
| `tests/evidence/SPEC-002/ui/prompt-08/*.png` (92) và `ui/prompt-08/android/*.png` (14) | A | Ảnh hiện hành |
| `tests/evidence/SPEC-002/README.md` | M | Mục Prompt 08 |
| `docs/STATUS.md`, `docs/DECISIONS.md` (ADR-025), `docs/DESIGN.md` (§4.2), `docs/specs/SPEC-002-VIDEO-INPUT.md` | M | Trạng thái, quyết định, hành vi, yêu cầu hồi quy |

Ngoài Git, không chứa dữ liệu cần giữ: thư mục tạm của phiên (bản sao baseline, app đối chứng D1, đã xóa), `.playwright-cli/` (bị ignore). Hai nhánh phụ thuộc, lockfile và backend không đổi.

### Giới hạn và cảnh báo còn lại

| Mục | Trạng thái |
|---|---|
| Android vật lý, iOS native | NOT RUN (không có thiết bị / Mac) |
| TalkBack, VoiceOver | NOT RUN |
| Thumbnail web trên Safari, Firefox | NOT RUN (chỉ Chromium) |
| Tải lại trang web | Mất phiên (không lưu nháp, theo thiết kế) |
| Manifest v1 không lưu câu trả lời góc quay | Giới hạn của hợp đồng; đổi cần version mới |
| `disposed EngineFlutterView` khi Hot Restart (debug) | Xem D1 |
| `Future already completed` của `image_picker_for_web` | Upstream, xem D2 |
| Ảnh Android có nút công cụ xanh góc trên | Chỉ bản debug |

### Dọn đĩa, Git và CI

| Thời điểm | Ổ C trống |
|---|---|
| Đầu phiên | 50,4 GB |
| Trước khi dọn | 30,5 GB |
| Sau khi dọn | 41,5 GB |

`cleanup_disk.ps1 -ReportOnly`, rồi `cleanup_disk.ps1 -ProjectBuild`: snapshot emulator (4 GB), cache Gradle (1,9 GB), `frontend/build` (2,1 GB), rác ARTY trong `%TEMP%`; script báo +9,1 GB. Phần còn lại là thư mục tạm của phiên. Daemon Gradle, Kotlin, emulator, server và app đối chứng do phiên này mở đã dừng trước. Hai file `arty_preview_8081.log*` đang bị một preview không do phiên này mở giữ nên để nguyên. Không chạy `-CompactDocker` (C trên 30 GB; VHDX 21,6 GB so với khoảng 19 GB Docker đang dùng). Volume có tên, container và dữ liệu PostgreSQL/Redis không bị đụng.

Commit, push và CI: xem [dòng bàn giao](../../../docs/STATUS.md#claude-prompt08-20261221).

<a name="prompt-09"></a>
## Prompt 09 — Core Fixes & Navigation Foundation

22–23/12/2026 · Claude Code · SPEC-002 vẫn `IN_REVIEW`, UI `PENDING OWNER REVIEW`. SPEC-001 `DONE`, SPEC-003/027/028 `PLANNED`. Không làm AI, chấm điểm, tập luyện thật, đăng nhập, upload, billing hay deploy.

**Nền:** `8de1bdf18dbb704c150d5bb328333c0c8dc39a56`, cây sạch, HEAD = `origin/main`, `flutter test` 660 PASS + 1 SKIP. **Môi trường:** Windows 11 (10.0.26300), Flutter 3.50.3, Dart 3.14.3, Chromium qua playwright-cli, Android Emulator `Medium_Phone_API_37.0` (API 37, x86_64, `-no-snapshot-save`). `flutter doctor -v`: Android toolchain đạt; Chrome không có (web chạy bằng Chromium của Playwright và Edge); Visual Studio có cảnh báo (không liên quan).

### Phát hiện của Codex và lỗi đã sửa

Thứ tự làm: sửa B1–B6 và chạy cổng chất lượng trước, rồi mới làm giao diện. RED trên mã nền nằm ở [prompt09-red.txt](logs/prompt09-red.txt) (117 test domain/controller/UI đỏ, 2 test tài nguyên đỏ, công cụ kiểm giới hạn khi tắt assert đỏ 9 mục).

| ID | Tái hiện | Nguyên nhân | Sửa | Test |
|---|---|---|---|---|
| B1 | Manifest `frame_rate_fps`, `bit_depth`, `rotation` = -5 được đọc là `ready` | Chỉ kiểm thời lượng/dung lượng; adapter chuyển thẳng giá trị nền tảng | Adapter đổi giá trị vô lý thành "không biết"; domain từ chối `metadataInvalid`; manifest từ chối ghi/đọc | `prompt09_domain_test`, `android_media_probe_test` |
| B2 | Consent `2026-02-31`, `25:00` được chấp nhận | `DateTime.tryParse` tự cuộn ngày sai | Mẫu chặt `YYYY-MM-DDTHH:MM:SS[.f]Z` và kiểm từng khoảng | `prompt09_domain_test` |
| B3 | Giới hạn vô nghĩa đi qua trong release | Chỉ `assert`, bị bỏ ở release | Factory ném `ArgumentError`; hằng `defaults`; `tool/verify_runtime_validation.dart` chạy trong CI khi tắt assert | `prompt09_limits_test`, công cụ CI |
| B4 | Lần thay chưa quyết vẫn tạo manifest `rejected` | Nhánh từ chối được xét trước; clip bị từ chối bị loại khỏi "chờ quyết định" | Chờ quyết định trả `SessionIncomplete` trước mọi phán quyết; vùng clip bị từ chối cũng có Thử lại/Giữ; dòng chân trang theo cùng ưu tiên (sót, thấy khi xem ảnh) | `prompt09_replacement_test`, `prompt09_ui_test` |
| B5 | Manifest `rejected` chứa độ sáng của clip chưa xác nhận quyền | Ghi/đọc chỉ xét consent và trạng thái | Cần thêm quyền của đúng clip | `prompt09_domain_test` |
| B6 | Rà vòng đời bất đồng bộ | Đường "kết quả cũ" giải phóng media hai lần; chuyển vai trò pick khôi phục để lại lỗi cũ trên ô đích | Giải phóng đúng một lần; đặt lại ô đích | `prompt09_resources_test`, `android_media_probe_test` |
| C1 | Đồng hồ/icon đen trên Home tối khi máy để Light | `MaterialApp` đặt overlay theo theme, không theo nền thật | `systemOverlayFor` + `AnnotatedRegion` theo từng màn | `system_overlay_test`; [ảnh release trên emulator](ui/prompt-09/android/) |
| C4 | Cổng chất lượng trước khi làm UI | — | analyze sạch, 876 PASS + 1 SKIP, công cụ kiểm giới hạn đạt khi bật và tắt assert | — |

**Lỗi do chính đợt này tạo ra, đã sửa trước commit:** nhãn thanh tab gãy giữa từ ở 320 px chữ 2× (test responsive); wordmark mở công cụ debug lộ vùng chạm 36 px (test tap target); thẻ Compare with Idol để chữ trắng trên nền trời sáng khi chữ to, và bị thanh tab che ở màn ngang (xem ảnh; test `analyze_card_test` RED rồi GREEN). **Có từ trước, chưa sửa:** `assets/home/shooting.jpg` (ảnh tạo bằng AI, chỉ hiện ở dữ liệu mẫu) có hình giống logo swoosh trên giày; nên thay trước khi dùng công khai.

**Test cũ phải sửa vì yêu cầu điều hướng đổi** (không xóa, không bỏ qua): lối vào luồng video đi qua Analyze (`openVideoInput`); Back bước đầu về Analyze thay vì Home; `See all`/avatar mở tab thay vì sheet; `const VideoInputLimits()` → `VideoInputLimits.defaults`; một test giới hạn vô nghĩa đổi sang `throwsArgumentError`.

### Kiến trúc điều hướng ([ADR-026](../../../docs/DECISIONS.md#adr-026))

```text
root navigator
├─ StatefulShellRoute.indexedStack  → AppShell (một thanh tab)
│   ├─ /          Home      (navigator riêng)
│   ├─ /analyze   Analyze
│   ├─ /training  Training
│   ├─ /progress  Progress
│   └─ /profile   Profile
├─ /analysis/new  Video input (che cả shell, không có thanh tab)
└─ /__preview/…   chỉ debug
```

- Router là nguồn duy nhất của tab đang chọn; chạm lại tab chỉ phát sự kiện "cuộn về đầu" (`tabReselectProvider`), tắt hoạt ảnh khi reduce motion.
- Mỗi tab giữ cây màn hình và vị trí cuộn. Phiên video, clip, consent, player, file tạm chỉ sống trong route của luồng.
- Back: Confirm → Review → Add → màn đã mở luồng; mở thẳng địa chỉ thì về Analyze. Android Back ở gốc tab khác Home → Home, ở Home → thoát. Browser Back/Forward theo lịch sử, Forward không hồi sinh phiên cũ, reload không khôi phục video.
- Khi sheet hoặc luồng nằm trên, `TickerMode` của shell tắt (carousel chờ).

### Màn hình: thật, nền, mẫu

| Màn | Thật trong đợt này | Release | Debug (dữ liệu mẫu) |
|---|---|---|---|
| Home | Như trước; thanh tab chuyển vào shell | Rỗng trung thực (giống hệt ảnh Prompt 08: 0 điểm ảnh khác) | Điểm, biểu đồ, carousel, 2 kết quả gần đây |
| Analyze | Thẻ `Compare with Idol` mở luồng thật; hai chế độ khác `Coming soon` | Không có "Recent analysis" | Thêm 2 kết quả mẫu |
| Training | Nền | `Your training starts here` + `Analyze technique` | Buổi tập, bài gợi ý, lịch sử mẫu; `Continue training` chỉ báo là xem trước |
| Progress | Nền | `No progress yet`, không điểm, không 0 | 74/100, biểu đồ, theo kỹ năng, lịch sử mẫu |
| Profile | Nền | Khách, `Accounts are not available yet.` | `Sample Player` |

Chuỗi mẫu là hằng Dart sau `kPreviewEnabled`; `check_release_build.py` thêm "Weak-foot finishing", "Cone weave at pace", "Sample Player", "Central midfielder" và ba đối chứng dương. Không có tài khoản, gói trả phí, đăng xuất hay xóa giả. Backend không đổi.

### Lệnh và kết quả

| Lệnh | Kết quả |
|---|---|
| `flutter pub get` | PASS, lockfile không đổi |
| `flutter analyze` | PASS, không vấn đề |
| `dart format --output=none --set-exit-if-changed lib test integration_test tool test_driver` | PASS |
| `flutter test` | **1251 PASS + 1 SKIP** ([theo từng file](logs/prompt09-flutter-tests.txt); SKIP là test symlink cần quyền Windows, CI Linux chạy). Không có chạm hụt, overflow, `setState` sau dispose, timer còn treo, `Unhandled Exception`, `Bad state` |
| `dart run tool/verify_runtime_validation.dart` | PASS khi tắt và bật assert |
| `flutter build web --debug` / `--release` | PASS |
| `python scripts/check_release_build.py --release … --debug …` | PASS `ALL CHECKS PASSED` |
| `uv run --no-project python scripts/verify_test_isolation.py` (gồm toàn bộ cổng backend) | PASS 17/17 |
| `uv run --locked ruff check .` / `uv run --locked pyright` (backend) | PASS / 0 lỗi |
| `python scripts/check_docs_consistency.py` | PASS 22/22 |

Test mới: `navigation_test` 35 (thanh tab, chọn/đọc màn hình, đường dẫn, không tạo phiên video, Back hệ thống, giữ cuộn, 120 lần đổi tab: 1 thanh, 1 Home, 6 navigator, không còn callback khung hình; tab ẩn không focus/không đọc), `responsive_tabs_test` 330 (5 tab × 8 cỡ × chữ 1×/2× × sáng/tối × EN/VI, thêm Dynamic Island dọc/ngang), `system_overlay_test` 3, `analyze_card_test` 6, `prompt09_*` 215, probe Android Dart 9.

### Trình duyệt thật (Chromium qua playwright-cli)

[prompt09_capture.js](../../e2e/prompt09_capture.js) ([điền chuỗi](../../e2e/prompt09_capture.py)) chạy bản release (và debug cho dữ liệu mẫu). Phần `flows` đạt 43 kiểm tra: đổi năm tab và địa chỉ; Home → Analyze → Compare with Idol → Add → Review → Confirm với hai file thật; browser Back từng bước, Forward mở phiên mới rỗng; Back app bar; mở thẳng `/analysis/new`, tải lại, Back về Analyze; tải lại từng tab; tải lại trong luồng không khôi phục video; Home giữ vị trí cuộn (392 = 392) và chạm lại về đầu. Không có lỗi trang hay lỗi console; console release không chứa địa chỉ blob, tên file video hay đường dẫn. Phần `video`: thay file hỏng giữ video cũ, đổi video rút consent và câu trả lời góc quay, cặp bị từ chối hoãn phán quyết khi còn lần thay chưa quyết.

### Android (emulator, không phải điện thoại thật)

- `flutter drive … video_input_flow_test.dart`: **11 ca PASS** ([log](logs/prompt09-android-flow.txt), [số đo](logs/prompt09-android-flow-metrics.json)), gồm ca mới: năm tab, luồng che thanh, Back hệ thống (qua `handlePopRoute`).
- Probe Kotlin thật `android_probe_test` **22/22** (mọi metadata/phán quyết giống Prompt 08, chỉ khác thời gian đo; [ma trận](logs/prompt09-android-probe-matrix.json)); hủy đo native `android_cancel_test` **8/8** ([log](logs/prompt09-android-probe-cancel.txt)).
- APK **release** x64 cài trên emulator, điều khiển bằng `adb input`, chụp cả thanh hệ thống: icon trắng trên Home tối ngay cả khi hệ thống Light, icon đen trên tab sáng, trở lại trắng sau Back; Back: luồng → Analyze, tab → Home, Home → thoát app.

### Cảnh báo (phân loại)

| Cảnh báo | Nguồn | Tái hiện | Ảnh hưởng | Xử lý |
|---|---|---|---|---|
| `Skipped 33 frames` (ca đầu), `Skipped 41 frames` và một `Davey! 706ms` (lúc đóng, sau khi test đã đạt); Prompt 08: 39/66/164/32 | Debug JIT + emulator (chưa chứng minh trên máy thật) | Có | Giật lúc dựng đầu và lúc đóng | Probe đã chạy trên executor riêng (đọc mã). APK release cùng emulator: không dòng `Skipped` nào của tiến trình ARTY khi mở app, đổi tab, đổi Light/Dark, mở/đóng luồng (dòng duy nhất là của Pixel Launcher). Đường chọn video release chưa đo |
| `sending message to a Handler on a dead thread` (8 dòng, 4 lần; Prompt 08: 10 dòng) | MediaCodec của ExoPlayer (media3 1.9.2 qua `video_player`) sau `Release` | Có | Không thấy | Đọc mã: player dispose đúng một lần, gỡ listener. Ghi nhận upstream; không nâng dependency |
| `NuMediaExtractor: failed to create` | Test cố ý đưa file văn bản đổi đuôi | Có | Không | Đúng dự kiến |
| D1 `EngineFlutterView` đã dispose, D2 `image_picker_for_web` hoàn tất hai lần (Prompt 08) | Upstream | Không chạy lại đối chứng (SDK/dependency không đổi) | Như đã ghi | Lượt trình duyệt Prompt 09 không có lỗi trang/console |

### Hiệu năng (quan sát, chưa đo khung hình)

Chọn tới lúc hiện clip 2,1 s và 2,2 s; 100 MB 2,2 s; thay 12 lần 2,0–2,4 s, RSS 512 → 530 MB (Prompt 08: 526 → 535 MB). Đổi tab 120 lần không tích lũy widget/callback. Carousel đứng khi tab ẩn hoặc có sheet (test widget, chưa kiểm bằng mắt trên Android). Không đo frame timing hay bộ nhớ web.

### Ảnh chụp

**126 ảnh** trong [ui/prompt-09/](ui/prompt-09/): 98 web (`home/`, `analyze/`, `training/`, `progress/`, `profile/`, `navigation/`, `video-input/`; 53 release, 45 debug có dữ liệu mẫu) và 28 Android (19 debug từ `flutter drive`, 9 `p09-release-device-*` có thanh hệ thống). Cỡ: 320×568 (cả VI chữ 2×), 390×844, 430×932, 844×390, 820×1180, 1366×768, 1920×1080; sáng/tối; EN/VI. Video trong mọi ảnh là fixture tổng hợp. Tất cả đã xem qua contact sheet, các màn chính mở ở kích thước gốc. Đối chiếu Home trước/sau: bản release **giống hệt từng điểm ảnh** so với Prompt 08; bản debug chỉ khác slide carousel đang dừng.

### Dọn đĩa

| Thời điểm | Ổ C trống | Ổ D trống |
|---|---|---|
| Đầu đợt (22/12) | 40,2 GB | 75,5 GB |
| Sau emulator, build Android và kiểm cách ly Docker (emulator đã tắt) | 24,6 GB | 74,0 GB |
| Sau phần dọn thường của `cleanup_disk.ps1 -PackageCaches -ProjectBuild` | 38,6 GB | 75,4 GB |
| Sau khi nén `docker_data.vhdx` (23/12 00:51) | 41,5 GB | 75,4 GB |

Đã dọn: build cache Docker (6,35 GB → 0), snapshot emulator (4,0 GB), cache Gradle 9.5.0 (1,6 GB; daemon do đợt này khởi động đã dừng bằng `gradlew --stop`), cache npm và uv, `frontend/build`. Không đụng volume có tên (`arty_db-data`, `arty_redis-data`), dữ liệu, fixture, bằng chứng hay Thùng rác; không dùng `down -v` hay `system prune --volumes`. Volume vô danh mồ côi: 0.

Nén `docker_data.vhdx` (`-CompactDocker -AcceptDockerRestart`): **đã chạy** sau khi hộp thoại UAC được chấp nhận; file 23,0 → 21,7 GB (image Docker còn khoảng 14 GB, nên chỉ thu lại được một phần). Docker Desktop và `arty-db-1` đã bật lại (healthy, `pg_isready` nhận kết nối); volume `arty_db-data`, `arty_redis-data` còn. Container tạm của MCP `postgres-arty-dev` mất theo lần khởi động lại, nên MCP đó ngắt trong phiên này. Hai file `arty_preview_8081.log*` trong Temp không xóa được vì một tiến trình preview có từ trước đang giữ.

### Giới hạn và việc còn mở

- **NOT RUN:** điện thoại Android/iPhone thật, iOS native, TalkBack, VoiceOver (ngữ nghĩa chỉ kiểm bằng test và cây semantics web), Safari/Firefox, chữ 2× trên web ngoài 320×568, chọn video bằng bộ chọn thật trên Android release.
- **LIMITED:** khung hình Android chỉ trên emulator.
- Training/Progress/Profile là màn nền; chưa có tính năng thật. Analyze My Technique và Compare with Myself chưa làm.
- Manifest v1 chưa lưu câu trả lời góc quay (như Prompt 08).
- **Bước kế tiếp:** Owner xem ảnh và preview, duyệt UI; Codex kiểm toán lại (xem dòng bàn giao trong [STATUS](../../../docs/STATUS.md#claude-prompt09-20261223)).

### Từng file và mục đích (Prompt 09)

| File | Loại | Mục đích |
|---|---|---|
| `.github/workflows/ci.yml` | Sửa | Thêm bước kiểm giới hạn khi tắt assert |
| `frontend/lib/features/shell/{app_tab,app_bottom_navigation,app_shell,tab_reselect,tab_page,app_sheet,analysis_row,sample_text}.dart` | Thêm | Shell năm tab, khung màn chính, widget dùng chung tách từ Home |
| `frontend/lib/features/analyze/analyze_screen.dart` | Thêm | Tab Analyze |
| `frontend/lib/features/training/{training_data,training_screen}.dart` | Thêm | Tab Training nền |
| `frontend/lib/features/progress/{progress_data,progress_screen}.dart` | Thêm | Tab Progress nền |
| `frontend/lib/features/profile/{profile_data,profile_screen}.dart` | Thêm | Tab Profile nền |
| `frontend/lib/core/router/app_router.dart` | Sửa | `StatefulShellRoute`, route luồng video ở root |
| `frontend/lib/core/theme/app_theme.dart`, `frontend/lib/app.dart` | Sửa | Overlay hệ thống theo nền, `MainColors` |
| `frontend/lib/features/shell/{home_screen,home_score}.dart` | Sửa | Home dùng shell; tách `TrendDelta`, `ScoreChart` |
| `frontend/lib/features/preview/{preview_toolbar,video_input_scenarios,video_input_scenario_screen}.dart` | Sửa | Ẩn nút debug ở gốc tab; `VideoInputLimits.defaults` |
| `frontend/lib/features/video_input/domain/{video_input_limits,video_manifest,video_metadata,video_session,video_validation}.dart` | Sửa | B1–B5 |
| `frontend/lib/features/video_input/application/{video_input_controller,video_input_providers,video_input_state}.dart` | Sửa | B4, B6 |
| `frontend/lib/features/video_input/presentation/{video_input_screen,video_input_view,video_texts,video_zone}.dart` | Sửa | Đích Back, chân trang, câu lỗi metadata, Thử lại/Giữ |
| `frontend/lib/platform/android_media_probe.dart` | Sửa | Chuẩn hóa metadata |
| `frontend/lib/l10n/app_en.arb`, `app_vi.arb`, `generated/app_localizations{,_en,_vi}.dart` | Sửa | Chuỗi mới; VI `Tiến độ` |
| `frontend/test/{navigation_test,responsive_tabs_test,system_overlay_test,analyze_card_test}.dart`, `frontend/test/video_input/prompt09_{domain,limits,replacement,resources,ui}_test.dart` | Thêm | Regression |
| `frontend/test/{app_shell_test,home_screen_test}.dart`, `test/support/pump_app.dart`, `test/platform/android_media_probe_test.dart`, `test/video_input/{arty_clip_files,prompt08_manifest,prompt08_regression,prompt08_ui,s002_acceptance,video_input_confirm_reveal,video_input_rejected_flow,video_input_screen,video_manifest_consistency,video_manifest,video_session,video_validator}_test.dart` | Sửa | Theo điều hướng và giới hạn mới |
| `frontend/integration_test/{video_input_flow,android_probe}_test.dart`, `frontend/test_driver/integration_test.dart` | Sửa | Lối vào mới, ca điều hướng, ảnh vào `prompt-09/` |
| `frontend/tool/verify_runtime_validation.dart` | Thêm | Kiểm giới hạn khi tắt assert |
| `frontend/README.md` | Sửa | Điều hướng và lệnh kiểm mới |
| `scripts/check_release_build.py` | Sửa | Chuỗi mẫu mới phải vắng trong release |
| `tests/e2e/prompt09_capture.{js,py}` | Thêm | Luồng trình duyệt và chụp ảnh |
| `tests/evidence/SPEC-002/{README.md, logs/prompt09-*, ui/prompt-09/}` | Thêm/Sửa | Bằng chứng |
| `docs/{STATUS,DESIGN,ARCHITECTURE,DECISIONS}.md`, `docs/specs/SPEC-{002,007,012,027,028}-*.md` | Sửa | ADR-026, hợp đồng, điểm vào, bàn giao |

Ngoài Git: script ghép ảnh và log thô trong thư mục tạm của phiên (không cần giữ); APK/bản web trong `frontend/build` (đã dọn); app test đã gỡ khỏi emulator.

<a name="prompt-10"></a>
## Prompt 10 — Final Verification & Regression Fixes

23/12/2026 · Claude Code · SPEC-002 vẫn `IN_REVIEW`, UI `PENDING OWNER REVIEW`. SPEC-001 `DONE`, SPEC-003/027/028 `PLANNED`. Không làm AI, chấm điểm, upload, đăng nhập, tập luyện thật hay deploy.

**Nền:** `525380493c7a63418c2d3fd426838929cf8ec97a`, cây sạch, HEAD = `origin/main`, `flutter test` 1251 PASS + 1 SKIP. **Mã đã thử:** `6db318e` (sửa Forward), `912e57a` (test W1, W2, Back hệ thống), `0ef7dc4` (test trình duyệt và APK release). **Môi trường:** Windows 11 (10.0.26300), Flutter 3.50.3, Dart 3.14.3, Chromium qua playwright-cli, web phục vụ tại `127.0.0.1`, Android Emulator `Medium_Phone_API_37.0` (API 37, x86_64, `-no-snapshot-save`).

**Phạm vi thử (Owner):** không thử máy thật, iOS native hay qua LAN ở giai đoạn này ([UI-REVIEW](../../../docs/UI-REVIEW.md#test-environment)). Các mục đó là `DEFERRED BY OWNER / NOT RUN` và vẫn bắt buộc trước phát hành.

### Bốn cảnh báo

| ID | Cảnh báo (Codex Astra, Prompt 09) | Nguyên nhân | Sửa | Kết quả |
|---|---|---|---|---|
| W1 (HIGH) | Chưa chứng minh không dùng mạng trên cả luồng | Test cũ chỉ chọn một clip | Bộ ghi mạng có ca đối chứng, ba ca emulator, quét tĩnh, kiểm quyền APK release | **PASS**, trong giới hạn nêu dưới |
| W2 (MEDIUM) | Số lần thay video và bộ nhớ đo chưa đúng | Không đúng 12 lần thay; chỉ ghi thời gian | Đúng 1 lần chọn đầu + 12 lần thay, kiểm từng lần, ghi RSS | **PASS** (một lượt đo) |
| W3 (MEDIUM) | Phần đầu STATUS cũ | Mỗi đợt thêm đoạn mới mà không chuyển đoạn cũ đi | Viết gọn phần đầu; đoạn cũ chuyển nguyên văn xuống "Tóm tắt các đợt trước" | **PASS** |
| W4 (HIGH) | Chưa đủ ca Back/Forward/tải lại thật của trình duyệt | Prompt 09 chỉ đi đường bình thường | 12 nhóm ca Playwright; sửa lỗi Forward tìm được | **PASS** (18/18) |

### W1 · Cách ly mạng

- **Quan sát được:** mọi `HttpClient` và `Socket.connect`/`startConnect` của Dart, qua `HttpOverrides` và `IOOverrides` toàn cục ([network_spy.dart](../../../frontend/test/support/network_spy.dart)). Ca đối chứng cố ý mở kết nối tới `192.0.2.1:9` từ zone của test và `Zone.root`: bị từ chối và được ghi lại, nên số 0 sau đó có nghĩa.
- **Emulator, app thật, probe và thumbnail thật, picker giả:** (1) cả luồng hai clip Home → Analyze → Add → Review → Confirm → Ready → thoát, kiểm manifest, không lỗi chưa bắt; (2) các đường từ chối: chưa xác nhận quyền, clip 61 s, file giả, thay hỏng rồi Keep current, chọn lại, chưa consent, rút consent; (3) thoát khi đang đọc file 100 MB. `happy_path_network_attempts` 0, `negative_path_network_attempts` 0.
- **Quét tĩnh** ([s002_no_network_client_test.dart](../../../frontend/test/video_input/s002_no_network_client_test.dart)): mã video input, `lib/platform` và Kotlin không dùng API mạng; `pubspec.yaml` không có gói mạng.
- **APK release:** manifest đã gộp không có `INTERNET`; tiến trình đang chạy không thuộc nhóm `inet` (3003), nên Android không cho nó mở socket IP ([log](logs/prompt10-release-permissions.txt)). `ACCESS_NETWORK_STATE` và `WAKE_LOCK` do androidx.media3 1.9.2 gộp vào; chúng không cho mở kết nối nên không gỡ.
- **Lưu lượng hạ tầng test:** bản debug có `INTERNET` để `flutter drive` nối VM service; đó là kết nối do công cụ mở vào app, không phải app gửi video đi.
- **Giới hạn:** bộ ghi không thấy lưu lượng native (Kotlin, ExoPlayer, plugin), `RawSocket`/`SecureSocket` trực tiếp; bằng chứng cho phần native chỉ là quyền của APK release Android. Bộ chọn ảnh của hệ thống là tiến trình khác, có quyền riêng. Không đo web và iOS.

### W2 · Thay video và bộ nhớ

| Số đo | Prompt 09 (ghi lúc đó) | Prompt 10 |
|---|---|---|
| Lần chọn đầu / lần thay / tổng | không ghi (11 lần đo thời gian) | 1 / 12 / 13 |
| Mỗi lần thay | 2,0–2,4 s | 1932–2115 ms, trung vị 2055 ms |
| RSS trước → sau (chênh) | 512 → 530 MB (+18) | 542 → 541 MB (−1); lượt đầu 538 → 555 (+17) |
| Ngân sách | dưới 80 MB | dưới 80 MB: trong ngân sách |
| Thumbnail còn giữ sau 12 lần | không đo | 1 |

[Số đo đầy đủ](logs/prompt10-android-flow-metrics.json). Đây là RSS của bản debug trên emulator, không chứng minh bộ nhớ không bao giờ tăng.

**Rà vòng đời (đọc mã):** controller tự hủy cùng màn hình và khi đó hủy mọi `CancelToken`, giải phóng clip; decoder của probe `dispose` trong `finally`; player gỡ listener, `dispose` và trả blob URL; kết quả về muộn bị loại bằng generation, `_alive` và so token; thumbnail đi cùng clip, file sót được quét đầu phiên; file tạm chỉ xóa trong thư mục của ARTY và khi không còn clip nào dùng; listener lịch sử trình duyệt gỡ khi `dispose`; mã video input không tạo `Timer` riêng, chỉ `timeout` có hạn. Không thấy chỗ rò. Không đo số decoder hay heap native.

### W4 · Back, Forward, tải lại

Lỗi thật: sau khi rời luồng rồi bấm **Forward**, hoặc Forward tới Confirm khi một lần thay còn chưa quyết, mục lịch sử của bước sau được mở nhưng màn hình đứng ở bước trước; các lần Back tiếp theo không đổi gì. Trước khi sửa: [16 PASS, 2 FAIL](logs/prompt10-browser-history-before-fix.txt) (CASE06, CASE10b). Sửa ở `video_input_view.dart`: tự đi ngược về bước xa nhất hiển thị được. Test hồi quy (đỏ trước, xanh sau) ở `prompt08_ui_test.dart`. Sau khi sửa: [18 PASS, 0 FAIL](logs/prompt10-browser-history.txt).

| Ca | Loại Back | Mong đợi | Thực tế | Kết quả |
|---|---|---|---|---|
| 01 đường bình thường | Trình duyệt | Về Analyze, mở lại thì rỗng | Đúng | PASS |
| 02 từng bước | Trình duyệt | Confirm → Review → Add → Analyze → Home, giữ clip và câu trả lời | Đúng | PASS |
| 03 mở thẳng URL, tab mới | Trình duyệt | Theo lịch sử, không lặp | Về trang trước (`about:blank`); tab không có trang trước thì không đổi gì | PASS (xem ghi chú) |
| 03c mở thẳng URL | **App bar** | Về Analyze | Đúng; Back trình duyệt sau đó hiện luồng rỗng | PASS |
| 04 có trang trước | Trình duyệt | Tôn trọng trang trước | Đúng | PASS |
| 05 mở thẳng, tải lại | Trình duyệt + Forward | Bước 1 rỗng; không khôi phục | Đúng | PASS |
| 06 Forward sau khi thoát | Forward | Bước 1 rỗng; một Back là ra | Đúng sau khi sửa | PASS |
| 07, 08 tải lại ở Review / Confirm | Tải lại | Không giữ video, không hiện bước thiếu dữ liệu | Đúng | PASS |
| 09 bấm Back hai lần liền | Trình duyệt; đúp vào app bar | Mỗi lần đúng một bước | Đúng | PASS |
| 10 thay hỏng rồi Back | Trình duyệt | Không tới được Confirm; không lần Back vô tác dụng | Đúng sau khi sửa | PASS |
| 11 từ Ready | **App bar** và trình duyệt | Ready → Review; giữ tới khi rời | Đúng | PASS |
| 12 lịch sử tab | Back ×4, Forward ×4 | Thanh tab khớp địa chỉ | Đúng | PASS |
| 11, 13 trên APK release | **App bar** và **Back Android** (`KEYCODE_BACK`), picker hệ thống | Confirm → Review → Add → Analyze → Home → thoát | [18 PASS, 0 FAIL](logs/prompt10-android-release-back.txt) | PASS |

Số "clip" trong log trình duyệt đếm nút `Replace`, mà bước 3 không có, nên "0 clip" ở bước 3 không có nghĩa là mất clip.

**Cần Owner xác nhận:** SPEC-002 ghi "Mở thẳng `/analysis/new` thì Back về Analyze". Mũi tên app bar và Back Android làm đúng vậy. Back của **trình duyệt** thì theo lịch sử trình duyệt; app không chèn mục giả để giữ người dùng lại. Đã ghi câu làm rõ, đánh dấu chờ xác nhận, trong SPEC-002.

### Kiểm tra đã chạy

| Lệnh | Môi trường | Kết quả |
|---|---|---|
| `flutter pub get` | host | PASS; lockfile không đổi |
| `dart format --output=none --set-exit-if-changed lib test integration_test tool test_driver` | host | PASS (129 file) |
| `flutter analyze` | host | PASS |
| `flutter test` | host | **1257 PASS + 1 SKIP** (SKIP: test symlink cần quyền Windows, CI Linux chạy) |
| `dart run tool/verify_runtime_validation.dart` | host | PASS |
| `flutter build web --debug` / `--release`; `check_release_build.py` | host | PASS; `ALL CHECKS PASSED` |
| `flutter drive … video_input_flow_test.dart` | emulator, debug | 13 ca PASS ([log](logs/prompt10-android-flow.txt)). Lượt đầu 12 PASS, 1 FAIL do test kỳ vọng sai thời lượng fixture (8,4 s, không phải 8,0 s; [log](logs/prompt10-android-flow-first-run.txt)) |
| `flutter test integration_test/android_probe_test.dart` / `android_cancel_test.dart` | emulator | 22/22 / 8/8 PASS |
| `s002_android_release.py --evidence prompt-10` | emulator, APK release | 18/18 PASS (xem quan sát dưới) |
| `prompt09_capture.py` phần history, flows, video | Chromium, release | 18/18; 43 kiểm tra; đạt. Script dừng nếu có lỗi trang hoặc lỗi console: không lần nào dừng vì vậy |
| phần tabs_release, tabs_debug, sizes (responsive) | Chromium | 23, 22, 28 kiểm tra đạt; ảnh vào `build/` (giao diện không đổi nên không lưu bộ `regression/`) |
| `ruff check`, `pyright` (backend) | host | PASS / 0 lỗi |
| backend pytest trên máy này | — | **NOT RUN** (mã backend không đổi; CI Linux chạy) |

Lượt `flutter drive` chạy trước khi sửa lỗi Forward; chỗ sửa nằm trong listener lịch sử trình duyệt, không được đăng ký trên Android (`history` là `null`). Các lượt APK release, web và `flutter test` chạy trên mã đã sửa.

### Cảnh báo và quan sát

| Mục | Nguồn / mức | Tái hiện | Xử lý |
|---|---|---|---|
| Bấm Compare with Idol lại thấy tab Home (lượt đầu script release, ngay sau khi emulator khởi động nguội) | Chưa rõ | Không: ba lượt đầy đủ 18/18 và tám lần lặp riêng chuyển tiếp đó 8/8 | Logcat không có crash, ANR, khởi động lại hay lỗi Flutter; đọc mã không thấy đường nào từ thẻ đó về Home. **Để mở**, không kết luận là lỗi công cụ |
| `Skipped 31/109/44 frames`, `Davey` 1880 và 757 ms | Debug JIT + emulator | Có | Chưa đo trên máy thật. APK release: một dòng `Skipped 37` sau khi rời app ở Home ([log](logs/prompt10-logcat-release.txt)) |
| `NuMediaExtractor: failed to create` | Test cố ý đưa file hỏng | Có | Đúng dự kiến |
| `Handler on a dead thread`, lỗi MediaCodec, `EngineFlutterView` đã dispose | Upstream (Prompt 08, 09) | Không thấy ở các lượt đợt này ([log](logs/prompt10-logcat-warnings.txt)) | Ghi nhận; không đổi SDK hay dependency |
| `image_picker_for_web` hoàn tất hai lần | Upstream (Prompt 08) | Không thấy lỗi trang ở các lượt trình duyệt | Ghi nhận |

### Ảnh

47 ảnh mới trong [ui/prompt-10/](ui/prompt-10/): `android/` 23, `browser-history/` 10, `video-input/` 10, `navigation/` 4. Đã bỏ 5 ảnh trùng từng byte. Video trong ảnh là fixture tổng hợp. Ảnh các đợt trước không bị ghi đè: `flutter drive` và script trình duyệt nay chỉ ghi vào thư mục bằng chứng khi được chỉ định.

### Dọn đĩa

| Thời điểm | Ổ C trống | Ổ D trống |
|---|---|---|
| Đầu đợt | 43,5 GB | 75,4 GB |
| Thấp nhất đo được (sau các bản build) | 27,7 GB | 74,0 GB |
| Sau `cleanup_disk.ps1 -PackageCaches -ProjectBuild` | 37,1 GB | 75,4 GB |
| Lần cuối, sau lượt APK release và emulator (`-ProjectBuild`) | 37,8 GB | 75,4 GB |

Đã chạy `-ReportOnly` trước khi dọn. Đã dọn: snapshot emulator, cache Gradle, cache npm/uv, `frontend/build`; dừng daemon Gradle và emulator do đợt này khởi động. Hai file `arty_preview_8081.log*` trong Temp không xóa được vì một tiến trình có từ trước đang giữ. `docker_data.vhdx` 21,7 GB, **không nén**: đợt này không build image (build cache 0, volume vô danh 0) và ổ C trên 30 GB. `arty-db-1` healthy; `arty_db-data`, `arty_redis-data` còn. Không dùng `down -v` hay `system prune --volumes`.

### Giới hạn và việc còn mở

- **Chờ Owner:** duyệt UI, nghiệm thu S002, xác nhận hành vi Back của trình duyệt khi mở thẳng URL.
- **Không chặn:** quan sát Home chưa giải thích được ở trên; `assets/home/shooting.jpg` (dữ liệu mẫu) có hình giống logo swoosh, nên thay trước khi dùng công khai (từ Prompt 09).
- **Owner hoãn (`NOT RUN`):** điện thoại Android và iPhone thật, iOS native và Xcode, Safari iPhone, TalkBack/VoiceOver trên máy thật, nhiệt, pin và hiệu năng máy thật.
- **Upstream:** các cảnh báo media3, engine web và `image_picker_for_web` ở trên.
- Firefox và Safari desktop chưa chạy.

### Từng file và mục đích (Prompt 10)

| File | Loại | Mục đích |
|---|---|---|
| `frontend/lib/features/video_input/presentation/video_input_view.dart` | Sửa | Sửa lỗi Forward; thay đổi mã sản phẩm duy nhất |
| `frontend/test/video_input/prompt08_ui_test.dart` | Sửa | Hai test hồi quy Forward |
| `frontend/test/support/network_spy.dart` | Thêm | Bộ ghi mạng và ca đối chứng |
| `frontend/test/video_input/{network_spy_test,s002_no_network_client_test}.dart` | Thêm | Kiểm bộ ghi; quét tĩnh mã |
| `frontend/integration_test/video_input_flow_test.dart` | Sửa | W1, W2, Back từ bốn tab và ở Home |
| `frontend/test_driver/integration_test.dart` | Sửa | Thư mục ảnh theo `ARTY_SCREENSHOT_DIR` |
| `tests/e2e/prompt09_capture.js`, `prompt09_capture.py` | Sửa | Phần `history`; thư mục ảnh theo `--evidence` |
| `tests/e2e/s002_android_release.py` | Thêm | Back và quyền trên APK release với picker hệ thống |
| `docs/STATUS.md` | Sửa | Phần đầu, dòng S002, dòng bàn giao |
| `docs/specs/SPEC-002-VIDEO-INPUT.md` | Sửa | Làm rõ Điều hướng, chờ Owner xác nhận |
| `docs/UI-REVIEW.md`, `frontend/README.md` | Sửa | Môi trường thử giai đoạn này; lệnh chạy test |
| `tests/evidence/SPEC-002/README.md`, `logs/prompt10-*`, `ui/prompt-10/` | Sửa / Thêm | Báo cáo, log, ảnh |

Bàn giao: [dòng Prompt 10 trong STATUS](../../../docs/STATUS.md#claude-prompt10-20261223).

<a name="prompt-11"></a>
## Prompt 11 — Final Regression & Owner Acceptance

23/12/2026 · Claude Code · **SPEC-002 `DONE`, UI `APPROVED`**. SPEC-001 `DONE`. SPEC-003, S027 và S028 `PLANNED` tại thời điểm đóng; SPEC-003 bắt đầu ngay sau đó theo cùng Prompt 11. Không làm chấm điểm, upload, đăng nhập, tập luyện thật hay deploy.

**Nền:** `69871d20061662826015669269ce7bcc41137ec8` (`main`, cây sạch, HEAD = `origin/main`). **Mã đã thử:** `93ae7b8` (W5), `146f650` (W6, W7), `675c440` (bước CI), `bdd413a` (`.gitignore`); mã ứng dụng không đổi so với nền. **Môi trường:** Windows 11 (10.0.26300), Flutter 3.50.3, Dart 3.14.3, Node 26, Python 3.14, Chromium qua playwright-cli 0.1.26, web phục vụ tại `127.0.0.1`, Android Emulator `Medium_Phone_API_37.0` (API 37, x86_64) **khởi động lạnh** (`-no-snapshot-load -no-snapshot-save`).

<!-- flutter-test-latest: 1257 PASS, 1 SKIP -->

### Owner phê duyệt

| Nội dung | Ngày ghi nhận | Ghi chú |
|---|---|---|
| Giao diện đến hết Prompt 10: Home, Analyze, màn nền Training/Progress/Profile, thanh năm mục, luồng Video Input (Add, Review, Confirm, Ready, Rejected, thay video hỏng, cảnh báo), điều hướng giữa các tab, ẩn thanh ở luồng chi tiết | 23/12/2026 (Prompt 11) | Không bao gồm giao diện mới của SPEC-003 trở đi |
| Hành vi Back của trình duyệt (10 điểm) | 23/12/2026 | [ADR-027](../../../docs/DECISIONS.md#adr-027) |
| Cho phép đóng S002 khi W5–W7 xử lý xong, hồi quy PASS, T01–T03 PASS, không lỗi nghiệp vụ nghiêm trọng, tài liệu và bằng chứng đủ, ngoại lệ ghi rõ | 23/12/2026 | Thiết bị Android/iPhone thật, iOS native, Xcode, Safari iPhone, TalkBack/VoiceOver máy thật, nhiệt/pin/hiệu năng: `DEFERRED BY OWNER / NOT RUN` |

Mốc thời gian: duyệt UI 23/12/2026 · xác nhận Back trình duyệt 23/12/2026 · hoàn tất kỹ thuật 23/12/2026 (các lượt dưới đây) · đóng SPEC 23/12/2026.

### S002-T01/T02/T03 (chạy lại lượt này)

| ID | Kết quả | Bằng chứng lượt này |
|---|---|---|
| S002-T01 | PASS (emulator) | Flow test: hai clip → "Videos ready" với thumbnail và thời lượng ([log](logs/prompt11-android-flow.txt)); APK release với picker hệ thống đi tới Confirm ([log](logs/prompt11-android-release-back.txt)) |
| S002-T02 | PASS | Các đường từ chối trong flow test; probe native trên emulator 22/22 (file giả, hỏng, quá giới hạn); unit test trong `flutter test` |
| S002-T03 | PASS | Consent và "đủ toàn thân" trong flow test và unit/widget test |

Hồi quy các đợt Prompt 06–11: toàn bộ `flutter test`, ba integration test Android, bộ trình duyệt (cả history, flows, tabs, sizes, video) và kiểm tra APK release đều chạy lại, không ca nào đổi kết quả so với Prompt 10.

### W5, W6, W7

| ID | Vấn đề | Nguyên nhân gốc | Sửa | Trước | Sau |
|---|---|---|---|---|---|
| W5 | Bộ ca Back/Forward/tải lại có thể báo thành công dù có ca FAIL hoặc thiếu ca | Ca hỏng chỉ thành một dòng FAIL trong bảng; cuối hàm chỉ ném khi trang có lỗi; không đối chiếu ma trận. CASE06b/11 đếm nút `Replace` (bước 3 không có) nên không kiểm clip còn hay không | 18 ca bắt buộc, mỗi ca đúng một dòng PASS; FAIL, thiếu, trùng, lạ, không ca nào chạy hoặc lỗi trang đều làm cả lượt hỏng (vẫn chạy tiếp sau ca đầu hỏng, giữ expected/actual/mã ca, đếm tổng); đếm đúng theo từng bước, kiểm hai tóm tắt clip "12.0 s"/"15.0 s"; runner `prompt09_run.py` thoát 0 PASS / 1 FAIL / 2 BLOCKED | Chèn một khẳng định sai: runner cũ thoát **0** dù 17 PASS, 1 FAIL | Cùng lỗi chèn: thoát **1**; lượt chính thức [18/18, thoát 0](logs/prompt11-browser-history.txt) |
| W6 | Kiểm tra release có thể đạt khi APK có `INTERNET` hoặc không đọc được quyền | Quyền chỉ được ghi vào log; mã thoát chỉ xét kết quả Back | Quyền là một cổng riêng: đọc manifest bằng aapt2, đúng package, có `INTERNET` → FAIL, không đọc được → BLOCKED; nhóm `inet` lúc chạy → FAIL nếu có, LIMITED nếu không đọc được; thoát 0 PASS / 1 FAIL / 2 BLOCKED / 3 LIMITED; in riêng Navigation, Manifest, Runtime, Overall; thêm JSON quyền | Lỗ hổng thấy khi đọc mã | Overall PASS; [JSON](logs/prompt11-release-permissions.json): không `INTERNET`, không thuộc nhóm 3003 |
| W7 | Script ghi vào thư mục cố định rồi xóa cả thư mục | `mkdir -p /sdcard/Movies/arty_synthetic`, đẩy đè, rồi `rm -rf` thư mục và file dump cố định | Mỗi lượt một thư mục ngẫu nhiên dưới `/sdcard/Movies/arty_e2e`, không ghi đè, chỉ xóa đúng file đã tạo, thư mục chỉ khi rỗng và do mình tạo; lỗi dọn không che lỗi gốc; app đã cài sẵn → BLOCKED trừ `--replace-installed`; chỉ chạy trên emulator đã xác minh | Lỗ hổng thấy khi đọc mã | [Chạy khi trên máy có file lạ](logs/prompt11-android-release-sentinel.txt): mọi file không do lượt đó tạo còn nguyên byte |

Test hồi quy trong `tests/harness/` (chạy trong CI job `frontend`): 13 ca Node cho luật kết luận và cả phần history với trang giả (ca đầu hỏng vẫn báo đủ 18 dòng FAIL), 12 ca Python cho runner, 34 ca cho script release bằng ADB giả (18 ca ma trận quyền, 16 ca sở hữu file). Lệnh: `node --test tests/harness/*.test.mjs` và `python -m unittest discover -s tests/harness -p "test_*.py"`.

### D5 · Home sau "Compare with Idol" lúc emulator vừa khởi động

**NOT REPRODUCED.** Lượt release ngay sau khởi động lạnh 18/18; probe ba vòng đủ các đường đi 33/33; logcat không có crash, ANR hay lỗi Flutter của app. Có một ANR của `com.google.android.as` (không phải ARTY) lúc CPU bị ép cao ngay sau boot. [Chi tiết](logs/prompt11-d5-navigation.txt). Không sửa app.

### Kiểm tra đã chạy

| Lệnh | Môi trường | Kết quả |
|---|---|---|
| `flutter pub get --enforce-lockfile` | host | PASS; lockfile không đổi |
| `dart format --output=none --set-exit-if-changed lib test integration_test tool test_driver` | host | PASS |
| `flutter analyze` | host | PASS |
| `flutter test` | host | **1257 PASS + 1 SKIP** (SKIP: test symlink cần quyền Windows; CI Linux chạy) |
| `dart run tool/verify_runtime_validation.dart` | host | PASS |
| `flutter build web --debug` và `--release`; `scripts/check_release_build.py` | host | PASS; `ALL CHECKS PASSED` |
| `node --test tests/harness/*.test.mjs`; `python -m unittest discover -s tests/harness` | host | 13/13 và 46/46 PASS |
| `tests/e2e/prompt09_run.py --parts history --evidence prompt-11` | Chromium, release | 18/18 PASS, thoát 0 |
| `tests/e2e/prompt09_run.py --parts flows,tabs_release,tabs_debug,sizes,video` | Chromium | 43 / 23 / 22 / 28 kiểm tra PASS, video 11 ảnh; thoát 0 |
| `flutter build apk --release --target-platform android-x64` | host | PASS (19,7 MiB) |
| `tests/e2e/s002_android_release.py --evidence prompt-11` | emulator, APK release | Overall PASS: Navigation 18/18, Manifest PASS, Runtime PASS, Cleanup PASS |
| Cùng script khi máy có sẵn file lạ | emulator | PASS; file lạ không đổi |
| Chạy lại đúng bản script được commit (sau khi sửa lint/định dạng, không đổi hành vi), khởi động lạnh | emulator, APK release | Overall PASS, Navigation 18/18, Manifest PASS, Cleanup PASS |
| Probe D5 | emulator, APK release | 33/33 |
| `flutter drive … video_input_flow_test.dart` | emulator, debug | 13/13 PASS ([log](logs/prompt11-android-flow.txt), [số đo](logs/prompt11-android-flow-metrics.json): 12 lần thay, RSS +14 MB trong ngân sách 80 MB, 0 lượt kết nối mạng) |
| `flutter test integration_test/android_probe_test.dart` | emulator | 22/22 PASS ([log](logs/prompt11-android-probe-cancel.txt)) |
| `flutter test integration_test/android_cancel_test.dart` | emulator | 8/8 PASS (cùng log) |
| `scripts/check_docs_consistency.py` | host | 22/22 PASS |
| Backend pytest trên máy này | — | **NOT RUN** ở phần S002 (mã backend không đổi; CI Linux chạy) |

### Ảnh

[ui/prompt-11/](ui/prompt-11/): `browser-history/` 10 ảnh từ lượt chính thức, `android/` ảnh chụp trong lượt APK release. Giao diện không đổi so với Prompt 10 nên không lưu thêm bộ regression. Video trong ảnh là fixture tổng hợp.

### Dọn đĩa

| Thời điểm | Ổ C trống | Ổ D trống |
|---|---|---|
| Đầu phiên Prompt 11 | 40,2 GB | 75,4 GB |
| Sau build web và test | 36,6 GB | 75,2 GB |
| Thấp nhất đo được (sau APK release, emulator, integration test) | 30,9 GB | 74,0 GB |
| Sau `cleanup_disk.ps1` | 36,6 GB | 74,0 GB |

Đã chạy `-ReportOnly` rồi `cleanup_disk.ps1`: xóa snapshot emulator 4,0 GB và cache Gradle 9.5.0 1,6 GB; hai file `arty_preview_8081.log*` không xóa được vì tiến trình có từ trước đang giữ. `docker_data.vhdx` 21,7 GB, không nén (phần này không build image, ổ C trên 30 GB). Đã dừng emulator và daemon Gradle/Kotlin do phần này khởi động. `arty-db-1` healthy, `pg_isready` nhận kết nối; `arty_db-data`, `arty_redis-data` còn. Không dùng `down -v` hay `system prune --volumes`.

### Giới hạn và việc còn mở

- Không còn mục chờ Owner của S002.
- `DEFERRED BY OWNER / NOT RUN` (vẫn bắt buộc trước phát hành): điện thoại Android và iPhone thật, iOS native và Xcode, Safari iPhone, TalkBack/VoiceOver trên máy thật, nhiệt, pin, hiệu năng máy thật.
- Ảnh mẫu `assets/home/shooting.jpg` có hình giống logo swoosh, nên thay trước khi dùng công khai (từ Prompt 09).
- Giới hạn đo mạng của Prompt 10 vẫn đúng: lưu lượng native không được ghi; bằng chứng cho phần native là quyền của APK release.
- Firefox và Safari desktop chưa chạy.

<a name="prompt-11-files"></a>
### Từng file và mục đích (Prompt 11, phần S002)

| File | Loại | Mục đích |
|---|---|---|
| `tests/e2e/prompt09_capture.js` | Sửa | W5: ma trận bắt buộc và kết luận; locator theo bước; CASE02/06b/11/03b chặt hơn |
| `tests/e2e/prompt09_capture.py` | Sửa | Hàm `write_scripts` dùng chung với runner |
| `tests/e2e/prompt09_run.py` | Thêm | Runner có mã thoát; tự mở và đóng server của mình |
| `tests/e2e/s002_android_release.py` | Sửa | W6 cổng quyền, W7 dọn theo sở hữu |
| `tests/harness/history_runner.test.mjs`, `test_prompt09_run.py`, `test_s002_android_release.py` | Thêm | Test chống báo thành công giả |
| `.github/workflows/ci.yml` | Sửa | Job `frontend` chạy `tests/harness/` |
| `frontend/README.md` | Sửa | Lệnh chạy bộ trình duyệt, script release, test harness |
| `frontend/android/.gitignore` | Sửa | Bỏ qua `.kotlin/` do Gradle sinh |
| `docs/DECISIONS.md` | Sửa | Thêm ADR-027 (Back trình duyệt) |
| `docs/specs/SPEC-002-VIDEO-INPUT.md` | Sửa | Điều hướng: Owner đã duyệt |
| `docs/STATUS.md` | Sửa | Phần đầu, tiến độ, dòng S002, dòng bàn giao |
| `tests/evidence/SPEC-002/README.md`, `logs/prompt11-*`, `ui/prompt-11/` | Sửa / Thêm | Báo cáo, log, ảnh |

Bàn giao: [dòng Prompt 11 trong STATUS](../../../docs/STATUS.md#claude-prompt11-s002-20261223).
