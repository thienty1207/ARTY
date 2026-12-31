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

## Nghiệm thu

| Điều kiện | Trạng thái |
|---|---|
| Tự kiểm Prompt 16 và 17 | đang làm |
| Lịch sử Git và dữ liệu | đạt: 39 commit đã push (`8ffcec4`), CI xanh, 0 phiên bản cũ của các file bị bỏ trong những gì đã gửi |
| W33, W34, W35 | FIXED AND VERIFIED (`694ccf8`, `8c8af23`): ảnh, thời điểm và người cùng một khung; mỗi lỗi đọc video có lời và cách xử lý riêng |
| P14-22, P17-24 | đang làm: phiên bản 7 đạt trên cảnh vẽ (`7ffa622`), đang chạy trên 496 clip |
| Góc khớp | chưa |
| Giai đoạn và thời điểm | chưa |
| VFR, xoay, thiếu dữ liệu | chưa |
| Python và Dart trùng nhau | chưa |
| Độ tin cậy | chưa |
| Nhiều người trong hình | chưa |
| Giao diện | chưa |
| Nối native vào app | chưa |
| Số liệu MediaPipe gửi đi | chưa |
| Điện thoại Android thật | chưa |
| Kiểm lại toàn bộ, bảo mật | chưa |
| GitHub và CI | chưa |
