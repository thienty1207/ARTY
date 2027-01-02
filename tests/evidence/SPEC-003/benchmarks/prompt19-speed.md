# Prompt 19D: làm cho nhanh hơn

**Hai video nay xong sớm hơn 12 tới 28 % trên emulator**, chỉ nhờ vẽ lại màn hình đang đo ít hơn (S5). Bản thân bước đo thì **chưa nhanh hơn**: clip 60 giây vẫn mất 123 giây, và khoảng 174 giây khi máy ảo còn phải vẽ màn hình. Mục tiêu 90 giây **FAIL**. Bốn cách khác (S1–S4) không đạt tiêu chí đặt trước nên không có trong app.

Emulator Android 37, x86_64, 6 nhân, vẽ bằng bộ xử lý; bản profile; mô hình Full; clip dựng hình một người chạy, 30 hình/giây. **Điện thoại thật: NOT RUN**, nên các mục tiêu cho điện thoại chưa có câu trả lời. Tiêu chí được viết và commit trước khi sửa: [prompt19-speed-criteria.json](prompt19-speed-criteria.json).

## Bước đo, một video

Trung vị và khoảng của 3 lượt, không có màn hình.

| Clip | Prompt 18 | Bản cuối Prompt 19 | Mục tiêu |
|---|---:|---:|---|
| 5 s | 10,8 s | 11,2 s (10,9–11,2) | |
| 10 s | 20,0 s | 21,1 s (20,6–21,4) | |
| 30 s | 59,2 s | 61,7 s (60,2–61,8) | |
| 60 s | 121,3 s | 122,6 s (120,6–123,3) | ≤ 90 s: **FAIL**; ≤ 60 s: **FAIL** |

Chênh 1 tới 5 % so với Prompt 18 nằm trong dao động của máy: mã của bước này không đổi, và câu trả lời của cả ba lượt giống nhau tới từng bit (`answers_sha256`).

## Hai video, từ câu trả lời cuối tới màn hình kết quả

Đo trong app thật (`pose_trial_android.py pair`), tính từ lúc chạm vào câu trả lời cuối. Bản cũ và bản mới chạy xen kẽ. Trung vị và khoảng của 3 lượt:

| Hai clip | Trước S5 | Sau S5 | Chờ ít hơn | Khung vẽ |
|---|---:|---:|---:|---:|
| 2 × 5 s | 29,8 s (29,5–30,6) | 26,1 s (24,7–26,4) | 12 % | 441 → 221 |
| 2 × 10 s | 64,5 s (58,8–67,7) | 51,0 s (50,7–55,0) | 21 % | 785 → 347 |
| 2 × 30 s | 219 s (194–221) | 158 s (156–171) | 28 % | 2087 → 762 |
| 2 × 60 s | 457 s (một lượt) | 348 s (một lượt) | 24 % | 4025 → 1516 |

Mức 3 % đạt ở cả ba độ dài, và lượt chậm nhất của bản mới nhanh hơn lượt nhanh nhất của bản cũ: **PASS**. Cặp 60 giây chỉ có một lượt nên chỉ để tham khảo. Cặp 10 + 30 giây (bản cũ, phép đo cũ): 107 s.

**Trên điện thoại thật lợi ích có thể nhỏ hơn nhiều:** máy ảo vẽ bằng chính bộ xử lý đang đo, điện thoại vẽ bằng GPU. Lượt đo của bản cũ chậm dần theo thời gian, có lẽ vì laptop nóng lên; chạy xen kẽ để hai bản chịu như nhau.

**Phép đo đầu tiên sai và đã bỏ.** Phép thử tự vẽ 10 khung mỗi giây và không vẽ khung nào do app yêu cầu, nên không thể thấy S5 (chênh −4 %, −7 %; trượt tiêu chí). Đã sửa phép thử để vẽ đúng khi app yêu cầu, rồi đo lại với **cùng tiêu chí**. Cả hai lần đo đều nằm trong [prompt19-two-videos.json](prompt19-two-videos.json).

## Thời gian nằm ở đâu

| Khâu | Mỗi khung | Ghi chú |
|---|---:|---|
| Mô hình pose, kể cả cắt vùng | 48,6 ms | một vùng quanh người; cứ 125 ms thêm một vùng rộng. P95 88 ms là khung có hai vùng |
| Chờ khung kế tiếp: giải mã, đổi màu | 11,2 ms | |
| Lưới màu phần thân | 4,9 ms | |
| Theo người (Dart) | 2,3 ms | |
| **Cả khung** | **67,0 ms** | |
| Kênh gọi | 4 lượt, 38 KB | 4 tới 7 % thời gian, **đã nằm trong** ba dòng native ở trên |

| Ngoài vòng lặp | |
|---|---|
| Mở file | 0,4 s (clip 5–10 s) tới 1,1 s (60 s) |
| Mở file và thấy người đầu tiên, nạp mô hình | lần đầu sau khi mở app 1,5 s; các lần sau 0,9–1,0 s |
| Tính góc, giai đoạn | 0,02 s (clip 5 s) tới 0,33 s (60 s) |
| Bộ nhớ (RSS) | đỉnh 437 MB; sau khi đóng 331–379 MB |
| CPU | khoảng 2 nhân |
| Hủy tới lúc native đóng xong | 56–86 ms, 6 lượt; không phiên nào còn mở |

## Đã thử những gì

| Cách | Kết quả | Quyết định |
|---|---|---|
| S1: hỏi màu áo một lần cho mỗi người trong khung | nhanh hơn 2,3 % | gỡ: dưới mức 3 % đặt trước |
| S2: giải mã sẵn khung kế tiếp | nhanh thêm 1,6 % | gỡ: dưới 3 % |
| S3: hai mô hình cùng lúc cho hai vùng | **chậm hơn 15–18 %**, thêm 90 MB | gỡ: một mô hình đã dùng hết bộ xử lý |
| S4: bỏ bớt khung ở xa lúc chạm bóng | góc lúc chạy đà lệch tới 8°; đầu đoạn chạy đà lệch quá 67 ms ở 6/1.728 lượt so | không đưa vào app |
| **S5: màn hình đang đo đổi số nhiều nhất 4 lần mỗi giây**, thay vì mỗi khung | hai video xong sớm hơn 12–28 %, đạt tiêu chí | **đưa vào app**; khung đầu và khung cuối luôn hiện. Bỏ: gỡ một điều kiện trong `analysis_trial_controller.dart` |
| Một vùng thay vì hai (ROI thích ứng) | đã có sẵn: ba trên bốn khung chỉ nhìn một vùng. Bỏ nốt vùng rộng chỉ tiết kiệm khoảng 10 ms mỗi khung, mà đó là cách duy nhất thấy người khác đi tới | không thử: đổi an toàn lấy tốc độ, và vẫn không tới 90 s |
| Mô hình Lite | không nhanh hơn rõ ở đây (Prompt 18), lại kém chính xác hơn | giữ Full |

S1, S2, S3 cho câu trả lời giống hệt bản gốc. Mã nằm trong [prompt19-not-taken.patch](prompt19-not-taken.patch) để thử lại trên điện thoại, nơi kết quả có thể khác. Số đo: [prompt19-speed-steps.json](prompt19-speed-steps.json), [prompt19-sampling-kicks.json](prompt19-sampling-kicks.json).

**Vì sao không tới được 90 giây ở đây:** riêng mô hình cần 48 ms × 1.800 khung = 87 giây. Chỉ còn hai đường: nhìn ít khung hơn (S4, làm sai góc chạy đà), hoặc mô hình chạy nhanh hơn trên phần cứng khác.

## GPU của điện thoại

**NOT RUN**: không có thiết bị, và GPU giả của emulator không nói gì về điện thoại. Theo tài liệu chính thức (tra ngày 01/01/2027):

- Bật bằng `BaseOptions.Builder.setDelegate(Delegate.GPU)`; mặc định là CPU.
- Phải tạo và gọi mô hình trên **cùng một luồng**. Phiên đo của ARTY đã có một luồng riêng cho việc này.
- Máy không hỗ trợ thì lúc tạo sẽ báo lỗi; app phải tự quay về CPU.
- Chưa rõ: góc lệch bao nhiêu so với CPU, thời gian nạp, pin. Đây là ba thứ cần đo đầu tiên khi có điện thoại.
- Giấy phép: cùng thư viện MediaPipe (Apache 2.0). Có phải thêm gì vào gói cài hay không thì chưa kiểm.

Nguồn: [Pose Landmarker cho Android](https://ai.google.dev/edge/mediapipe/solutions/vision/pose_landmarker/android), mã mẫu `PoseLandmarkerHelper.kt` của Google.

## Chạy lại

Xem đầu file `tests/e2e/pose_trial_android.py`. Từng lượt: [prompt19-trial-emulator.json](prompt19-trial-emulator.json), [prompt19-two-videos.json](prompt19-two-videos.json).
