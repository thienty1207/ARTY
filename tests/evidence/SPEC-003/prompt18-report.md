# Prompt 18 — hoàn thiện SPEC-003

Bắt đầu 31/12/2026. SPEC-003 `IN_PROGRESS`. Trang này giữ quyết định của Owner, mục tiêu và tiến độ, để phiên sau làm tiếp mà không cần dán lại prompt.

## Owner quyết định ngày 31/12/2026

| Việc | Quyết định |
|---|---|
| Cách làm | Đội agent tự làm hết 18A đến 18E, không hỏi lại giữa các phase; gặp trở ngại thì làm phần độc lập và ghi `BLOCKED` cho đúng phần đó |
| Lịch sử Git | Được dựng lại các commit **chưa push** để bỏ dữ liệu theo từng người; không force push, không đổi lịch sử đã công bố, không xóa tham chiếu còn cần để phục hồi |
| Dữ liệu nghiên cứu | Được tự tìm, tải, xử lý bộ dữ liệu công khai khi có bằng chứng về giấy phép **và** căn cứ về người tham gia. Thiếu bằng chứng thì loại khỏi nghiệm thu. Không tạo tài khoản hay nhận điều khoản thay Owner |
| Giao diện, ADR-031 phần (c) | Đồng ý hướng của năm màn hình; được nối vào app sau **cờ tắt sẵn**, trong phạm vi bản thử của SPEC-003. Duyệt giao diện cuối vẫn là của Owner |
| Thiết bị thật | Được dùng máy đã nối và cho phép; không tải mã, APK hay video lên dịch vụ đám mây. Không có máy thì chuẩn bị sẵn quy trình và chạy emulator |
| Độ tin cậy, ADR-030 | Được hiệu chỉnh và dùng ngưỡng cho bản thử nội bộ; không gọi đó là ngưỡng đã được HLV duyệt; không chấm điểm |
| Git, CI | Được commit, push lên `origin/main` và sửa CI sau khi lịch sử được xác nhận sạch |

**Không làm:** SPEC-004, 005, 006, 027, 028; Rust; model mới, ReID, nhận dạng khuôn mặt, theo bóng; xử lý video trên máy chủ; đổi trang chủ hay thanh điều hướng; chi phí, phát hành; hai file PDF của Codex ngoài repo.

**`DONE` chỉ khi** mọi điều kiện ở [bảng nghiệm thu](#nghiệm-thu) đạt, gồm cả phần duyệt của Owner. Không đóng bằng ngoại lệ.

## Mục tiêu kỹ thuật

Mức nghiên cứu của Prompt 18, không phải chuẩn thể thao hay y tế. Đo trên dữ liệu có đáp án phù hợp, không đạt bằng cách từ chối gần hết.

| Số đo | Mức |
|---|---:|
| Sai số tính góc trên dữ liệu tổng hợp | ≤ 0,1° |
| Python so với Dart | ≤ 0,1° |
| Góc khớp, sai số trung bình (MAE) | ≤ 5° |
| Góc khớp, P95 | ≤ 10° |
| Số được giữ lại mà sai quá 10° | ≤ 2 % |

Theo đúng người: không tăng số lần nhầm người để đổi lấy độ phủ; giảm số lần phải chọn lại; tiêu chí viết trước khi chạy.

## Nền

| | |
|---|---|
| Git lúc nhận việc | `main` ở `83f9144`, 36 commit chưa push; `origin/main` ở `dac1b9f` |
| Cây làm việc | không sạch: 4 file Codex sửa theo lệnh Owner ([bàn giao](../../../docs/STATUS.md#codex-claude-permissions-20261231)), giữ nguyên |
| Hook bảo vệ | chạy đúng: `ARTY guard` và `ARTY privacy` đều từ chối phép thử |
| Phiên chính | `claude-opus-5-6`, `xhigh` |
| Ổ đĩa | C 103,5 GB, D 74,2 GB trống |
| Thiếu | MCP PostgreSQL dev không kết nối được; Docker chưa bật |

## 18A — Lịch sử Git và dữ liệu

### Lịch sử chưa push

**Cách làm.** Dựng lại từng commit sau `origin/main` bằng index tạm, chỉ bỏ ba file kết quả của COMFI ở mọi commit: `accuracy/prompt17-accuracy.json`, `accuracy/prompt17-accuracy.md`, `accuracy/prompt17-follow.json`. Ở `accuracy/prompt17-walking-speed.json` bỏ ba trường giữ giá trị của **một** người (`highest_person`, `highest_person_p95`, `largest_window`); các số theo nhóm giữ nguyên. Không mở nội dung, không xuất patch. Tác giả, ngày và lời ghi giữ nguyên; commit nào bị bỏ file thì có thêm một dòng ghi chú.

| Kiểm tra | Kết quả |
|---|---|
| Số commit | 36 → 35: `b26355f` chỉ chứa hai file bị bỏ nên không còn |
| 9 commit đầu, tới `b340372` | giữ nguyên mã |
| Phiên bản cũ của bốn file còn tới được từ nhánh sạch | 0 trên 6 |
| Khác nhau giữa hai đầu nhánh | ba file bị bỏ và ba trường ở file tốc độ đi bộ; mã nguồn y hệt |
| Quét 232 phiên bản file sẽ công bố | không có khóa, token, mật khẩu, đường dẫn riêng, địa chỉ mail; không có JSON theo từng người hay từng video |

| Mã cũ | Mã mới | Mã cũ | Mã mới |
|---|---|---|---|
| `2508334` | `f2d3eb6` | `568338c` | `c6841b9` |
| `3844adc` | `9519a56` | `647de5f` | `a47d2e4` |
| `d454565` | `87ff0f4` | `89e04a1` | `179422a` |
| `7a29fbe` | `48f1713` | `f67e6e4` | `e1cb434` |
| `5410991` | `b96dd71` | `740d4b0` | `8f44ae8` |
| `8736145` | `c065ff3` | `e0e0125` | `cd455f3` |
| `c907d20` | `7f6d287` | `93cdfd4` | `616ed2b` |
| `29de43f` | `7b82a9a` | `0cc0f2b` | `4a79cd0` |
| `d730ed8` | `5fc282e` | `6b7b1e5` | `a7f5dfa` |
| `5bb7408` | `59496c6` | `b1232d7` | `10b4fd7` |
| `35539b3` | `a532d74` | `dd71201` | `f370274` |
| `32af422` | `f72fd2c` | `a01a4f1` | `4710212` |
| `b26355f` | bỏ | `83f9144` | `10e1ab0` |
| `91e5bd1` | `21f505c` |  |  |

**Kiểm độc lập (chỉ đọc).** QA dùng cách riêng trên bản dựng đầu (trước khi bỏ ba trường): không phiên bản nào của ba file nằm trong những gì sẽ push, từng cặp commit khớp tác giả, ngày và cây file, push là fast-forward. Security: được công bố sau khi sửa hai điểm, đều đã sửa: chặn ba file quay lại (đường dẫn nằm trong `.gitignore`) và bỏ giá trị của một người. Bản dựng cuối được chạy lại đủ các phép kiểm ở bảng trên.

**Còn trên máy này:** lịch sử cũ được giữ ở một tham chiếu ngoài `refs/heads` (`refs/arty-local/prompt17-original`), không lệnh push thường nào gửi đi. Xóa hẳn là việc của Owner. Không dùng `git push --mirror` và không tạo bundle mọi tham chiếu.

### Bộ dữ liệu công khai

| Bộ | Giấy phép | Căn cứ về người tham gia | Quyết định |
|---|---|---|---|
| COMFI ([Zenodo 18163808](https://zenodo.org/records/18163808)) | CC BY 4.0 | không tìm thấy; còn thấy mặt | **loại**, không tải lại, không làm bằng chứng |
| Máy chạy bộ ([Zenodo 19720803](https://zenodo.org/records/19720803)) | CC BY 4.0 | [bài báo](https://www.nature.com/articles/s41597-026-07862-4): phê duyệt đạo đức 2025A13, đồng ý bằng văn bản, gồm chia sẻ file ẩn danh | được dùng, chỉ vị trí điểm gắn |
| Cú sút bóng ([Zenodo 3732988](https://zenodo.org/records/3732988)) | CC BY 4.0 | bài báo: phê duyệt đạo đức VCWE-2019-070R1, mọi người tham gia đồng ý bằng văn bản; không nói tới việc chia sẻ dữ liệu | được dùng, chỉ vị trí điểm gắn |
| Synthlete ([Zenodo 25752537](https://zenodo.org/records/25752537)) | CC BY 4.0 | không có người thật: nhân vật dựng bằng máy | được dùng, cả video |

**Sai thứ tự một lần.** Với bộ cú sút, giấy phép và sự đồng ý được đọc trước khi tải, nhưng dòng trong [sources.json](accuracy/sources.json) chỉ được ghi sau khi tải xong và trước khi mở file. Quy tắc đòi ghi trước khi tải; bộ Synthlete làm đúng thứ tự.

Quy tắc chung ở [data-privacy](../../../docs/agents/data-privacy.md#bộ-dữ-liệu-nghiên-cứu-công-khai).

### Công cụ đo độ chính xác của Prompt 17 (`accuracy_*`)

QA kiểm độc lập bằng dữ liệu tự dựng, biết trước đáp án. **Đúng:** phép chiếu qua máy quay có méo ống kính (400 trường hợp ngẫu nhiên), góc trong ảnh và trong không gian, chỗ thiếu vẫn là thiếu. **Sai:**

| Mã | Lỗi | Trạng thái |
|---|---|---|
| A-1 | Thiếu 5 trên 6 người mà vẫn báo "đạt" | REPRODUCED — OPEN |
| A-2 | File chạm chỉ có 1 trên 40 video mà vẫn báo "đạt" | REPRODUCED — OPEN |
| A-3 | Một người cũng ra khoảng tin cậy và "đạt" | REPRODUCED — OPEN |
| A-4, A-5 | File "được đưa vào Git" và phần in ra màn hình còn số của nhóm dưới 5 người, và giá trị lớn nhất trên các người | REPRODUCED — OPEN |
| A-6 | Không có gì chặn dữ liệu lạ hay file theo từng người nằm trong repo | FIXED AND VERIFIED: `research_data.py` |
| A-7 | Mọi dữ liệu đưa vào đều được ghi nguồn là COMFI | không còn đường xảy ra: công cụ chỉ nhận bộ `comfi` |
| A-8…A-11 | Lỗi nhỏ: làm tròn đúng mức, chia cho 0, thiếu dữ liệu thành "chưa đánh giá" | REPRODUCED — OPEN |

COMFI đã bị loại nên các công cụ này **không chạy được nữa** (cổng từ chối) và không số nào của chúng là bằng chứng. Các lỗi còn mở vì vậy không ảnh hưởng tới kết quả nào; không sửa công cụ của một bộ dữ liệu đã bỏ. Công cụ mới của Prompt 18 không dùng lại phần kết luận và phần công bố của chúng.

**Cổng dữ liệu** (`backend/tests/support/research_data.py`): chỉ mở bộ đã đăng ký là được phép, dữ liệu theo từng người phải nằm ngoài mọi repo, số công bố cần ít nhất 5 người và không có giá trị lớn nhất hay nhỏ nhất.

## 18B — Độ chính xác

### Góc khớp: chưa đạt

Đo trên nhân vật dựng bằng máy (biết khớp thật), chấm một lần trên 26 nhân vật chưa dùng để chỉnh. [Trang đầy đủ](accuracy/prompt18-angles.md).

| Bản Full | MAE (≤ 5°) | P95 (≤ 10°) | Sai hơn 10° (≤ 2 %) | Còn giữ |
|---|---:|---:|---:|---:|
| Gối khi chạy, hiện nay | 11,0° | 28,3° | 35,4 % | |
| Gối khi chạy, sửa và lọc | 3,7° | 9,3° | 4,2 % | 54 % |
| Hông khi chạy, sửa và lọc | 4,4° | 12,2° | 7,1 % | 57 % |
| Nghiêng thân khi chạy, không sửa | 1,8° | 4,0° | 0,8 % | |

- **Nguyên nhân:** mô hình pose đặt điểm gối lệch lên phía đùi, càng gập càng lệch, và đặt điểm hông lệch ra trước. Đây là sai lệch của mô hình, không phải của phép tính góc.
- **Chưa đưa cách sửa vào engine.** Nó học từ nhân vật dựng bằng máy, chưa có gì cho thấy nó đúng với người thật, và bộ này không có cú đá nào.
- **P17-09 và 5 lỗi đã biết (xfail): EXPECTED LIMITATION.**

### Giai đoạn của cú sút

Engine `kick_leg_speed` phiên bản 2, ở cả Python và Dart. Đo trên marker quang học của 11 cầu thủ. [Trang đầy đủ](phases/prompt18-kicks.md).

- Có pha vung chân khi quay từ bên cạnh: 43 % → 86 % (30 hình/giây) và 8 % → 86 % (60 hình/giây), trên 6 người giữ lại. Sáu người này đã được xem ba lần, nên đây không còn là phép kiểm độc lập hoàn toàn.
- **Giá phải trả:** khi người dùng đánh dấu vào một đoạn không có cú sút, engine báo nhầm pha nhiều hơn, tới 73 %. App phải nói rõ điều này ở màn hình chọn thời điểm.
- **NOT EVALUATED:** thời điểm chạm bóng đo được, hình thật với mô hình pose thật, quay từ phía trước (vẫn thường không có pha vung chân).

## 18C — Theo đúng người

450 lượt clip ghép từ cảnh có giấy phép, trên máy tính. [Trang đầy đủ](subject/prompt18-clips.md).

> **Đính chính 01/01/2027 (W39).** Cột cuối được đo bằng bản 7. Chạy lại với đúng bản 3: vẫn 367/426 và 0 lần nhận nhầm. Xem [prompt19-w39.md](subject/prompt19-w39.md).

| Trên 426 lượt | Baseline | Bản 3 (được chọn) | Bản 3 và người dùng chọn lại |
|---|---:|---:|---:|
| Được nhận, đúng người | 96 | 322 | 367 |
| Được nhận, **nhầm người** | 92 | **0** | **0** |
| Đúng người mà bị từ chối | 56 | 84 | 46 |
| Số lần chọn lại mỗi clip | | | 0,32 |

- **Phiên bản 7 bị loại:** cho kết quả giống hệt phiên bản 3 ở cả 450 lượt mà chậm hơn khoảng 12 %.
- **P17-24: REPRODUCED — OPEN, đã nhẹ đi.** 10 trên 146 clip một người vẫn dừng không cần thiết. Ở 9 clip, mô hình pose báo thêm một thân người không có thật ở gần người được chọn. Lúc bắt đầu, app nay hỏi lại bằng khung người đã hiện: gỡ được 44 trên 48 lần từ chối oan, 0 lần bắt sang người khác trên 28 lượt thử hại ([số đo](subject/prompt18-box.md)). Đang theo mà gặp thân thừa thì vẫn dừng.
- **P14-22:** trên máy tính không còn ca nào nhận nhầm. Trong app, phần theo người chỉ có sau cờ tắt sẵn; điện thoại thật chưa chạy.
- Phần theo người viết bằng Dart cho kết quả bằng bản Python ở 51 ca, 3.223 lần gọi.

## 18D — Bản thử trong app

Hai video được đo ngay trên Android, sau **hai cờ tắt sẵn** ([ADR-033](../../../docs/DECISIONS.md#adr-033)). Bản phát hành không có đường vào, không có mô hình. Ảnh thật: [trang giao diện](ui/prompt18-person-screens.md#ảnh-chạy-thật-trên-android).

Tám ca trọn luồng trên emulator, mô hình thật, clip dựng hình, bản dựng từ `fbef802`. Mỗi ca kiểm luôn số phiên native mở và đóng bằng nhau.

| Ca | Kết quả | Kiểm điều gì |
|---|---|---|
| main | PASS | Chọn hai video, đồng ý, chọn người, chạm bóng, đo, kết quả |
| pause | PASS | Rời app khi đang đo: dừng, giữ lựa chọn, đo lại được |
| back | PASS | Quay lại giữa chừng rồi vào tiếp |
| cancel | PASS | Hủy, native đóng xong sau khoảng 1,3 s (bản debug) |
| unreadable | PASS | Một video hỏng: thay riêng nó, video kia còn |
| consent | PASS | Rút đồng ý: không còn lựa chọn, ảnh hay kết quả nào |
| far | PASS | Người ở xa: kết quả hoặc lời giải thích đúng |
| twice | PASS | Đo hai lần liền nhau |

**Lỗi thấy nhờ chạy thật, đều đã sửa:**

| Lỗi | Sửa |
|---|---|
| Thay video hay rút đồng ý mà kết quả cũ còn (QA P18-F1, Security S1) | `7ef13e2` |
| Clip một người dừng ngay khung đầu (P17-24) | `50b9027` |
| Mất người sớm mà vẫn giải mã hết clip: 40 s chờ vô ích | `f8359b9` |
| Khung người cắt mất đầu; ảnh video hiện ở danh sách ứng dụng gần đây | `7ef13e2` |
| App bị tắt ngang thì bản chép video còn lại | `fb31877` |

**Không đạt đủ ý của đề bài:** thay một video thì phải đồng ý và chọn người lại cho **cả hai**, vì SPEC-002 gắn sự đồng ý với đúng cặp video. Video còn lại không mất.

**iOS:** cờ không có tác dụng, chưa có phần native.

## 18E — Hiệu năng và sẵn sàng cho thiết bị

[Trang đầy đủ](benchmarks/prompt18-trial.md). Trên emulator, một giây video mất khoảng hai giây để đo.

| | |
|---|---|
| Clip 5 / 10 / 30 / 60 s | 10,8 / 20,0 / 59,2 / 121,3 s; mốc cơ bản 90 s cho clip 60 s: **không đạt** |
| Mỗi khung 66 ms | mô hình pose 73 %, giải mã 17 %, màu áo 7 %, Dart 3 % |
| Bộ nhớ | đỉnh 431 MB, đóng xong về khoảng 328 MB |
| Hủy | 38 đến 72 ms |
| Kênh gọi | khoảng 4 %, cận trên 7 % |
| **Rust** | **KEEP CURRENT STACK** |

**Điện thoại thật: BLOCKED**, không có máy nào nối vào. APK cho máy ARM64 dựng được và đạt kiểm tra. Điều kiện để cài: [data-privacy](../../../docs/agents/data-privacy.md#điện-thoại-dùng-bản-thử-của-spec-003).

### Kiểm độc lập

**Security, ba lượt chỉ đọc:** bàn giao được, **kèm điều kiện**. Không thấy đường nào để hình hay số đo rời điện thoại.

| Mã | Vấn đề | Trạng thái |
|---|---|---|
| S1 | Rút đồng ý hay thay video mà lựa chọn và kết quả còn | FIXED AND VERIFIED (`7ef13e2`) |
| S2 | Lời ở nút vào chưa nói app tìm điểm trên cơ thể | FIXED; Owner duyệt chữ |
| S3 | Bản debug đọc được qua USB và Wi-Fi | điều kiện cho [điện thoại thử](../../../docs/agents/data-privacy.md#điện-thoại-dùng-bản-thử-của-spec-003) |
| S4 | Hình video ở danh sách ứng dụng gần đây | FIXED AND VERIFIED từ Android 13 (ảnh `10`, `11`); bản cũ hơn chưa che |
| S5 | App bị tắt ngang thì bản chép video còn lại | được dọn ở lần mở phần video sau 10 phút |
| S6, S7 | Sao lưu của Android; thông báo bản quyền trong MediaPipe | trước khi phát hành |
| N1 | Tư thế của lần đo cuối còn trong bộ nhớ sau khi rời | FIXED AND VERIFIED |
| N4 | Rút đồng ý đúng lúc trang đang đóng thì đóng luôn phần video | FIXED AND VERIFIED |

**QA, hai lượt:** viết bài kiểm trọn luồng trên emulator (tìm ra P18-F1, đã sửa), rồi 31 test tấn công ba quy tắc mới: quên sạch khi mất đồng ý, hỏi lại đúng một lần cho mỗi lần chọn, báo mất người ngay. Mười ba lần cố tình phá mã đều bị test bắt.

## Đội agent và ổ đĩa

Tính bằng `scripts/agent_usage.py` từ đầu phiên, trước khi viết báo cáo cuối. Đơn vị: nghìn token.

| Agent | Số lượt gọi | Token mới | Đọc lại từ bộ đệm | Số lần nén |
|---|---:|---:|---:|---:|
| `arty-orchestrator` (Opus 5.6, xhigh) | 1 | 2.034 | 121.365 | 5 |
| AI & CV (Opus 5.6, high) | 8 | 2.929 | 30.240 | 10 |
| Mobile (Sonnet 5.6, high) | 8 | 1.698 | 28.858 | 4 |
| QA (Sonnet 5.6, high) | 4 | 740 | 17.000 | 2 |
| Security (Opus 5.6, high) | 4 | 513 | 3.083 | 0 |

Ổ C 103,5 → 101,3 GB, ổ D 74,2 → 72,8 GB. Dữ liệu nghiên cứu tải về đã xóa hết. Nén file đĩa Docker (23 GB): **BLOCKED**, cần Owner có mặt.

## Nghiệm thu

| Điều kiện | Trạng thái |
|---|---|
| Tự kiểm Prompt 16 và 17 | đạt: năm lỗi biết trước là EXPECTED LIMITATION; W33 đến W35 đã sửa; công cụ `accuracy_*` sai và không còn chạy được |
| Lịch sử Git và dữ liệu | đạt: 39 commit đã push (`8ffcec4`), CI xanh, 0 phiên bản cũ của các file bị bỏ trong những gì đã gửi |
| W33, W34, W35 | FIXED AND VERIFIED (`694ccf8`, `8c8af23`): ảnh, thời điểm và người cùng một khung; mỗi lỗi đọc video có lời và cách xử lý riêng |
| P14-22, P17-24 | P14-22: hết nhận nhầm trên máy tính, điện thoại NOT RUN. P17-24: REPRODUCED — OPEN, nhẹ đi ([18C](#18c--theo-đúng-người)) |
| Phép tính góc | đạt: sai trung bình 0,002° trên dữ liệu tổng hợp |
| Góc khớp | **không đạt**: còn 4–10 % số góc sai hơn 10° sau khi sửa thử ([18B](#góc-khớp-chưa-đạt)) |
| Giai đoạn và thời điểm | đạt một phần: mức L1–L5 đạt trên marker; thời điểm chạm bóng NOT EVALUATED |
| VFR, xoay, thiếu dữ liệu | đạt trên emulator: nhịp khung không đều, xoay 90°, mất người, người xa; số thiếu hiện lý do |
| Python và Dart trùng nhau | đạt: 49.232 góc lệch 0,0°; theo người 1.668 khung, 3.223 lượt gọi trùng hết |
| Độ tin cậy | dùng trong bản thử với ngưỡng thử nghiệm; HLV **chưa duyệt** ([ADR-030](../../../docs/DECISIONS.md#adr-030)) |
| Nhiều người trong hình | 0 lần nhận nhầm trên clip ghép; video thật NOT EVALUATED |
| Giao diện | chạy trong app sau cờ, có ảnh thật ([trang](ui/prompt18-person-screens.md)); **chờ Owner duyệt** |
| Nối native vào app | đạt trên emulator, sau cờ tắt sẵn; điện thoại thật NOT RUN; iOS chưa có |
| Số liệu MediaPipe gửi đi | đạt: không APK nào đăng ký đường gửi (`scripts/check_android_apk.py`); bản phát hành không có quyền Internet |
| Tốc độ | **không đạt** mốc 90 s cho clip 60 s trên emulator |
| Điện thoại Android thật | **BLOCKED**: không có máy |
| Kiểm lại toàn bộ, bảo mật | đạt: hai lượt QA, ba lượt Security, mọi lỗi tìm được đã sửa hoặc ghi điều kiện |
| GitHub và CI | đạt: CI của `5e29224` (toàn bộ mã): [xanh cả ba phần](https://github.com/thienty1207/ARTY/actions/runs/52990939246); commit sau đó chỉ sửa tài liệu. |
