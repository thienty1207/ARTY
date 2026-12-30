# Prompt 17 — hoàn thành SPEC-003

Bắt đầu 30/12/2026 từ `9b2072c`. SPEC-003 vẫn `IN_PROGRESS`.

## Owner quyết định ngày 30/12/2026

- Không đóng SPEC-003 kèm ngoại lệ như SPEC-002. Làm tới khi đủ các điều kiện dưới đây.
- Không còn Codex để kiểm độc lập (hết gói ChatGPT). Đội agent Claude tự kiểm và tự sửa.
- Owner không quay, tìm hay gán nhãn video. `arty-orchestrator` tự điều khiển công việc, tự tìm dữ liệu có giấy phép phù hợp.
- Vẫn của Owner: duyệt giao diện, đánh dấu `DONE`, chi phí, gửi dữ liệu ra ngoài.

**Giới hạn của việc tự kiểm.** Người kiểm và người viết cùng một họ model nên có thể bỏ sót cùng một chỗ. Để bù: chuyên gia bắt đầu từ ngữ cảnh trống, chỉ nhận yêu cầu chứ không nhận kết luận; lỗi phải tái hiện được; người sửa không tự xác nhận.

## Điều kiện đóng SPEC-003

| # | Điều kiện | Trạng thái |
|---|---|---|
| 1 | Tự kiểm Prompt 16, sửa hết lỗi tìm được | đang làm: 3 lượt kiểm xong, 2 nhóm lỗi đã sửa |
| 2 | Bám đúng người: hai người cùng áo, áo trơn trắng/xám/đen (P16-23), chỉ thấy phần thân (P16-24), chọn lại khi mất dấu | chưa |
| 3 | Cú sút ngắn quay từ phía trước (P17-01) | chưa |
| 4 | MediaPipe gửi số liệu về Google: kiểm trên bản có `INTERNET` (ADR-010, điều kiện 2) | chưa |
| 5 | Nối bộ đo vào app: chọn người, báo khi video không đọc được. Chưa SPEC nào khác nhận việc này | chưa; giao diện chờ Owner duyệt |
| 6 | Đo độ chính xác trên người thật bằng đáp án có sẵn. Mức đề xuất ở [ARCHITECTURE](../../../docs/ARCHITECTURE.md): góc lệch trung bình ≤ 10°, mốc pha lệch ≤ 100 ms | chưa có dữ liệu |
| 7 | Tốc độ, nhiệt, HEVC 10-bit trên điện thoại Android thật; chọn Lite hay Full | chưa có máy |
| 8 | Quy tắc độ tin cậy được duyệt ([ADR-030](../../../docs/DECISIONS.md#adr-030)) | chưa |

Không chắc đúng người hay không đủ bằng chứng thì kết quả là "không xác định", không phải một con số.

## Tự kiểm Prompt 16

Ba lượt chỉ đọc, ngữ cảnh trống, mỗi lượt soát phần người khác viết. **Không có lỗi nặng; không kết luận nào của 16C đổi.** Hai con số đã công bố sai và đã đính chính.

| Mã | Mức | Lỗi | Trạng thái |
|---|---|---|---|
| P17-01 | vừa | Engine trả `no_kick_motion` cho cú sút thật duy nhất trong repo (`lic-single-kick`, quay từ phía trước, 0,6 s). Tốc độ cổ chân so với hông đạt 7,8 lần thân mỗi giây, ngưỡng là 10; đi bộ khoảng 6 | mở |
| P17-02 | vừa | Video khác mang tên clip nguồn được vẽ rồi được tin là "clip của repo" | đã sửa: so SHA-256 với `dataset.json` |
| P17-03 | vừa | Công cụ Prompt 15 xóa thư mục `in` của thư mục gõ nhầm, dùng lại clip lạ, không chặn thư mục được bảo vệ | đã sửa |
| P17-04 | vừa | `--out`, `--evidence` ghi đè file có sẵn | đã sửa: chỉ tạo file mới |
| P17-05 | nhẹ | Liên kết trong WORK, clip bị đổi giữa chừng, hai lượt chạy chung WORK, file danh sách sai dạng | đã sửa |
| P17-06 | nhẹ | Thiếu MediaPipe thì mọi clip bị ghi là hỏng; thiếu NumPy thì đo giờ xong mới báo | đã sửa: dừng ngay |
| P17-07 | vừa | Clip không có khung nào chấm được vẫn đếm là "đúng người": A 10 → 9, B 9 → 8 trên 64 clip | đã đính chính số; luật đếm sửa cùng tiêu chí mới |
| P17-08 | vừa | 46 clip của bộ `p15` không vẽ được mà trang kết quả 16C không nói; `decide` cũng không nhận danh sách đó | đã đính chính trang; mã sửa cùng tiêu chí mới |
| P17-09 | nhẹ | `steadily_wrong` tính cả khung "nhiều người" lúc người được chọn bị che; chuỗi `angles` rút gọn có thể đọc hai cách (13/1.752 dòng) | mở, sửa cùng tiêu chí mới |
| P16-28 | vừa | Nhãn chỉ một người xét vẫn được chấm như đáp án | đã sửa: file `agreed` chỉ gồm nhãn cả hai cùng xét và khớp |
| P17-10 | vừa | Người thứ ba đồng ý với A thì tranh chấp giữa A và B biến mất | đã sửa; còn tranh chấp thì không có file `agreed` |
| P17-11 | nhẹ | So hai người bỏ qua đoạn bị che; thời gian theo lại không ghi số nguồn của chính nó | đã sửa |

**Đã kiểm và thấy đúng:** ghép khung với nhãn trên 200.000 ca ngẫu nhiên; đếm nguồn trên 5.000 đồ thị; bốn biến thể A/B/C/D dùng chung khung và đáp án ở 438 cặp clip–model; tracker không với tới được đáp án; container không có mạng và chỉ ghi được vào thư mục kết quả.

Quy tắc về hai người gán nhãn (P16-28, P17-10) là tạm thời, tới khi HLV duyệt quy trình.

## Kiểm thử

| Kiểm tra | Kết quả |
|---|---|
| Test của các file đã đổi | nhóm công cụ 595 + 1 PASS; nhóm nhãn 1.292 PASS, 1 SKIP |
| Vẽ, chạy model, chấm, đo giờ với container thật (6 clip `new`) | PASS; clip lạ và `--results ..` bị từ chối |
| Diễn tập gán nhãn | 16/16 PASS |
| Ruff, định dạng, Pyright | PASS |
| Toàn bộ backend, cách ly, Flutter | CI, xem dưới |
| Điện thoại thật, người thật có nhãn | NOT RUN / NOT EVALUATED |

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

| Commit | Nội dung |
|---|---|
| `665ab8e` | công cụ benchmark chỉ đọc clip đã ghi nhận, không ghi đè |
| `a0ead60` | chỉ nhãn hai người cùng xét và khớp mới được chấm |
| `51723f1` | đính chính hai con số của 16C |

CI của `51723f1`: **xanh** cả ba job, run [`52714466604`](https://github.com/thienty1207/ARTY/actions/runs/52714466604). Backend Linux 4.662 PASS + 112 SKIP; không NumPy 3.547 + 197.
