# Người đứng xa và người khác trong hình (P14-22, phần 2)

27/12/2026 · bản kiểm tra `arty.subject_check` phiên bản 1 (thử nghiệm, chưa gắn vào sản phẩm) · MediaPipe chạy trong container không có mạng trên máy tính xách tay.

## Kết luận

- **Chưa giải quyết được trường hợp của owner.** Khi có người khác to gấp đôi, MediaPipe thường chỉ trả về một người, và đó là người to hơn. Có 11 clip mà model bám người kia gần như suốt clip, trong khi người thực hiện vẫn ở trong hình. Engine hiện tại nhận cả 11. Thêm bản kiểm tra vẫn nhận 10.
- **Bản kiểm tra có ích, nhưng ít.** Trong 73 clip model bám sai người, engine hiện tại đưa ra số đo ở 49 clip. Thêm bản kiểm tra thì còn 34.
- **Người ở xa thường không được model tìm thấy.** Bản kiểm tra không sửa được điều đó.
- **Bốn clip quay ngang thật, một người, không bị giữ lại oan.** Chúng chỉ đến từ hai cảnh quay.
- **Tỷ lệ chọn đúng người trên video thật, không chỉnh sửa: NOT EVALUATED.** Chưa có người nào gắn nhãn.

Đề xuất: muốn chặn trường hợp của owner thì cần biết ai là người thực hiện, ví dụ người dùng chọn. Một dãy tư thế của một người, liền mạch, không cho biết đó là ai.

## Phiên bản 1: sửa lỗi P15-09

Kiểm thử độc lập phát hiện phiên bản 0 bỏ qua **mọi** cú nhảy dài một khung hình, dù lặp lại bao nhiêu lần. Một clip có người khác ở mỗi khung hình thứ ba vẫn được trả lời "một người liền mạch", không kèm lý do nào.

- Phiên bản 1 đếm các khung hình đó. Quá 10% số khung hình có một người thì giữ lại, với lý do `repeated_jumps`. Mức 10% lấy từ tiêu chí "clip sai người" đã viết trước, không phải số mới.
- Dưới mức đó clip không bị giữ lại vì lý do này, nhưng báo cáo ghi rõ số khung hình và cú nhảy lớn nhất.
- Luật được đổi **sau khi** đã thấy kết quả của phiên bản 0. Ghi chú có ngày nằm trong `changes_after_first_run` của `prompt15-criteria.json`; phần chữ của phiên bản 0 giữ nguyên.

**Đếm lại từ các tư thế đã lưu, không chạy lại model: mọi tỷ lệ và kết luận trên trang này giống phiên bản 0.** Chỉ có 3 clip Lite nhận thêm lý do mới:

| Clip Lite | Khung hình nhảy | Phiên bản 0 | Phiên bản 1 |
|---|---|---|---|
| `distance-real_punt-portrait-blurred-0.13` | 9/67 | giữ lại, 3 lý do | giữ lại, 4 lý do |
| `distance-real_punt-portrait-blurred-0.1` | 2/11 | giữ lại, 4 lý do | giữ lại, 5 lý do |
| `beside-real_single_kick-real_punt-landscape-0.1-x2-passing-left` | 1/9 | giữ lại, 4 lý do | giữ lại, 5 lý do |

Cú nhảy một khung hình có ở 9/203 clip Lite và 0/35 clip Full; cả 9 clip đều đã bị phiên bản 0 giữ lại. Vì vậy bản sửa này bịt một lỗ hổng, nhưng **không giúp gì cho trường hợp của owner**.

Hai điều cần biết:

- Clip chỉ có 6–9 khung hình có một người thì một cú nhảy đã quá 10% và bị giữ lại. Phiên bản 0 chấp nhận.
- Vẫn còn một chỗ che: nếu một điểm gối hoặc cổ chân bay rất xa, cơ thể trông to gấp nhiều lần và cú nhảy trông nhỏ đi. Báo cáo cho thấy điều này ở `body_height_range`, nhưng không có lý do nào giữ clip lại. Trong 238 tư thế đã lưu, việc này không làm đổi kết quả nào.

## Đã thử gì

Video dựng từ ba cảnh quay có giấy phép. Ta tự đặt từng người vào hình nên biết chắc khung hình nào là của ai.

| Nhóm | Clip | Nội dung |
|---|---|---|
| Giữ nguyên | 5 | Clip gốc, có cả VFR và xoay |
| Đứng xa | 46 | Thu nhỏ cả hình, nền trơn hoặc mờ |
| Người khác | 152 | Đứng yên, đi ngang, thay chỗ, ở lại |

- Lite chạy cả 203 clip. Full chạy 35 clip đã chọn trước.
- 46 clip khác trong kế hoạch không dựng được vì phải phóng to hoặc không vừa hình. Danh sách nằm trong file số liệu.
- "Cỡ" là chiều cao người khi đứng chia cho cạnh dài của hình. Chiều cao này do Lite đo trên clip gốc, không phải người đo.
- Hai người thực hiện là A (`real_single_kick`, 18 khung hình) và B (`real_punt`, 97 khung hình). Trong hình của B có thêm người ở nền.

## Đứng xa

Lite, không có người nào được ghép thêm. Cột "Một người" là số khung hình model trả về đúng một người.

| Cỡ | A: một người | B: một người |
|---|---|---|
| 0,35 | 36/36 | không dựng được |
| 0,30 | 36/36 | không dựng được |
| 0,20 | 30/72 | không dựng được |
| 0,17 | không có | 125/194 |
| 0,15 | 0/90 | 182/291 |
| 0,14 | 0/18 | 186/291 |
| 0,13 | 0/72 | 244/388 |
| 0,10 | 0/72 | 11/388 |
| 0,06 | 0/72 | 0/388 |

Khi chỉ có một người trong tư thế trả về, người đó luôn nằm trong hình của người thực hiện: 850/850 khung hình.

**Giữ lại oan: 10/15 clip** (A 3/8, B 7/7). Đây là clip model bám đúng người, cỡ người trên giới hạn, nhưng bản kiểm tra vẫn giữ lại. Lý do là model mất người ở nhiều khung hình, hoặc trả về hai người. Engine hiện tại cũng không đưa ra số đo nào ở cả 10 clip này, nên bản kiểm tra không làm mất thêm gì. Ở 5 clip khác có cỡ cho phép, model không thấy ai.

**Giới hạn 0,14 không bảo đảm tư thế đọc được.** A ở cỡ 0,15 không được tìm thấy ở khung hình nào. Có một clip A cỡ 0,20 được bản kiểm tra chấp nhận, dù trục thân ở 4 khung hình đầu lệch 81–107° so với clip gốc. Engine đưa ra 18 số đo, hai pha và chân sút trái; ở clip gốc nó không tìm thấy pha hay chân sút nào. Giới hạn vẫn giữ nguyên; đây là điều cần xem lại ở phiên bản sau.

### Góc khớp lệch bao nhiêu

So với kết quả của chính Lite trên clip gốc. Đây là độ tự nhất quán, **không phải độ chính xác**. Mỗi ô là trung vị / phân vị 95, tính bằng độ.

| Người, cỡ | Gối | Hông | Số cặp gối |
|---|---|---|---|
| A 0,30 | 1,7 / 5,2 | 1,1 / 3,6 | 72/72 |
| A 0,20 | 5,6 / 103 | 2,9 / 88 | 30/72 |
| B lớn nhất (0,14–0,17) | 9,0 / 46 | 13,8 / 116 | 396/756 |
| B 0,15 | 8,9 / 46 | 10,0 / 84 | 204/378 |
| B 0,13 | 8,3 / 59 | 12,1 / 109 | 413/756 |
| B 0,10 | 20,6 / 56 | 129 / 167 | 7/756 |

Chỉ so ở khung hình model còn thấy người, nên các số này nghiêng về phía tốt. Dòng cuối chỉ có 7 cặp, không nên dùng để kết luận. Cỡ lớn nhất của A và hai clip sát giới hạn điểm ảnh nằm trong file số liệu.

## Có người khác trong hình

Lite, 152 clip. 73 clip không có khung hình nào model trả về đúng một người; các tỷ lệ dưới đây tính trên 79 clip còn lại.

| | Người kia bằng cỡ | Người kia gấp đôi |
|---|---|---|
| Bám đúng người | 6/26 | 0/53 |
| Sai người, engine nhận | 12/20 | 37/53 |
| Sai người, thêm kiểm tra vẫn nhận | 5/20 | 29/53 |

"Engine nhận" nghĩa là engine đưa ra ít nhất một số đo. "Sai người" nghĩa là hơn 10% số khung hình có một người nằm ngoài hình của người thực hiện.

Các con số này nặng về phía khó: ở phần lớn clip, người thực hiện nhỏ đến mức đứng một mình model cũng khó thấy. Không dùng chúng làm tỷ lệ ngoài đời.

Theo cách người kia di chuyển, số clip sai người mà engine nhận rồi còn lại sau khi thêm kiểm tra:

| Người kia | Engine | Thêm kiểm tra |
|---|---|---|
| Đứng yên | 11/15 | 10/15 |
| Đi ngang | 15/21 | 11/21 |
| Ở lại khi người thực hiện đi | 14/16 | 12/16 |
| Thay chỗ | 9/21 | 1/21 |

### Trường hợp của owner

Chỉ một người được trả về, và đó là người khác, trong khi người thực hiện luôn ở trong hình (Lite):

| | Số clip |
|---|---|
| Xảy ra gần như suốt clip | 11/56 |
| Trong đó, engine nhận | 11/11 |
| Trong đó, thêm kiểm tra vẫn nhận | 10/11 |

- 10 trong 11 clip có người kia to gấp đôi. Khi người đó đứng yên, việc này xảy ra ở 10/18 clip.
- Full cho kết quả tương tự: 2/7 clip, cả hai đều được nhận khi có thêm kiểm tra.
- Tính theo khung hình (Lite): 1051/5568 khung hình có người thực hiện.

### Đổi người giữa clip

Lite đổi người ở 9 clip và bản kiểm tra giữ lại 7. Hai clip lọt vì hai người bằng cỡ và chỗ model thấy họ cách nhau 0,31 và 0,12 chiều cao, dưới mức bản kiểm tra coi là nhảy (khoảng 0,49 giữa hai khung hình cách 33 ms).

## Các tỷ lệ khác (Lite)

| | Đứng xa | Người khác |
|---|---|---|
| Khung hình bám đúng người | 850/850 | 306/2394 |
| Clip bị giữ lại | 41/46 | 114/152 |
| Không kết luận được | 29/46 | 101/152 |
| Khung hình có một người | 850/2408 | 2394/7792 |
| Đúng người nhưng bị giữ lại | 16/21 | 4/6 |

Số riêng cho từng người thực hiện, từng nhóm và từng model nằm trong `rates` của file số liệu.

## Hai câu hỏi của người viết bản kiểm tra

`leg_hidden` và `unexplained_jump` có giữ lại oan cảnh quay ngang thật không?

**Không, ở những clip đã thử.** Bốn clip một người được trả lời "một người liền mạch", không kèm lý do nào, với cả Lite và Full. Chân ít thấy nhất vẫn dùng được ở 91% khung hình (giới hạn 60%). Đây là hai cảnh quay, nên chưa đủ để nói cho mọi góc quay. Clip thứ năm có nhiều người và bị giữ lại đúng như dự kiến.

Trên clip thu nhỏ, `unexplained_jump` có xuất hiện ở người thật đứng một mình, nhưng luôn đi kèm lý do khác đủ để giữ lại.

## Chi phí

| | Lite | Full |
|---|---|---|
| MediaPipe, mỗi khung hình | 20,9 ms | 25,8 ms |
| Kiểm tra, mỗi khung hình | 0,024 ms | 0,035 ms |
| Kiểm tra chậm nhất (97 khung hình) | 7,9 ms | 6,8 ms |

Thời gian kiểm tra trong bảng là của phiên bản 0. Trên máy tính, ngoài container, phiên bản 1 mất 0,031 ms mỗi khung hình so với 0,027 ms của phiên bản 0 trên cùng 238 tư thế.

Phiên bản 0 dùng thêm nhiều nhất 104 KiB; phiên bản 1 chưa đo. Cả tiến trình, gồm dựng video, giải mã và MediaPipe, lên tới 1,05 GiB. Đo trong container trên máy tính xách tay, không phải điện thoại.

## Giới hạn

- Thu nhỏ hình không giống quay từ xa: ống kính, nhiễu, nén và nhòe chuyển động đều khác.
- Người được ghép là khung chữ nhật có viền thấy rõ. Model có thể xử lý khác với hai người thật trong cùng một cảnh.
- Chỉ có ba cảnh quay gốc. 203 clip là 203 lần thử, không phải 203 video độc lập.
- Với B, "đúng người" nghĩa là nằm trong hình của B. Hình đó có cả người ở nền.
- Khi model trả về hai người, dữ liệu không giữ lại ai, nên không biết đó là những ai.

## Tiêu chí có trước kết quả không

- `prompt15-criteria-video.json` được viết trước. Container ghi mã SHA-256 của file (`63a50ac0…`) lúc 06:12:42 UTC, trước khi nạp model và khi chưa có kết quả nào. Nhật ký nằm trong `container_log`.
- File chưa được commit trước lần chạy, nên đây là tự ghi nhận, không có bên ngoài xác nhận.
- Lần chạy đầu dừng ở clip đầu tiên vì lỗi trong mã hỗ trợ. Không có kết quả nào được lưu hay xem.
- **48 clip được thêm sau khi lần chạy đã bắt đầu**, lúc đã thấy cỡ người và thời gian chạy của 40 clip, chưa thấy kết quả bám người. Lý do ghi trong file tiêu chí. Các clip này có dấu `added` và có tỷ lệ riêng; các bảng trên gộp chung.
- Không tính 48 clip này: sai người, engine nhận 29/42, thêm kiểm tra 20/42; trường hợp của owner 7/40 clip, 6/7 vẫn được nhận. Khung hình bám đúng người chỉ còn 1/779, nên gần như mọi lần bám đúng đều đến từ 48 clip thêm sau.
- Các giới hạn của phiên bản 0 không bị đổi sau khi có kết quả. Phiên bản 1 thêm một giới hạn, như ghi ở trên.

## Chạy lại

Từ `backend/`, với `WORK` là một thư mục trống trên ổ mà Docker đọc được:

```text
uv run --with numpy==2.5.5 python -m tests.support.subject_eval --work WORK --out WORK/prompt15-video.json
```

Thêm `--recount` thì không mở container, chỉ đếm lại các tư thế đã có trong `WORK`; số liệu của phiên bản 1 được tạo bằng cách này.

So file mới với `prompt15-video.json`. Phần `container_log` và `cost` khác nhau ở mỗi lần chạy. Đã chạy lại từ thư mục trống với phiên bản 0 (11 phút): mọi phần khác giống hệt. Video, tư thế và điểm mốc chỉ ở trong `WORK`; bằng chứng chỉ có số tổng hợp.
