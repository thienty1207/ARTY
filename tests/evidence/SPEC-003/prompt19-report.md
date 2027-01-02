# Prompt 19 — sửa cho đúng, đo độ chính xác, tăng tốc

Từ 01/01/2027 đến 02/01/2027 · SPEC-003 vẫn `IN_PROGRESS` · giao diện **PENDING OWNER REVIEW** · điện thoại thật **NOT RUN / DEFERRED BY OWNER**.

## Kết luận

- **Đúng hơn:** ARTY không còn tin chân thuận người dùng khai, mà nhìn chuyển động để biết chân nào sút. Đánh dấu nhầm vào chỗ không có cú sút: từ 88 % vẫn ra "cú sút" xuống 8–10 %. Bảy lỗi W36–W42 đã sửa và QA đã kiểm lại.
- **Góc gối và hông chưa đạt** mức 5° và 10°. Phép tính gần như không sai; sai nằm ở mô hình đặt điểm khớp, góc quay, và lúc người dùng đánh dấu. Đánh dấu lệch một khung hình đã đổi góc gối chân sút hàng chục độ. App nay nói điều đó.
- **Chờ kết quả hai video ít hơn 12 tới 28 %** trên máy ảo, nhờ vẽ lại màn hình đang đo ít hơn. **Bước đo thì chưa nhanh hơn:** clip 60 giây vẫn mất 123 giây, mục tiêu 90 chưa đạt. Riêng mô hình đã cần 87 giây trên máy ảo này.
- **Rust: KEEP CURRENT STACK.** Phần mã thay được chỉ chiếm 3,7 % thời gian.
- **SPEC-003 chưa đóng được:** thiếu số đo trên video người thật có đối chứng, trên điện thoại thật, và duyệt giao diện.

## Owner quyết định ngày 01/01/2027

| Việc | Quyết định |
|---|---|
| Cách làm | Làm 19A đến 19H theo thứ tự, không hỏi lại giữa các phase; gặp trở ngại thì ghi `BLOCKED` cho đúng phần đó và làm tiếp phần độc lập |
| Thứ tự ưu tiên | đúng, riêng tư, AI đáng tin, trải nghiệm, tốc độ, dễ bảo trì, sẵn sàng cho iOS, chi phí |
| Tiêu chí | không đổi tiêu chí để được PASS, không giấu giới hạn, không kéo dài nghiên cứu khi đã rõ giới hạn |
| Rust | chỉ nghiên cứu và đo; không viết mã, không tạo project, không FFI hay PyO3 |
| Dữ liệu công khai | ghi giấy phép và căn cứ đồng ý **trước** khi tải; chỉ số gộp từ 5 người; không video mạng xã hội, không trẻ em, không tạo tài khoản thay Owner |
| Điện thoại thật, iPhone | `NOT RUN / DEFERRED BY OWNER`; emulator không thay được thiết bị |
| iOS | tài liệu chuẩn bị và phần trừu tượng cần thiết; không viết engine iOS |
| Git, CI | commit, push `origin/main` không force, theo CI của đúng commit |

**Không làm:** SPEC-004, 005, theo bóng, ReID, nhận dạng khuôn mặt, đổi mô hình mặc định, xử lý video trên máy chủ, phát hành, chi phí, học mô hình mới, đổi trang chủ hay thanh điều hướng. Owner duyệt giao diện, chấp nhận ADR và đánh dấu `DONE`.

## Mục tiêu và kết quả

| Số đo | Mức | Kết quả | |
|---|---:|---:|---|
| Góc trên dữ liệu tổng hợp | ≤ 0,1° | 0,002° | PASS |
| Python so với Dart | ≤ 0,1° | 146 ca chung khớp; QA thử thêm 1.575 ca ngẫu nhiên: 0 khác biệt | PASS |
| Gối, MAE / P95 (chạy, dựng hình) | ≤ 5° / ≤ 10° | 11,0° / 28,3° | **FAIL** |
| Hông, MAE / P95 (chạy, dựng hình) | ≤ 5° / ≤ 10° | 5,7° / 15,6° | **FAIL** |
| Số được giữ lại mà sai quá 10° | ≤ 2 % | gối 35,4 %, hông 13,3 % | **FAIL** |
| Nhận nhầm người (426 lượt clip ghép) | 0 | 0 | PASS |
| Clip 60 s, bước đo, emulator | ≤ 90 s | 122,6 s | **FAIL** |

Không mức nào bị đổi. Không đạt bằng cách từ chối gần hết: còn đo được 83–87 % số góc.

## Từng phase

| Phase | Trạng thái | Bằng chứng |
|---|---|---|
| 19A W36–W39 và W40–W42 | xong, QA đã kiểm lại | bảng dưới |
| 19B Cú sút hay động tác khác | quy tắc K3 đã chọn; 4 mức **FAIL** trên 6 người để riêng | [prompt19-kicks](phases/prompt19-kicks.md) |
| 19C Độ chính xác góc | đo riêng từng nguồn sai; chưa đạt; không có bộ dữ liệu người thật đủ điều kiện | [prompt19-accuracy](accuracy/prompt19-accuracy.md) |
| 19D Tốc độ | năm cách thử: một đạt và đã vào app (S5), bốn không đạt; mục tiêu 60 s **FAIL** | [prompt19-speed](benchmarks/prompt19-speed.md) |
| 19E Sẵn sàng cho iOS | phần Dart dùng lại được nguyên vẹn; sửa một chỗ báo lỗi sai (W44); tài liệu iOS | [prompt19-ios-readiness](prompt19-ios-readiness.md) |
| 19F Đo và thử độc lập | emulator: 8/8 luồng, native 42/42; benchmark 3 lượt; hai video đo thẳng trong app | [prompt19-speed](benchmarks/prompt19-speed.md) |
| 19G Rust | **KEEP CURRENT STACK** | [prompt19-rust](benchmarks/prompt19-rust.md) |
| 19H Kiểm cuối | xem mục Kiểm thử | trang này |

## 19A — Lỗi về tính đúng

| Mã | Mức | Lỗi | Nguyên nhân gốc | Sửa | Kiểm | Trạng thái |
|---|---|---|---|---|---|---|
| W36 | HIGH | Khai khác chân thuận thì mọi cú sút bị từ chối, hoặc chân trụ bị gọi là chân sút | engine tin chân người dùng khai thay vì nhìn chuyển động | chân sút lấy từ chuyển động quanh mốc; chân khai chỉ được ghi lại ([ADR-034](../../../docs/DECISIONS.md#adr-034)) `ac0ecee`, `c4be419`, `8c692da` | 106 ca dùng chung cho Python và Dart | FIXED AND VERIFIED |
| W37 | HIGH | Đánh dấu vào chỗ không có cú sút vẫn có giai đoạn cú sút, tới 73–88 % | mốc được nhận mà không hỏi chuyển động | mốc phải được chuyển động ủng hộ, nếu không thì nêu lý do | [trang cú sút](phases/prompt19-kicks.md): 88 % → 8,3 % / 9,7 % | FIXED; bốn mức của 19B vẫn FAIL |
| W38 | MEDIUM | Hai mức so sánh rơi khỏi báo cáo mà không ai thấy | danh sách mức không cố định | mọi mức nằm trong một danh sách; thiếu một mức là không có kết quả đạt `02a5ef4` | test của chương trình chấm | FIXED AND VERIFIED |
| W39 | MEDIUM | Con số 367/426 đo bằng bản 7 mà app dùng bản 3 | phép đo không ghi phiên bản nó chạy | chạy lại 450 lượt bằng đúng bản 3: 367/426, 0 lần nhầm người ([trang](subject/prompt19-w39.md)) | phép đo nay ghi và kiểm phiên bản | FIXED AND VERIFIED |
| W40 | HIGH | Mắt cá chân sút mất dấu ở những hình cuối thì chân trụ bị gọi là chân sút (QA tìm) | tới 200 ms không thấy vẫn được tính là "đã thấy" | quãng đường lúc mất dấu cho biết tốc độ tối thiểu; mất lâu hơn thì từ chối `c7ed622` | 29 → 0 lần nhầm trên 31.896 lượt thử | FIXED AND VERIFIED |
| W41 | MEDIUM | Mắt cá chưa từng thấy vẫn được coi là bằng chứng ở clip dưới 0,2 s (QA tìm) | như trên | như trên | test riêng | FIXED AND VERIFIED |
| W42 | LOW | Dart nhận tài liệu có giai đoạn mà không có chân sút (QA tìm) | thiếu một phép kiểm | `phase_inconsistent` `c7ed622` | test riêng | FIXED AND VERIFIED |

### Tìm thấy trong các phase sau

| Mã | Mức | Lỗi | Xử lý | Trạng thái |
|---|---|---|---|---|
| W43 | LOW | Cắt clip sớm hơn vài khung thì một số gần ngưỡng có thể chuyển từ "hiện" sang "ẩn". Con số không đổi; cùng một clip luôn cho cùng câu trả lời | đã thử phép kiểm đủ mọi cách bắt đầu: hết lỗi nhưng ẩn thêm 119/714 số, đa số là số đúng ([số đo](reliability/prompt19-nudge.json)) | OPEN, giới hạn đã ghi trong mã |
| W44 | MEDIUM | App dựng thiếu phần native thì báo "Video này chưa dùng được", tức đổ lỗi cho video | mã riêng `engine_missing`, báo là lỗi của ARTY | FIXED AND VERIFIED |
| W45 | LOW | Chân kia bước nhanh gần bằng cú sút và mắt cá chân sút mất dấu dưới 0,1 giây: có thể gọi tên chân bước (QA tìm) | hai cách sửa đều không hết lỗi; 0 lần trong khoảng 18.900 lượt với bước chân thường | OPEN, có phép thử `xfail` chặt |
| W46 | LOW | Câu "10° đến 40°" không đúng với góc quay từ trước (QA tìm) | đổi thành "vài chục độ" | FIXED, chữ chờ Owner duyệt |
| W47 | LOW | Dấu đặt nhầm vào bước chạy đà chân duỗi thẳng vẫn được coi là cú sút (QA tìm) | thuộc 8–10 % nhầm đã báo ở 19B; ba quy tắc được phép thử đã dùng hết | OPEN, giới hạn |
| W48 | LOW | Phần native treo lúc đóng thì câu trả lời đã đo xong bị giữ lại mãi (QA tìm, có từ Prompt 18) | chờ tối đa 5 giây | FIXED AND VERIFIED |
| S1 | LOW | Tài liệu có thể ghi sai phiên bản cách chia giai đoạn (Security) | từ chối khi đọc | FIXED AND VERIFIED |
| S2 | LOW | Công cụ đọc tài liệu không giới hạn kích thước (Security, có từ trước) | chỉ chạy trên máy, không API nào đọc tài liệu này; **bắt buộc thêm giới hạn trước khi mở API** | OPEN, điều kiện của API |
| S3, S4 | LOW | Một câu nói về nhóm chỉ có một người (nhân vật dựng hình); danh sách riêng tư cho iOS thiếu mục (Security) | sửa chữ | FIXED |

## Độ chính xác: Prompt 18 so với Prompt 19

Cách tính góc trong app không đổi, nên số của mô hình không đổi. Phần đổi là cú sút.

| Số đo | Đo trên | Prompt 18 | Prompt 19 | Mức |
|---|---|---:|---:|---:|
| Gối MAE / P95, chạy | 11 nhân vật dựng hình | 11,0° / 28,3° | 11,0° / 28,3° | 5° / 10° |
| Hông MAE / P95, chạy | như trên | 5,7° / 15,6° | 5,7° / 15,6° | 5° / 10° |
| Gối sai hơn 10° | như trên | 35,4 % | 35,4 % | 2 % |
| Góc còn đo được | như trên | 83–87 % | 83–87 % | |
| Động tác khác bị coi là cú sút, xấu nhất | 11 người thật, chỉ vị trí marker | 88 % | 8,3 % / 9,7 % (hai nhóm) | 10 % |
| Cú sút thật bị từ chối vì khai khác chân | như trên | 100 % | như khi khai đúng (0–17 %) | |
| Gọi nhầm chân sút | như trên | có | 0 | 0 |
| Cú sút thật bị từ chối, khai đúng chân | như trên | 0–17 % | 0–17 % | |
| Nhận nhầm người | 426 lượt clip ghép có giấy phép | 0 (bản 7) | 0 (bản 3, đúng bản trong app) | 0 |
| Đúng người được nhận | như trên | 367/426 | 367/426 | |
| Góc trên video người thật có đối chứng | | NOT RUN | NOT RUN | |
| Trên điện thoại thật | | NOT RUN | NOT RUN | |

## Tốc độ

| | 5 s | 10 s | 30 s | 60 s |
|---|---:|---:|---:|---:|
| Một video, bước đo: Prompt 18 | 10,8 s | 20,0 s | 59,2 s | 121,3 s |
| Một video, bước đo: bản cuối | 11,2 s | 21,1 s | 61,7 s | 122,6 s |
| Hai video cùng độ dài, chờ tới kết quả: trước S5 | 29,8 s | 64,5 s | 219 s | 457 s* |
| Hai video cùng độ dài, chờ tới kết quả: bản cuối | 26,1 s | 51,0 s | 158 s | 348 s* |

Dấu * là một lượt, các ô khác là trung vị 3 lượt. Chờ hai video lâu hơn hai lần bước đo, vì máy ảo vẽ màn hình bằng chính bộ xử lý đang đo.

Chi tiết từng khâu, bộ nhớ, thời gian hủy, cặp clip khác độ dài và năm cách đã thử: [prompt19-speed](benchmarks/prompt19-speed.md).

## Nền tảng

| Nền tảng | Mã | Dựng | Chạy | Còn lại |
|---|---|---|---|---|
| Flutter Web | giao diện, không đo video | PASS | bản xem thử | không có kế hoạch đo trên web |
| Android Emulator | đủ, sau hai cờ tắt sẵn | PASS | 8/8 luồng, native 42/42 | |
| Android ARM64 | cùng mã | PASS (bản phát hành có ARM64) | NOT RUN | cần một điện thoại |
| Điện thoại Android | cùng mã | | NOT RUN / DEFERRED BY OWNER | tốc độ, nhiệt, pin, GPU |
| iOS native | chưa viết | NOT RUN (không có Mac) | NOT RUN | viết bằng Swift theo hợp đồng đã có |
| iPhone | | NOT RUN | NOT RUN / DEFERRED BY OWNER | như trên |

## SPEC-003 đang ở đâu

| Mặt | Trạng thái |
|---|---|
| Mã theo SPEC | xong cho Android, sau cờ tắt sẵn |
| Kiểm thử kỹ thuật (S003-T01, T02, T03) | PASS: phép tính ≤ 0,1°; mất điểm khớp không làm app văng, khoảng trống là `null`; VFR và xoay đúng chiều, thiếu bằng chứng là "chưa rõ" |
| Độ chính xác | **chưa đạt** |
| Thiết bị thật | **NOT RUN** |
| Giao diện | **PENDING OWNER REVIEW** |
| Sẵn sàng phát hành, `DONE` | không |

## Kiểm thử cuối (02/01/2027)

Mã cuối của app và engine: `a7ed09e`. Commit `e1a4328` sửa hai file test, các commit sau chỉ có tài liệu.

| Bộ | Kết quả | Prompt 18 |
|---|---|---|
| Backend, Linux như CI | 6.223 đạt, 112 bỏ qua, 4 lỗi đã biết | 5.696 đạt, 112 bỏ qua, 5 lỗi đã biết |
| Backend, Windows, không NumPy | 4.063 đạt, 241 bỏ qua | 3.953 đạt, 231 bỏ qua |
| Backend, Windows, có NumPy và MediaPipe | 6.311 đạt, 4 bỏ qua, 4 lỗi đã biết | 5.784 đạt, 4 bỏ qua |
| Ruff, định dạng, Pyright | đạt | đạt |
| Flutter, kể cả so khớp với Python và hash câu trả lời | 2.364 đạt, 1 bỏ qua | 2.283 đạt, 1 bỏ qua |
| `flutter analyze`, `dart format` | đạt | đạt |
| Trọn luồng trên emulator, mô hình thật | 8/8; mọi phiên native đều đóng | 8/8 |
| Test native Android | 42/42 | 42/42 |
| Harness Python, Node | 304 · 70 | 303 · 70 |
| Bản web phát hành, ba APK | đạt; APK phát hành không có phần đo, không có quyền mạng | đạt |
| Tính nhất quán tài liệu | 22/22 | 22/22 |
| CI GitHub, `81014ed` | [3/3 job đạt](https://github.com/thienty1207/ARTY/actions/runs/53226613846) | đạt |

Không bộ nào giảm số test. **Lỗi đã biết từ 5 xuống 4:** hai lỗi cũ ở cách đoán khi không có mốc (nhóm C) nay đạt, vì ARTY không còn theo chân đã khai; thêm một lỗi mới là W45. Ba lỗi còn lại có từ trước: hai ở cách đoán khi không có mốc (mặc định tắt), một ở góc gập gối nông quay từ 60°. Cả bốn là `xfail` chặt: tự hết lỗi thì test sẽ báo.

Lượt Linux đầu tiên có 6 test đỏ: hai file test mới tìm hợp đồng và tiêu chí ở chỗ container không có. Đã sửa test để dùng đường dẫn chung, mã sản phẩm không đổi, rồi chạy lại cả bộ.

**Kiểm độc lập.** QA không tham gia viết mã: tái hiện W36, W37; tấn công phần sửa; thử 1.575 ca ngẫu nhiên giữa Python và Dart (0 khác biệt) và 1.944 tài liệu hỏng (0 khác biệt); tìm ra W43–W48. Security: không có lỗi nghiêm trọng, cao hay trung bình; bốn mục thấp S1–S4 ở bảng trên.

**Không chạy:** điện thoại Android và iPhone thật (Owner hoãn), GPU điện thoại, dựng iOS (không có Mac), trình đọc màn hình, góc trên video người thật có đối chứng.

## Việc còn chặn

| Loại | Việc | Ảnh hưởng | Ưu tiên | Cách ngắn nhất |
|---|---|---|---|---|
| Độ chính xác | Gối, hông lệch quá mức | chưa được nhận xét động tác | 1 | thử mô hình pose khác, hoặc xin dữ liệu có đối chứng để học cách sửa |
| Dữ liệu | Không bộ dữ liệu người thật nào đủ điều kiện | không biết sai số trên người thật | 1 | Owner ký điều khoản của BioCV ([đánh giá](accuracy/prompt19-accuracy.md)) |
| Phần cứng | Chưa có điện thoại | không biết tốc độ, nhiệt, GPU thật | 1 | một máy Android 13 trở lên, khoảng một giờ |
| Owner duyệt | Giao diện và chữ; ADR-034 | chưa đóng được SPEC | 2 | xem [ảnh](ui/prompt19-person-screens.md), trả lời "duyệt" hoặc chỗ cần sửa |
| Phần mềm | W43, W45, W47 | hiếm khi sai hoặc thiếu một số | 3 | cần hình cú sút thật để sửa chắc |
| Bên ngoài | Không có Mac | chưa viết, chưa dựng iOS | 3 | máy Mac hoặc dịch vụ dựng, Owner quyết |
| Phần mềm | S2: giới hạn kích thước tài liệu | chỉ khi có API đọc tài liệu | 3 | làm cùng API |

## Chi phí của đội agent

6,57 triệu token mới, 711 lượt gọi, 15 lần nén (Prompt 18: 7,91 triệu, 21 lần nén). Phiên chính 2,62 triệu; AI & CV sáu gói 2,39; QA bốn gói 1,19; Mobile 0,17; Security 0,21. Phiên chính có cả phần làm mod Claude Code mà Owner giao xen giữa.

## Dọn dẹp

Ổ C: 102,8 GB trống trước Prompt 19, 91 GB lúc nặng nhất, 103,0 GB sau khi dọn. Ổ D: 72,8 → 71,1 GB. Đã chạy `scripts\cleanup_disk.ps1 -ReportOnly`, rồi `-ProjectBuild` (ảnh chụp emulator 4 GB, cache Gradle 2 GB, `frontend/build` 3,2 GB).

Đã xóa dữ liệu nghiên cứu của đợt này: ba bộ trong `D:\arty-research` và mọi thứ trong `C:\arty-p19`. Hai thư mục rỗng còn lại, vì hàng rào của Claude Code không cho xóa thư mục ngay dưới gốc ổ đĩa. Volume `arty_db-data`, `arty_redis-data` và stash của Owner còn nguyên. Nén `docker_data.vhdx` (23 GB): không làm, cần Owner đồng ý và có mặt (AGENTS §8).
