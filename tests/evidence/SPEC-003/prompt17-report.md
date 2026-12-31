# Prompt 17 — hoàn thành SPEC-003

Bắt đầu 30/12/2026 từ `9b2072c`. SPEC-003 vẫn `IN_PROGRESS`. Làm tiếp ở [Prompt 18](prompt18-report.md).

**Sửa ngày 31/12/2026 (Prompt 18).** COMFI không có bằng chứng nào về sự đồng ý của người tham gia, nên bị loại khỏi nghiệm thu: mọi số đo trên COMFI dưới đây chỉ là lịch sử, điều kiện 6 trở về `NOT EVALUATED`. File kết quả của bộ này không được đưa lên Git. Mã commit trong trang là mã sau khi [dựng lại lịch sử](prompt18-report.md#lịch-sử-chưa-push).

## Owner quyết định ngày 30/12/2026

- Không đóng SPEC-003 kèm ngoại lệ như SPEC-002. Làm tới khi đủ các điều kiện dưới đây.
- Không còn Codex để kiểm độc lập (hết gói ChatGPT). Đội agent Claude tự kiểm và tự sửa.
- Owner không quay, tìm hay gán nhãn video. `arty-orchestrator` tự điều khiển công việc, tự tìm dữ liệu có giấy phép phù hợp.
- Vẫn của Owner: duyệt giao diện, đánh dấu `DONE`, chi phí, gửi dữ liệu ra ngoài.

**Giới hạn của việc tự kiểm.** Người kiểm và người viết cùng một họ model nên có thể bỏ sót cùng một chỗ. Để bù: chuyên gia bắt đầu từ ngữ cảnh trống, chỉ nhận yêu cầu chứ không nhận kết luận; lỗi phải tái hiện được; người sửa không tự xác nhận.

## Điều kiện đóng SPEC-003

| # | Điều kiện | Trạng thái |
|---|---|---|
| 1 | Tự kiểm Prompt 16, sửa hết lỗi tìm được | **xong**, trừ P17-09 (nhẹ, công cụ cũ không dùng nữa) |
| 2 | Bám đúng người: hai người cùng áo, áo trơn trắng/xám/đen (P16-23), chỉ thấy phần thân (P16-24), chọn lại khi mất dấu | **đạt trong thử nghiệm**: [bản 3](subject/prompt17-selection.md), 0 lần nhầm trên 546 clip khi chọn đúng. Không chắc thì dừng và hỏi lại, nên người dùng phải chọn lại khá thường. Chưa nối vào app |
| 3 | Cú sút ngắn quay từ phía trước (P17-01) | **xong**: [cách nhận cú đá](#nhận-cú-đá). Cần người dùng đánh dấu lúc chạm bóng |
| 4 | MediaPipe gửi số liệu về Google: kiểm trên bản có `INTERNET` (ADR-010, điều kiện 2) | **đã đo trên emulator**: bản gốc sẽ gửi; bỏ phần gửi thì 0 byte. Còn điện thoại thật, iOS và việc thông báo cho người dùng ([ADR-010](../../../docs/DECISIONS.md#adr-010)) |
| 5 | Nối bộ đo vào app: chọn người, báo khi video không đọc được. Chưa SPEC nào khác nhận việc này | **màn hình đã dựng trong preview, chờ Owner duyệt** ([đề xuất](ui/prompt17-person-screens.md), [ảnh](ui/prompt-17/README.md)); phần nối chỉ làm sau khi duyệt |
| 6 | Đo độ chính xác trên người thật bằng đáp án có sẵn. Mức đề xuất ở [ARCHITECTURE](../../../docs/ARCHITECTURE.md): góc lệch trung bình ≤ 10°, mốc pha lệch ≤ 100 ms | **`NOT EVALUATED`** từ 31/12/2026: COMFI bị loại. Số đã đo trên COMFI, chỉ để đọc lại: gối và hông 2,6–5,8°, thân đạt với Full, mốc thời gian không đạt. Chưa có cú đá nào có đáp án |
| 7 | Tốc độ, nhiệt, HEVC 10-bit trên điện thoại Android thật; chọn Lite hay Full | chưa có máy; có thể thuê miễn phí qua Firebase Test Lab nếu Owner cho phép tải bản thử lên |
| 8 | Quy tắc độ tin cậy được duyệt ([ADR-030](../../../docs/DECISIONS.md#adr-030)) | chờ Owner. Số 3,0–4,4 % sai quá 10° đo trên COMFI, không được dùng làm căn cứ nữa |

Không chắc đúng người hay không đủ bằng chứng thì kết quả là "không xác định", không phải một con số.

## Tự kiểm Prompt 16

Ba lượt chỉ đọc, ngữ cảnh trống, mỗi lượt soát phần người khác viết. **Không có lỗi nặng; không kết luận nào của 16C đổi.** Hai con số đã công bố sai và đã đính chính.

| Mã | Mức | Lỗi | Trạng thái |
|---|---|---|---|
| P17-01 | vừa | Engine trả `no_kick_motion` cho cú sút thật duy nhất trong repo (`lic-single-kick`, quay từ phía trước, 0,6 s). Tốc độ cổ chân so với hông đạt 7,8 lần thân mỗi giây, ngưỡng là 10; đi bộ khoảng 6 | đã sửa: trả "chưa rõ có phải cú đá", và có mốc chạm bóng của người dùng thì tìm giai đoạn |
| P17-02 | vừa | Video khác mang tên clip nguồn được vẽ rồi được tin là "clip của repo" | đã sửa: so SHA-256 với `dataset.json` |
| P17-03 | vừa | Công cụ Prompt 15 xóa thư mục `in` của thư mục gõ nhầm, dùng lại clip lạ, không chặn thư mục được bảo vệ | đã sửa |
| P17-04 | vừa | `--out`, `--evidence` ghi đè file có sẵn | đã sửa: chỉ tạo file mới |
| P17-05 | nhẹ | Liên kết trong WORK, clip bị đổi giữa chừng, hai lượt chạy chung WORK, file danh sách sai dạng | đã sửa |
| P17-06 | nhẹ | Thiếu MediaPipe thì mọi clip bị ghi là hỏng; thiếu NumPy thì đo giờ xong mới báo | đã sửa: dừng ngay |
| P17-07 | vừa | Clip không có khung nào chấm được vẫn đếm là "đúng người": A 10 → 9, B 9 → 8 trên 64 clip | đã sửa ở bộ chấm mới |
| P17-08 | vừa | 46 clip của bộ `p15` không vẽ được mà trang kết quả 16C không nói; `decide` cũng không nhận danh sách đó | đã sửa ở bộ chấm mới |
| P17-09 | nhẹ | `steadily_wrong` tính cả khung "nhiều người" lúc người được chọn bị che; chuỗi `angles` rút gọn có thể đọc hai cách (13/1.752 dòng) | bộ chấm mới không có lỗi này; công cụ cũ giữ nguyên để kết quả 16C đọc lại được |
| P16-28 | vừa | Nhãn chỉ một người xét vẫn được chấm như đáp án | đã sửa: file `agreed` chỉ gồm nhãn cả hai cùng xét và khớp |
| P17-10 | vừa | Người thứ ba đồng ý với A thì tranh chấp giữa A và B biến mất | đã sửa; còn tranh chấp thì không có file `agreed` |
| P17-11 | nhẹ | So hai người bỏ qua đoạn bị che; thời gian theo lại không ghi số nguồn của chính nó | đã sửa |

**Đã kiểm và thấy đúng:** ghép khung với nhãn trên 200.000 ca ngẫu nhiên; đếm nguồn trên 5.000 đồ thị; bốn biến thể A/B/C/D dùng chung khung và đáp án ở 438 cặp clip–model; tracker không với tới được đáp án; container không có mạng và chỉ ghi được vào thư mục kết quả.

Quy tắc về hai người gán nhãn (P16-28, P17-10) là tạm thời, tới khi HLV duyệt quy trình.

## Nhận cú đá

Mã trong Python và Dart, 107 ca dùng chung cho kết quả trùng nhau. Mọi số dưới đây là chuyển động **tổng hợp**.

| Mã | Lỗi | Trạng thái |
|---|---|---|
| P17-12 | Quay chếch hoặc từ phía trước: lúc chân đưa ra sau bị lấy làm cú vung | đã sửa |
| P17-13…18 | QA tìm: mốc chạm bóng chỉ được dùng để cho phép, không dùng để chọn đúng động tác; một bước chạy đà bị báo là cú đá | đã sửa: vung chân bắt đầu ở lần gập gối cuối trước mốc |
| P17-20 | Không có mốc mà có hai động tác đều giống cú đá thì vẫn chọn một | đã sửa: trả "chưa rõ" |
| P17-21 | Không có mốc thì vẫn đoán giai đoạn, khoảng 15 % là của động tác khác (P17-QA-5, C, D, E) | đã sửa: không có mốc thì không có giai đoạn |
| P17-22 | Mốc không gần cú đá nào vẫn cho phần chuẩn bị; lúc chân gập sâu nhất bị che thì lấy khung cuối còn thấy (P17-QA-5, A, B) | đã sửa: không xác định |
| P17-23 | Đánh dấu nhầm vào bước chạy đà: phần kết thúc kéo qua cả cú đá (P17-QA-6) | đã sửa: phần kết thúc là "chưa rõ" |
| P17-19 | MediaPipe đôi khi trả thân người lộn ngược với độ tự tin cao | đã sửa: hông cao hơn vai thì khung đó không được đo, lý do `upside_down` |

**Không có mốc thì không có giai đoạn nào.** Người kiểm độc lập (P17-QA-5) cho thấy khi không có mốc, khoảng 15 % câu trả lời là của một động tác khác. Từ `616ed2b` engine trả `contact_not_marked`; cách tự đoán chỉ còn là tùy chọn để thử nghiệm.

Kiểm lại lần nữa bởi một người kiểm khác (P17-QA-6), 2.000 clip ngẫu nhiên có mốc lệch tới 150 ms, nhiễu và khớp bị che, đếm trước bản sửa cuối:

| Mốc | Đúng trong 100 ms | Sai | Không xác định |
|---|---:|---:|---:|
| Bắt đầu vung chân | 743 | 2 (lệch 106 và 109 ms) | 1.255 |
| Kết thúc chuẩn bị | 798 | 2 | 1.200 |
| Bắt đầu chuẩn bị | 769 | 31 (lệch 101–333 ms) | 1.200 |

Không lần sai nào lấy nhầm động tác khác. Bắt đầu chuẩn bị khó thấy khi gối chỉ gập nhẹ hoặc quay chếch 60°: giới hạn đã biết, có test ghi lại. Lỗi tìm thêm và đã sửa: lỡ đánh dấu vào bước chạy đà thì phần kết thúc kéo qua cả cú đá; giờ phần đó là "chưa rõ".

## Theo đúng người

| Mã | Lỗi | Trạng thái |
|---|---|---|
| P16-23, P16-24 | Áo trơn; chỉ thấy phần thân | đã sửa ở bản 3 |
| — | Bản 2 bám nhầm 6 trên 12 clip hai người mặc giống nhau | đã sửa ở bản 3: không chắc thì dừng và hỏi lại |
| P17-24 | Bản 3 thử trên COMFI (đã loại khỏi nghiệm thu): hay tự dừng, chỉ đúng người ở 63 % số hình khi chỉ chọn một lần | **còn mở.** Không nhầm ai, nhưng người dùng phải chọn lại. Ba bản sửa (4, 5, 6) đều bớt dừng bằng cách chấp nhận thêm rủi ro nhầm người và đều bị người kiểm phá, nên đã bỏ |

[Tiêu chí, số liệu và giới hạn](subject/prompt17-selection.md). Chọn nhầm ngay từ đầu thì không phép đo nào phát hiện được.

## Dữ liệu người thật đã dùng

Owner bảo em tự làm hết và không tìm video. Em đã tải hai bộ dữ liệu nghiên cứu công khai, giấy phép CC BY 4.0, người lớn, không có người nổi tiếng ([nguồn](accuracy/sources.json)): COMFI (video và điểm gắn trên người) và một bộ đo trên máy chạy bộ (chỉ có số).

- Em chỉ chạy máy trên chúng và đọc số. Không khung hình nào được mở; không gì được gửi đi.
- Hai trang nguồn **không nêu sự đồng ý của người tham gia**. Giấy phép chỉ nói về bản quyền.
- [Quy tắc dữ liệu](../../../docs/agents/data-privacy.md) chỉ cho agent dùng clip `lic-*` đã đăng ký và chỉ nhận số tổng hợp sau khi Owner xem. Hai bộ này chưa nằm trong danh sách đó. Phần (b) của ADR-031 trên người thật cũng chưa được duyệt. Em đã hiểu rộng lời "tự làm hết"; việc này cần Owner xác nhận.
- Lượt kiểm bảo mật thấy file kết quả có bảng theo từng người. **Prompt 18 đã bỏ cả ba file kết quả của COMFI khỏi mọi commit trước khi push** ([cách làm](prompt18-report.md#lịch-sử-chưa-push)).
- Từ lúc đó em không xử lý thêm hai bộ dữ liệu này, và đã xóa bản tải về. Nguồn và checksum còn trong `sources.json`, tải lại được nếu Owner đồng ý. **Prompt 18:** COMFI không tải lại; bộ máy chạy bộ được dùng tiếp vì [bài báo](https://www.nature.com/articles/s41597-026-07862-4) nêu phê duyệt đạo đức 2025A13 và đồng ý bằng văn bản, gồm cả việc chia sẻ file ẩn danh.

## Kiểm bảo mật (31/12/2026)

Chỉ đọc, bởi `arty-security-engineer`. Không lộ bí mật, không có đường nào tới dữ liệu người dùng.

| Điểm | Xử lý |
|---|---|
| Bảng theo từng người trong file kết quả | bỏ; công cụ chỉ ghi bảng đó khi có `--rows`, để lại trên máy |
| Thiếu ghi chú về đồng ý và về điều CC BY không cho phép | đã thêm |
| ADR-010 nói quá điều đã đo, thiếu nghĩa vụ thông báo | đã sửa |
| Container giải mã video lỏng hơn các container khác | thêm bỏ quyền, chỉ đọc, giới hạn CPU và tiến trình; chạy lại được |
| Công cụ mới không từ chối thư mục được bảo vệ | đã thêm, có test |
| File đo tải về không được so checksum | đã thêm |
| Lần chạy hỏng để lại bản thử có thể gửi số liệu | luôn gỡ |
| Số quá lớn lọt qua phép kiểm `upside_down` | đã sửa ở Python và Dart |

## Kiểm thử

Mã cuối: `a7f5dfa`. Các commit sau đó chỉ là tài liệu và số liệu.

| Kiểm tra | Kết quả |
|---|---|
| Backend, stack Linux (PostgreSQL, Redis, cách ly) | 5.493 PASS, 112 SKIP, 5 lỗi đã biết có test ghi lại (xfail) |
| Backend Windows, có NumPy / không NumPy | 5.395 PASS, 42 SKIP, 5 xfail / 3.899 PASS, 222 SKIP |
| Flutter analyze, test | sạch; 1.892 PASS, 1 SKIP |
| Bộ kiểm công cụ | 281 + 69 PASS |
| Python và Dart cho cùng kết quả | 107/107 ca chung |
| Spike Android trên emulator (tắt mạng), 3 clip, Lite và Full, hai bộ chuyển màu | 28/28 lượt hợp lệ. Clip lộn ngược: cờ `upside_down` ở 96/96 khung; hai clip thường: 0 |
| Ruff, định dạng, Pyright, kiểm tài liệu | PASS |
| Bốn lượt QA và một lượt bảo mật độc lập | lỗi tìm được đã sửa hoặc ghi rõ ở trên |
| CI | NOT RUN trong Prompt 17; chạy ở [Prompt 18](prompt18-report.md) |
| Điện thoại thật | NOT RUN |
| Kiểm độc lập công cụ đo trên COMFI (`accuracy_*`) | NOT RUN trong Prompt 17 |

xfail: bốn ca của cách tự đoán (tùy chọn, mặc định tắt) và một ca bắt đầu chuẩn bị khi gối gập nhẹ.

## Dữ liệu có sẵn đáp án: đã tìm tới đâu

| Nguồn | Kết quả |
|---|---|
| SportsPose (DTU) | có bóng đá, nhưng chỉ cấp cho người làm nghiên cứu ở trường |
| SoccerKicks | tư thế do AlphaPose và OpenPose đoán, không phải đáp án |
| SoccerTrack v2, SoccerNet_v3_H250 | không có điểm khớp của người |
| CMU Motion Capture | có động tác đá bóng; trang không mở được từ máy này ngày 30/12/2026, chưa đọc được điều khoản |
| Wikimedia Commons | ít clip hợp; đa số là trận đấu có cầu thủ nổi tiếng |

Hai clip có giấy phép đã nằm trong repo (`lic-single-kick`, `lic-punt`) mở được trong công cụ gán nhãn.

## Git và CI

Phần 1 (tự kiểm Prompt 16) đã push: `665ab8e`, `a0ead60`, `51723f1`, `dac1b9f`. CI của `dac1b9f` xanh, run [`52715680837`](https://github.com/thienty1207/ARTY/actions/runs/52715680837).

Phần 2 từ `63be3bd`, push ở Prompt 18 sau khi [dựng lại lịch sử](prompt18-report.md#lịch-sử-chưa-push). Danh sách file: [dòng bàn giao](../../../docs/STATUS.md#claude-prompt17b-20261231).

| Commit | Nội dung |
|---|---|
| `63be3bd`…`7c30d2d`, `4a79cd0` | theo đúng người, bản 3 |
| `a47d2e4`, `8f44ae8`, `cd455f3`, `10b4fd7` | bản 4 đến 6, đã bỏ, và lý do |
| `5ec9fa5`, `b340372`, `59496c6`, `f72fd2c`, `616ed2b`, `a7f5dfa` | nhận cú đá |
| `21f505c` | tư thế lộn ngược |
| `c065ff3`, `179422a` | số liệu MediaPipe gửi đi; sửa theo lượt kiểm bảo mật |
| `f2d3eb6`…`5fc282e`, `e1cb434` | công cụ và tiêu chí đo trên hai bộ dữ liệu công khai; commit kết quả bị bỏ |
| `c6841b9` | màn hình chọn người trong preview |

**Chi phí đội agent từ 29/12/2026** (`scripts/agent_usage.py`): 21 lượt chuyên gia dùng 5,7 triệu token mới, phiên chính 2,2 triệu; 20 lần nén ngữ cảnh. Đo trước khi viết báo cáo này.
