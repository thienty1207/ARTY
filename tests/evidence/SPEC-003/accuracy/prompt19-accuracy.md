# Prompt 19: góc lệch bao nhiêu, và lệch vì đâu

Ngày 01/01/2027. Mức cần đạt giữ nguyên từ Prompt 18: sai trung bình không quá 5°, P95 không quá 10°, không quá 2 % số góc sai hơn 10°.

**Kết luận: chưa đạt với góc gối và góc hông, và chưa có số đo nào trên video người thật.** Phép tính góc gần như không sai. Ba nguồn sai lớn đều nằm ngoài phép tính: điểm khớp do mô hình đặt, góc quay, và lúc người dùng đánh dấu. Cách tính góc trong app không đổi so với Prompt 18 (`geometry.py`, `metrics.py` và bản Dart không có commit nào trong đợt này).

## Từng nguồn sai, đo riêng

| Nguồn | Sai bao nhiêu | Đo trên | Mức |
|---|---|---|---|
| Phép tính góc từ các điểm đúng | lớn nhất 0,002° | điểm dựng sẵn, 6 khớp, 3 dạng khung hình | ≤ 0,1°: đạt |
| Python so với Dart | trong mức cho phép của mọi ca chung | 146 ca trong `tests/contract/` | ≤ 0,1°: đạt |
| Mô hình đặt điểm khớp | gối khi chạy 11,0°, hông khi chạy 5,7° (trung bình) | vận động viên dựng bằng máy tính | ≤ 5°: **chưa đạt** |
| Góc trên hình khác góc thật của khớp, gối chân đá lúc đá | quay ngang 5°; quay chếch 35–37°; quay trước 35° | 11 người thật, chỉ có vị trí marker | giới hạn của một máy quay |
| Đánh dấu lệch **một khung hình** ở clip 30 hình/giây, gối chân đá | quay ngang 25–38°; quay chếch 16–25° | cùng 11 người | xem dưới |
| Đánh dấu lệch một khung hình ở clip 60 hình/giây, gối chân đá | quay ngang 17–21°; quay chếch 10–13° | cùng 11 người | xem dưới |

Các nguồn này không cộng thẳng vào nhau, và không hàng nào thay được phép đo trên video thật.

### Đánh dấu lệch một khung hình là nguồn sai lớn nhất

Gối chân đá duỗi rất nhanh quanh lúc chạm bóng. Vì vậy góc "lúc chạm bóng" của gối chân đá đổi nhiều chỉ vì chọn sai một khung hình, dù mô hình đúng tuyệt đối:

| Đánh dấu lệch | Gối chân đá, quay ngang | Gối chân đá, quay chếch | Hông chân đá, quay ngang | Gối chân trụ, quay ngang |
|---|---|---|---|---|
| sớm 33 ms | 25,2° | 25,1° | 14,9° | 4,8° |
| sớm 17 ms | 17,1° | 12,5° | 6,4° | 2,7° |
| muộn 17 ms | 20,8° | 9,8° | 2,8° | 2,9° |
| muộn 33 ms | 37,6° | 16,1° | 4,8° | 4,7° |

Mỗi số là trung vị của 11 người, mỗi người lấy trung vị ba cú đá. Hông dùng thân người dựng thêm, vì bộ dữ liệu không có marker trên vai. Mốc là lúc cổ chân nhanh nhất, không phải lúc chạm bóng đo được.

Hệ quả:

- **Quay 60 hình/giây giảm sai số này khoảng một nửa.** App đã khuyên quay 60 hình/giây.
- Sửa mô hình tới 0° cũng không làm góc gối chân đá "lúc chạm bóng" đáng tin khi dấu lệch một khung hình.
- Góc gối chân trụ ít nhạy hơn nhiều (dưới 5°).
- App cần nói điều này cạnh con số. Câu chữ nằm trong phần giao diện chờ Owner duyệt.

Số đủ: [prompt19-mark-error.json](../phases/prompt19-mark-error.json). Chạy lại: `uv run --locked --extra worker python -m tests.support.mark_eval DATA OUT`.

## Mô hình: số của bản đang dùng

Số đo ở Prompt 18, phần để dành, cách tính đang chạy trong app, không sửa và không lọc thêm. "Cao nhất" là đầu trên của khoảng tin cậy 95 % khi lấy mẫu lại theo người.

| Mô hình | Góc | Người | Số góc | Còn đo được | Sai trung bình (cao nhất) | P95 | Sai hơn 10° (cao nhất) |
|---|---|---|---|---|---|---|---|
| Full | Gối, chạy | 11 | 7.576 | 83 % | 11,0° (13,9°) | 28,3° | 35,4 % (43,8 %) |
| Full | Hông, chạy | 11 | 7.729 | 85 % | 5,7° (7,0°) | 15,6° | 13,3 % (19,6 %) |
| Full | Gối, squat | 13 | 8.919 | 86 % | 6,0° (7,2°) | 15,2° | 19,1 % (25,8 %) |
| Full | Hông, squat | 13 | 9.011 | 87 % | 6,9° (8,3°) | 15,9° | 22,5 % (30,2 %) |
| Full | Nghiêng thân, chạy | 11 | 3.988 | 87 % | 1,8° (2,5°) | 4,0° | 0,8 % (2,4 %) |
| Full | Nghiêng thân, squat | 13 | 5.103 | 99 % | 2,3° (4,6°) | 9,1° | 4,2 % (13,2 %) |
| Lite | Gối, chạy | 11 | 6.820 | 75 % | 11,9° (14,0°) | 35,9° | 41,5 % (48,9 %) |
| Lite | Hông, chạy | 11 | 7.140 | 80 % | 6,0° (7,5°) | 17,3° | 15,4 % (22,6 %) |
| Lite | Gối, squat | 13 | 9.236 | 89 % | 7,4° (8,5°) | 20,6° | 24,0 % (30,9 %) |
| Lite | Hông, squat | 13 | 9.191 | 89 % | 7,5° (8,4°) | 17,9° | 25,8 % (32,7 %) |

Mẫu độc lập là **số người**, không phải số góc: các hình liền nhau của một người gần như giống nhau. Phần không đo được trả về `null` kèm lý do, không bao giờ là 0.

**Theo góc quay, bản Full, phần để chỉnh** (phần để dành có dưới 5 người ở đa số ô):

| Góc | Chân | Quay ngang | Chếch nhiều |
|---|---|---|---|
| Gối, chạy | gần máy | 7,5° (19,8 % sai hơn 10°) | 7,4° (21,6 %) |
| Gối, chạy | xa máy | 10,5° (36,1 %) | 10,4° (42,7 %) |
| Hông, chạy | gần máy | 3,9° (4,8 %) | 3,5° (4,0 %) |
| Hông, chạy | xa máy | 5,0° (8,6 %) | 5,8° (17,7 %) |

Góc quay ở đây do ARTY tự nhận từ bề rộng của hông và vai so với thân (dưới 0,22 là ngang, 0,33–0,47 là chếch nhiều), không phải góc đặt máy. Nhìn từ trước hoặc sau chỉ có 1 người nên chưa kết luận được; P95 của gối ở đó vượt 100°.

Lệch gần như luôn về một phía: gối trông thẳng hơn thật 6–10°, vì điểm gối nằm quá cao trên đùi.

## Đã cân nhắc và không đưa vào app

| Cách | Vì sao không |
|---|---|
| Dời điểm khớp theo 5 con số học ở Prompt 18 | đưa gối về 3,7°/9,3°/4,2 %, nhưng học từ người dựng bằng máy. Chưa có gì cho thấy đúng với người thật |
| Từ chối thêm góc để số còn lại đẹp hơn | muốn xuống 4,2 % phải bỏ gần nửa số góc, vẫn chưa tới 2 %. Đạt mức bằng cách từ chối gần hết không phải là đúng hơn |
| Làm mượt theo thời gian | đã đo ở [Prompt 13](../prompt13-report.md) và [Prompt 14](../prompt14-report.md): One Euro trễ 42 ms, EMA trễ 68 ms ở chân đá. Theo bảng trên, trễ 33 ms đã là 25–38° ở gối. App tiếp tục không làm mượt |
| Huấn luyện hoặc đổi mô hình | ngoài phạm vi Prompt 19 |

## Dữ liệu có đáp án: tìm thêm một lần

Tìm ngày 01/01/2027, chỉ đọc trang mô tả, **không tải gì**.

| Nguồn | Kết quả |
|---|---|
| [BioCV](https://researchdata.bath.ac.uk/1258/) (ĐH Bath, [bài báo](https://pmc.ncbi.nlm.nih.gov/articles/PMC11604968/)) | **Hợp nhất từng thấy.** 15 người, 9 máy quay 200 hình/giây, marker, có chạy. Người tham gia đồng ý bằng văn bản cho đưa video vào bộ dữ liệu công khai. Nhưng phải gửi yêu cầu và chấp nhận điều khoản, và chỉ được dùng để kiểm và phát triển cách đo chuyển động. Việc này cần Owner đứng tên, nên Prompt 19 không dùng |
| [UCOPhyRehab++](https://zenodo.org/records/17935737) | giấy phép CC BY 4.0, nhưng không kèm video gốc và trang không nói về sự đồng ý của người tham gia |
| [MoVi](https://arxiv.org/abs/2003.01888) | không thấy giấy phép rõ trong kết quả tìm; chưa đọc tiếp |
| Nguồn đã xem ở Prompt 17, 18 | không đổi, xem [prompt17-report](../prompt17-report.md) và [sources.json](sources.json) |

Không có bộ nào đủ điều kiện để tự tải. Theo Prompt 19 mục 19C.4, phần này dừng ở đây.

## Còn mở

| Việc | Ai | Vì sao |
|---|---|---|
| Đo góc trên video người thật có đáp án | Owner xin BioCV, hoặc gán nhãn hai clip có giấy phép bằng công cụ đã có | chưa có con số nào về người thật |
| Đo lúc chạm bóng thật | cần video quay nhanh có bóng | mọi số ở trên dùng lúc cổ chân nhanh nhất |
