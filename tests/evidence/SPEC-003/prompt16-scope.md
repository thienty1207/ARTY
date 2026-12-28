# Prompt 16 · phạm vi Owner đã duyệt

Nguyên văn yêu cầu còn phải làm của Prompt 16, để phiên sau tiếp quản mà Owner không phải gửi lại. **Không phải nơi theo dõi tiến độ:** đã làm gì, còn gì và việc kế tiếp nằm ở [STATUS](../../../docs/STATUS.md) và [báo cáo Prompt 16](prompt16-report.md).

Đã bỏ mục 1 (rà soát đầu vào) và mục 4 (Phase 16A), xong ở phiên 16A. Chữ giữ nguyên, chỉ hạ cấp tiêu đề. Lời Owner mới nhất được ưu tiên khi mâu thuẫn.

| Phiên | Làm | Đọc trong file này |
|---|---|---|
| 16B | Phase 16B: nhãn người thực hiện, hợp đồng bộ dữ liệu, công cụ gán nhãn, so sánh, chỉ số | mục 0, 2, 3, 5, 15; phần của mục 8–14 chạm tới việc này |
| 16C | Phase 16C, 16D, 16E: prototype, benchmark, chuẩn bị pilot, kiểm thử cuối, báo cáo cuối | mục 0, 2, 3, 6, 7, 15; mục 8–14 |

Điều đã chốt ở 16A và ràng buộc 16B, 16C:

- Agent không mở dữ liệu người thật: [AGENTS §9](../../../AGENTS.md#9-dữ-liệu-người-thật), [các lớp bảo vệ](../../../docs/agents/data-privacy.md). Thử công cụ bằng clip tổng hợp hoặc có giấy phép, `--work-dir` là thư mục tạm.
- Phần nào của ADR-031 được duyệt: [bảng trong ADR](../../../docs/DECISIONS.md#adr-031).
- Quy định chuẩn bị clip, bước xác nhận và thư mục `arty-private` là của 16A; 16B sửa công cụ gán nhãn thì giữ nguyên các kiểm tra đó.

## 0. OWNER APPROVAL — QUYẾT ĐỊNH CHÍNH THỨC

Owner xác nhận các quyết định dưới đây.

### 0.1. Bảo vệ dữ liệu người thật

Owner đồng ý bổ sung quy tắc bảo vệ dữ liệu người thật vào cấu hình Claude Code của dự án ARTY.

Phạm vi áp dụng cho Orchestrator, toàn bộ subagent, Skills, MCP và các công cụ liên quan.

Không cho phép AI Coding Agent đọc nội dung video riêng tư, ảnh trích xuất, nhãn hoặc kết quả phân tích riêng tư của người tham gia.

Được phép chỉnh sửa cấu hình, hook, tài liệu và bộ kiểm thử thuộc repository ARTY để thực hiện nhiệm vụ này.

Không được tự thay đổi cấu hình global của máy, tài khoản Windows hoặc chính sách hệ điều hành ngoài phạm vi dự án.

### 0.2. ADR-031 — Subject Selection

Owner đồng ý với định hướng Option 3 trong ADR-031.

Người dùng sẽ có khả năng chỉ ra người thực hiện động tác trong video ở giai đoạn sản phẩm phù hợp.

Trong Prompt 16, Owner duyệt riêng các phạm vi sau.

- ADR-031(a) — Triển khai nhãn người thực hiện và bộ đánh giá tương ứng.
- ADR-031(b) — Triển khai công cụ đo, chuẩn bị quy trình và thử nghiệm độc lập bằng dữ liệu synthetic hoặc dữ liệu có quyền đã được dự án cho phép.
- Nghiên cứu prototype Option 3 độc lập với ứng dụng để đánh giá tính khả thi.
- Tiếp tục sử dụng Option 2 như một lớp kiểm tra chất lượng hỗ trợ.
- Tiếp tục hoàn thiện hướng dẫn quay theo Option 1 nếu cần.

ADR-031(b) trên video người thật chỉ được thực hiện khi đã có dữ liệu hợp lệ, sự đồng ý phù hợp và quy trình bảo vệ dữ liệu được xác nhận.

Chưa duyệt ADR-031(c).

Không tự triển khai giao diện chọn người trong ứng dụng Flutter.

Ghi rõ phạm vi được duyệt từng phần trong DECISIONS.md. Không tự chuyển toàn bộ ADR-031 thành Accepted nếu các phần còn lại chưa được phê duyệt.

### 0.3. Công nghệ và phạm vi

- Giữ nguyên kiến trúc hybrid, ưu tiên xử lý trên thiết bị theo ADR-010.
- Giữ nguyên Flutter, Dart, Kotlin, Python, FastAPI, PostgreSQL, Redis và Celery.
- Giữ nguyên MediaPipe Pose Landmarker và libyuv trong phạm vi đã được duyệt.
- Chưa triển khai Rust.
- Không thêm Rust dependency, Cargo, crate, FFI hoặc Rust prototype.
- Không tự chuyển sang model AI khác.
- Không tự thay đổi ngưỡng đánh giá production.
- Không tích hợp Gemini hoặc dịch vụ AI trả phí.
- Không triển khai backend upload video.
- Không thay đổi UI ứng dụng ARTY.
- Không triển khai SPEC-004.
- Không tự đánh dấu SPEC-003 là DONE.
- Không thay đổi các SPEC-001 và SPEC-002 đã nghiệm thu nếu không có regression được chứng minh.

Owner chưa phê duyệt mẫu đồng ý thu thập video người thật.

Không tự phê duyệt thay Owner.

## 2. SỬ DỤNG ĐỘI 7 AGENT HIỆN CÓ

Giữ nguyên đội hình đã thiết lập từ Prompt 13.5 và tối ưu tại Prompt 15A.

| Agent | Model | Effort |
|---|---|---|
| arty-orchestrator | Opus 5.6 | xhigh |
| arty-mobile-engineer | Sonnet 5.6 | high |
| arty-ai-vision-engineer | Opus 5.6 | high |
| arty-backend-engineer | Sonnet 5.6 | high |
| arty-qa-engineer | Sonnet 5.6 | high |
| arty-security-engineer | Opus 5.6 | high |
| arty-devops-engineer | Sonnet 5.6 | high |

Kiểm tra model và effort thực tế của phiên hiện tại.

Nếu cấu hình Git và runtime khác nhau, báo rõ. Không tuyên bố đúng chỉ vì file cấu hình đúng.

### Phân công

#### Orchestrator

- Điều phối toàn bộ Prompt 16.
- Quản lý phạm vi và thứ tự triển khai.
- Quản lý tài liệu, Git, CI và nghiệm thu.
- Chạy các lệnh dài theo quy trình Prompt 15A.
- Ngăn xung đột giữa các chuyên gia.

#### Security Engineer

- Chủ trì thiết kế và kiểm tra biện pháp bảo vệ dữ liệu.
- Rà soát cấu hình quyền, hook, MCP và dữ liệu tạm.
- Kiểm tra giới hạn thực tế của cơ chế bảo vệ.

#### AI & Computer Vision Engineer

- Chủ trì subject annotation, evaluation và prototype nghiên cứu.
- Chịu trách nhiệm về thuật toán, hình học, thời gian và chất lượng số đo.

#### QA Engineer

- Thiết kế test case độc lập.
- Kiểm chứng regression.
- Tính lại chỉ số benchmark bằng phương pháp độc lập.
- Kiểm tra false acceptance và false rejection.

#### DevOps Engineer

- Hỗ trợ môi trường thử nghiệm, Docker, CI, filesystem và cleanup.
- Chỉ được sửa trong phạm vi được giao.

Mobile Engineer và Backend Engineer chỉ được kích hoạt khi có công việc thực sự liên quan.

Không gọi đủ bảy agent cho có hình thức.

Tất cả agent giữ quyền sử dụng Graphify theo cấu hình đã chốt, nhưng chỉ sử dụng khi có giá trị thực tế và không đưa dữ liệu riêng tư vào graph.

### Quy tắc phối hợp

- Mỗi task có một implementation owner.
- Mỗi thời điểm chỉ một agent ghi vào checkout.
- Agent sửa lỗi không tự xác nhận độc lập chính lỗi mình vừa sửa.
- QA viết code thì Orchestrator hoặc chuyên gia khác phải kiểm chứng.
- Không cho subagent gọi subagent khác.
- Chỉ Orchestrator thao tác Git.
- Không thay đổi model hoặc effort để tiết kiệm quota khi chưa được Owner duyệt.

## 3. TỐI ƯU CONTEXT VÀ TOKEN

Prompt 15 đã có cải thiện nhưng còn tồn tại vấn đề context quá lớn.

Các số liệu Owner nhận được:

- Prompt 15A khoảng 0,64 triệu token mới.
- Prompt 15B khoảng 2,24 triệu.
- Prompt 15C khoảng 2,01 triệu.
- Theo báo cáo chat cuối, 9/11 lượt chuyên gia làm việc thực vẫn chạm khoảng 165 nghìn token và bị tóm tắt.
- Tỷ lệ token nạp lại của chuyên gia được báo cáo khoảng 33%.
- Cache hết hạn khi chuyên gia chờ công việc dài vẫn gây lãng phí.

Hãy xác minh các số liệu có thể xác minh. Phân biệt số liệu đã lưu trong Git với số liệu chỉ xuất hiện trong báo cáo chat.

Áp dụng ngay các nguyên tắc sau trong Prompt 16.

1. Một gói việc chỉ có một mục tiêu rõ ràng.
2. Giao danh sách file và phần cần đọc cụ thể.
3. Không yêu cầu từng chuyên gia đọc lại toàn bộ repository.
4. Ưu tiên tìm kiếm và đọc theo đoạn.
5. Hướng tới dưới 100.000 token context cho mỗi gói chuyên gia.
6. Chủ động bàn giao trước khi context quá lớn nếu có thể đo được.
7. Không giữ chuyên gia chờ những lệnh dài không cần thiết.
8. Orchestrator chạy lệnh dự kiến kéo dài trên khoảng bốn phút.
9. Chỉ resume chuyên gia khi cùng phạm vi, context còn phù hợp và việc tiếp tục có lợi.
10. Không bỏ kiểm thử bắt buộc để đạt mục tiêu tiết kiệm token.
11. Không tăng cache TTL hoặc thay đổi cấu hình chi phí nếu chưa có bằng chứng và phê duyệt.
12. Không đo hiệu quả bằng cách so trực tiếp tổng token của hai prompt khác khối lượng.

Theo dõi bằng công cụ hiện tại:

- Token mới.
- Token nạp lại.
- Cache read.
- Context cao nhất.
- Số lần compact.
- Số lượt gọi agent.
- Thời gian chờ.
- Những gói vượt mục tiêu và nguyên nhân.

Không đọc transcript thô chứa dữ liệu người thật để lập báo cáo. Chỉ sử dụng thông tin thống kê đã được kiểm soát.

## PHASE 16B — SUBJECT ANNOTATION & EVALUATION

## 5. GIẢI QUYẾT NỀN TẢNG CỦA P14-22

Đây là phần việc chính về AI của Prompt 16.

Baseline Prompt 15C:

- MediaPipe Lite đã chạy 203 trường hợp từ ba cảnh có giấy phép.
- Full đã chạy 35 trường hợp chọn trước.
- 73 trường hợp bám sai người thuộc tập đánh giá liên quan.
- Engine hiện tại vẫn trả số đo trong 49/73 trường hợp.
- Khi thêm bộ kiểm tra thử nghiệm vẫn trả số đo trong 34/73 trường hợp.
- 11/56 trường hợp bám ổn định một người sai gần suốt clip.
- 10/11 trường hợp đó vẫn lọt qua bộ kiểm tra.
- Hai trường hợp đổi người bằng cỡ ở khoảng cách gần vẫn lọt.
- 10/15 trường hợp đúng người ở nhóm quay xa bị giữ lại, dù chính engine cũng chưa có số đo ở 10 trường hợp đó.
- Chưa có nhãn người thực hiện trên video người thật.

Không sử dụng các tỷ lệ trên để công bố độ chính xác thực tế.

### B1. Xác minh baseline trước khi sửa

Đọc và đối chiếu:

- `tests/evidence/SPEC-003/subject/prompt15-criteria.json`
- `tests/evidence/SPEC-003/subject/prompt15-criteria-video.json`
- `tests/evidence/SPEC-003/subject/prompt15-subject.md`
- `tests/evidence/SPEC-003/subject/prompt15-video.json`
- `backend/app/tools/subject_check.py`
- Mã tạo dữ liệu và đánh giá liên quan.
- ADR-031.

Lưu ý phần mô tả ADR-031 còn nhắc tới subject_check v0, trong khi bản hiện hành đã lên v1.

Làm rõ lịch sử và kết quả hai phiên bản, giữ nguyên bằng chứng cũ.

Tính lại các số chính từ dữ liệu tổng hợp đã được phép dùng.

Xác minh riêng sự khác biệt giữa hai nhóm cùng có 73 clip trong báo cáo Prompt 15.

Không đếm lẫn nhóm không có khung hình một người với nhóm xác định bám sai người.

### B2. Mở rộng hợp đồng evaluation dataset

Hiện tại:

`arty.evaluation_dataset` schema_version 2.

Triển khai khả năng lưu subject annotation tùy chọn.

Đánh giá phương án mở rộng tương thích hoặc nâng lên schema_version 3.

Chọn phương án có cơ sở kỹ thuật rõ ràng và ghi lại quyết định.

Yêu cầu bắt buộc:

- Mọi dataset v2 hợp lệ đang dùng vẫn đọc được.
- Không tự sửa dữ liệu cũ để test qua.
- Không tạo nhãn giả cho tài liệu cũ.
- Dataset thiếu subject annotation vẫn được đánh giá ở các chỉ số hiện có.
- Subject metrics khi thiếu nhãn phải trả NOT EVALUATED hoặc unknown kèm lý do.
- Không tự phục hồi schema v1 đã bị loại nếu chưa có yêu cầu.
- Cập nhật đúng bộ sinh schema và fixture hiện tại.
- Không sửa tay các file được sinh tự động.

Đánh giá các trường cần thiết cho mỗi subject annotation:

- Clip ID.
- Timestamp theo PTS.
- Bounding box hoặc vùng người thực hiện.
- Hệ tọa độ.
- Kích thước ảnh hiển thị.
- Orientation.
- Visibility.
- Occlusion.
- Truncation khi người ra ngoài khung.
- Uncertainty.
- Trạng thái không xác định.
- Nguồn nhãn.
- Phiên bản phương pháp.
- Tham chiếu lần gán nhãn phù hợp.

Chỉ lưu trường thực sự cần thiết.

Không lưu tên thật, danh tính cầu thủ hoặc dữ liệu nhận diện khuôn mặt.

Không dùng face recognition.

### B3. Mở rộng công cụ annotation nội bộ

Được phép thay đổi giao diện công cụ annotation nội bộ.

Không thay đổi giao diện ứng dụng Flutter.

Nghiên cứu và triển khai trên công cụ hiện có:

- `backend/app/tools/annotation/`
- `backend/app/tools/annotation/static/`
- `scripts/prepare_annotation.py`
- `backend/app/tools/dataset.py`
- Những file liên quan cần thiết.

Người gán nhãn cần có thể:

1. Mở clip được phép dùng.
2. Chọn khung hình theo PTS thực.
3. Vẽ khung quanh người thực hiện.
4. Di chuyển và thay đổi kích thước vùng đã chọn.
5. Xóa hoặc tạo lại vùng chọn.
6. Đánh dấu không nhìn thấy người thực hiện.
7. Đánh dấu bị che khuất hoặc ra khỏi khung.
8. Ghi độ bất định khi cần.
9. Đánh dấu tại nhiều thời điểm trong cùng clip.
10. Undo, lưu nháp và tiếp tục.
11. Kiểm tra dữ liệu trước khi xuất.
12. Xuất dữ liệu tương thích với hợp đồng mới.

Không hiển thị dự đoán của engine cho người đang tạo ground truth độc lập.

Không để annotator B nhìn thấy nhãn annotator A.

Không dùng model prediction làm human annotation.

Kiểm tra bằng trình duyệt thật với dữ liệu synthetic.

Chụp ảnh thật của công cụ với dữ liệu thử an toàn làm bằng chứng.

### B4. Geometry & Coordinate Integrity

Xử lý chính xác:

- Source dimensions.
- Display dimensions.
- Rotation 0°, 90°, 180°, 270°.
- Landscape và portrait.
- Aspect ratio.
- Letterbox.
- Cropping.
- Resize.
- CSS scaling và device pixel ratio nếu liên quan.
- Bounding box bị cắt ở biên.
- Người chỉ xuất hiện một phần.
- Người biến mất khỏi khung.
- Video có VFR.
- Timestamp không liên tục.
- Frame bị thiếu.
- Hai người đứng sát hoặc chồng lên nhau.

Quy định rõ hệ tọa độ chuẩn dùng để lưu nhãn.

Kiểm tra phép biến đổi hai chiều giữa tọa độ người dùng chọn, khung hình hiển thị và tọa độ dùng để đánh giá.

Viết test round-trip có sai số được giải thích.

Từ chối dữ liệu vô nghĩa, NaN, Infinity, vùng có diện tích bằng 0, timestamp không hợp lệ, nhãn mâu thuẫn và dữ liệu sai clip.

Không im lặng sửa một annotation sai thành annotation có vẻ hợp lệ.

### B5. Independent annotation comparison

Mở rộng công cụ compare để hỗ trợ nhãn người thực hiện.

Phải bảo toàn các sửa lỗi W26, W27, W28 và P15-03 đến P15-08.

Kiểm tra:

- Hai người đánh dấu cùng vùng.
- Hai người đánh dấu hai người khác nhau.
- Hai vùng chỉ giao nhau một phần.
- Chênh timestamp.
- Khác cách đánh dấu occlusion.
- Một người đánh dấu unknown.
- Một bên thiếu nhãn.
- Hai nhãn trùng thời điểm.
- Đảo thứ tự annotator A và B.
- Bản xuất cũ và bản xuất mới.
- Bản xuất đã bị sửa không nhất quán.
- Hai clip hoặc phiên khác nhau.
- Phiên bản schema khác nhau.

Kết quả phải có tính đối xứng khi đổi thứ tự đầu vào.

Tình huống chưa có đủ bằng chứng phải trả trạng thái phù hợp như disputed hoặc insufficient data.

Không tự động chọn nhãn thuận lợi hơn cho model.

Không tự chuyển nhãn disputed thành ground truth đã xác nhận.

### B6. Subject evaluation metrics

Triển khai bộ đánh giá có thể tính riêng các chỉ số sau khi có ground truth hợp lệ.

- Correct subject tracking.
- Wrong subject tracking.
- Wrong subject accepted.
- Wrong subject withheld.
- Correct subject rejected.
- Subject switch count.
- Lost tracking.
- Unknown / abstention.
- Subject coverage.
- Tracking consistency.
- Reacquisition sau khi bị che hoặc mất dấu, nếu đo được.

Tách riêng:

- Frame-level metrics.
- Clip-level metrics.
- Independent shot-level metrics.

Mỗi chỉ số cần có:

- Định nghĩa chính xác.
- Tử số.
- Mẫu số.
- Đơn vị.
- Điều kiện áp dụng.
- Điều kiện loại mẫu.
- Phiên bản phương pháp.
- Giới hạn diễn giải.

Đề xuất và so sánh phương pháp hình học phù hợp, có thể gồm IoU, khoảng cách tâm đã chuẩn hóa và độ phù hợp của landmark với vùng người được gán nhãn.

Không mặc định một bounding box có IoU cao đồng nghĩa với đúng người trong mọi tình huống.

Không dùng landmark thiếu độ tin cậy như bằng chứng đầy đủ.

Không tự đặt ngưỡng production.

Nếu chỉ có nhãn tại một số khung hình, chỉ đánh giá các khung hoặc khoảng thời gian có căn cứ. Không nội suy thành ground truth cho toàn clip.

Nếu mẫu số bằng 0, trả null hoặc NOT EVALUATED kèm lý do.

Không biến unknown thành 0% accuracy.

### B7. Data leakage & statistical integrity

Phân biệt:

- Synthetic fixtures.
- Simulated video compositions.
- Licensed original footage.
- Human-annotated footage.
- Coach-reviewed footage.

Không cộng nhiều bản cắt của cùng một cú sút thành nhiều cú sút độc lập.

Bổ sung hoặc hoàn thiện cơ chế nhận dạng nhóm nguồn độc lập nếu cần thiết.

Tách dữ liệu phát triển thuật toán và dữ liệu giữ riêng để đánh giá.

Các biến thể của cùng cảnh quay phải thuộc cùng nhóm khi chia tập.

Nếu dữ liệu hiện tại quá ít để có holdout hợp lệ, ghi rõ giới hạn.

Không tuyên bố đã có holdout độc lập khi thực tế các cảnh gốc từng được dùng để phát triển thuật toán.

Giữ nguyên yêu cầu báo cáo hạn chế khi dưới 20 cú sút độc lập.

Không công bố accuracy ngoài đời khi chưa có human annotation.

## PHASE 16C — SUBJECT SELECTION RESEARCH

## 6. NGHIÊN CỨU GIẢI PHÁP BÁM ĐÚNG NGƯỜI

Đây là prototype nghiên cứu độc lập theo định hướng ADR-031 Option 3.

Không gắn vào production pipeline.

Không thay đổi giao diện Flutter.

Không thay đổi output mặc định của engine.

### C1. Thiết kế prototype

Mô phỏng trường hợp người dùng chỉ ra người thực hiện ở một khung hình ban đầu.

Cho phép thử nghiệm đầu vào dưới dạng:

- Một điểm người dùng chạm.
- Một vùng bounding box do người dùng xác nhận.

Tách dữ liệu khởi tạo subject selection khỏi dữ liệu ground truth dùng để chấm.

Không sử dụng nhãn của các khung hình tương lai để giúp tracker biết đáp án.

Không dùng ground truth toàn clip để tạo kết quả đẹp giả tạo.

Đánh giá các phương án:

1. MediaPipe hiện tại trên toàn khung.
2. MediaPipe kết hợp subject_check v1.
3. MediaPipe với vùng quan tâm do người dùng chọn.
4. Vùng quan tâm kết hợp kiểm tra liên tục và cơ chế từ chối khi mất dấu.

Không bắt buộc triển khai mọi biến thể nếu có lý do kỹ thuật rõ ràng, nhưng tối thiểu phải có baseline và phương án có subject selection để đối chiếu khi khả thi.

### C2. Ưu tiên công nghệ có sẵn

Trước khi thêm dependency, kiểm tra khả năng sử dụng:

- MediaPipe hiện tại.
- PyAV.
- NumPy.
- OpenCV đã có trong nhóm dependency phù hợp.
- Các hàm hình học và xử lý thời gian hiện có.

Xem xét:

- ROI cropping.
- Bounding box tracking.
- Landmark-based continuity.
- Optical flow nếu có cơ sở và phù hợp.
- Motion prediction đơn giản.
- Adaptive ROI.
- Confidence-aware tracking.
- Conservative reacquisition.

Không triển khai tất cả chỉ vì chúng được liệt kê.

Chọn phương pháp đơn giản nhất có thể kiểm chứng được.

Không cài thêm model lớn hoặc trọng số chưa được duyệt.

Không tích hợp YOLO, ReID, face recognition, ByteTrack hay model mới trong Prompt 16 nếu chưa có quyết định riêng.

Không triển khai Rust.

### C3. Nguyên tắc bắt buộc của tracker

Khi confidence không đủ hoặc mất người thực hiện:

- Không tự chuyển sang người khác chỉ vì người đó lớn hơn.
- Không tiếp tục tính góc từ người chưa được xác nhận.
- Không dùng pose cuối cùng để tạo số đo giả.
- Trả unknown, lost hoặc trạng thái tương đương kèm lý do.
- Quy định rõ điều kiện được phép bắt lại người thực hiện.
- Không tự nhận đã bắt lại đúng người khi thiếu bằng chứng.

Khi crop hoặc resize:

- Bảo toàn PTS.
- Bảo toàn tỷ lệ ảnh cần thiết.
- Có phép ánh xạ landmark về đúng tọa độ gốc.
- Kiểm tra ảnh hưởng lên góc khớp.
- Không dùng tọa độ crop như tọa độ toàn ảnh.
- Đánh giá khả năng mất tay, chân hoặc khớp ở biên ROI.

### C4. Scenario matrix

Tạo kế hoạch kiểm thử trước khi xem kết quả mới.

Tối thiểu bao gồm:

- Một người đứng giữa khung.
- Một người ở xa.
- Hai người bằng kích thước.
- Người khác gần camera hơn.
- Người khác lớn gấp đôi.
- Người khác đứng yên.
- Người khác di chuyển ngang.
- Người khác che người thực hiện.
- Hai người đi cắt nhau.
- Hai người thay đổi vị trí.
- Người thực hiện ra khỏi khung.
- Người thực hiện trở lại.
- Mất dấu trong thời gian ngắn.
- Mất dấu trong thời gian dài.
- Chuyển động nhanh.
- Motion blur.
- Camera rung.
- Người thực hiện bị cắt chân.
- Hai người có vùng bao chồng lấn.
- Người dùng chọn vùng không chính xác.
- Người dùng chạm vào vùng trống.
- Người dùng chọn nhầm người.
- Clip portrait, landscape, xoay và VFR.

Ưu tiên tái sử dụng bộ dữ liệu Prompt 15 và tạo thêm dữ liệu synthetic có lý do cụ thể.

Không tạo hàng nghìn clip gây đầy ổ đĩa chỉ để tăng số lượng test.

Quản lý dữ liệu trung gian theo vòng đời và giới hạn dung lượng.

### C5. Benchmark bắt buộc

Đối chiếu các phương án trên cùng điều kiện.

Ghi rõ:

- Model.
- Phiên bản.
- Decoder.
- Thiết bị và CPU.
- Số khung.
- Kích thước ảnh.
- Số lần chạy.
- Phương pháp chọn mẫu.
- Thời gian khởi tạo.
- Thời gian giải mã.
- Thời gian chuẩn bị ROI.
- Thời gian inference.
- Thời gian tracking.
- Thời gian kiểm tra chất lượng.
- Tổng thời gian.
- Peak memory nếu đo được.

So sánh tối thiểu:

| Chỉ số | Baseline | Subject check v1 | Selection prototype |
|---|---|---|---|
| Wrong subject accepted | | | |
| Correct subject retained | | | |
| False rejection | | | |
| Subject switch | | | |
| Lost tracking | | | |
| Unknown | | | |
| Pose coverage | | | |
| Total inference time | | | |
| Additional overhead | | | |
| Peak memory | | | |

Bảng trên là yêu cầu báo cáo. Không điền số nếu chưa đo được.

Không chấp nhận phương pháp có vẻ tốt hơn chỉ vì nó từ chối gần như toàn bộ video.

Phải đánh giá đồng thời các trường hợp đúng người được giữ lại và sai người bị loại.

### C6. Quyết định sau nghiên cứu

Kết luận bằng một trong các trạng thái sau:

- PROMISING — NEEDS REAL-WORLD VALIDATION.
- INCONCLUSIVE — INSUFFICIENT DATA.
- REJECT CURRENT APPROACH.
- BLOCKED — MISSING TECHNICAL DEPENDENCY.

Nếu prototype có kết quả tốt trên mô phỏng:

- Giữ prototype trong khu vực nghiên cứu hoặc tooling độc lập.
- Viết đề xuất bước tiếp theo.
- Nêu chi phí tích hợp Flutter/native.
- Ghi rõ điều kiện cần đạt trước khi tích hợp.
- Không tự bật mặc định.

Nếu prototype thất bại:

- Phân tích nguyên nhân thất bại.
- Phân biệt lỗi model, decoder, ROI, tracking, dữ liệu và phép đo.
- Đề xuất phương án tiếp theo có căn cứ.
- Không tự chuyển sang Rust hoặc model khác.

## PHASE 16D — DATA PILOT READINESS

## 7. CHUẨN BỊ CHO VIDEO NGƯỜI THẬT

Hoàn thiện tài liệu và công cụ để Owner có thể thực hiện pilot sau khi duyệt riêng.

Rà soát:

- `tests/fixtures/football/PILOT-GUIDE.md`
- `tests/fixtures/football/CONSENT-FORM.md`
- `tests/fixtures/football/ACCURACY-REPORT-TEMPLATE.md`
- Hướng dẫn sử dụng annotation tool.
- Hướng dẫn chạy evaluation.
- Quy trình nhận diện và xử lý disputed annotations.
- Quy trình rút lại đồng ý và xóa dữ liệu.

Bổ sung hướng dẫn gán nhãn người thực hiện theo ADR-031(a).

Làm rõ:

- Cách chọn vùng người thực hiện.
- Các thời điểm cần đánh dấu.
- Cách ghi nhận người bị che.
- Cách ghi nhận người ra khỏi khung.
- Cách xử lý nhiều người.
- Cách xử lý khi không chắc chắn.
- Cách đánh dấu sự kiện chuyển người.
- Cách xác định cú sút độc lập.
- Cách phân biệt mốc chạm bóng và mốc kết thúc vung chân.

Giải quyết sự khác biệt định nghĩa hiện tại:

Engine có thể sử dụng thời điểm cổ chân nhanh nhất để xác định kết thúc một pha, trong khi người gán nhãn có thể sử dụng thời điểm chạm bóng.

Không gộp hai định nghĩa thành cùng một đáp án nếu chưa có cơ sở.

Không tự thay đổi thuật toán chia pha production.

Đề xuất cách đánh giá riêng hoặc quy ước cần HLV phê duyệt.

Kiểm thử toàn bộ quy trình bằng fixture synthetic an toàn, từ chuẩn bị clip đến xuất báo cáo.

Không sử dụng:

- Video riêng tư.
- 11 video ứng viên chưa được duyệt.
- Năm clip trận đấu đã bị loại.
- Video người nổi tiếng.
- Video chưa rõ giấy phép hoặc consent.

Không tự thu thập video trên Internet.

Nếu cần quyết định của Owner, tổng hợp thành danh sách ngắn ở báo cáo cuối.

## PHASE 16E — TESTING, QA & REGRESSION

## 8. TESTING STRATEGY

Mọi sửa lỗi phải có bằng chứng tái hiện trước khi sửa nếu có thể.

Áp dụng quy trình:

1. Xác định nguyên nhân.
2. Viết regression test.
3. Xác nhận test thất bại trên phiên bản chưa sửa.
4. Triển khai thay đổi nhỏ nhất phù hợp.
5. Chạy test liên quan.
6. Chạy regression suite rộng hơn.
7. QA kiểm chứng độc lập.
8. Lưu bằng chứng.

Không sửa expected output chỉ để test pass.

Không xóa fixture cũ để che regression.

Không giảm ngưỡng kiểm tra nếu chưa có lý do và phê duyệt phù hợp.

### Test tối thiểu

#### Data privacy

- Permission rules.
- Agent configuration.
- Hook regression.
- Synthetic private data isolation.
- Positive control với source và fixture công khai.
- Docker build context.
- Git ignore và artifact hygiene.
- Log redaction.
- Runtime verification trong phạm vi có thể kiểm chứng.

#### Dataset và annotation

- Backward compatibility v2.
- Subject annotation hợp lệ.
- Subject annotation thiếu.
- Geometry validation.
- Orientation và coordinate transformation.
- Serialization/deserialization.
- Round-trip.
- Partial annotation.
- Disputed labels.
- Unknown handling.
- Independent comparison.
- Duplicate detection.
- Tampered synthetic input.
- Old export.
- Frame alignment.
- Regression W25–W29.
- Regression P14-19 và P14-20.
- Regression P15-01 đến P15-17 trong phạm vi liên quan.

#### Subject tracking

- Đúng người.
- Sai người.
- Nhiều người.
- Che khuất.
- Mất dấu.
- Đổi người.
- Người thực hiện quá nhỏ.
- ROI invalid.
- Wrong initial selection.
- VFR.
- Rotation.
- No pose.
- Insufficient data.
- Cancellation.
- Resource cleanup.
- Deterministic repeatability khi phù hợp.

#### Project quality gates

Chạy đúng lệnh trong README, CI và tài liệu hiện tại.

Bao gồm khi áp dụng:

- Ruff.
- Ruff format check.
- Pyright.
- Pytest.
- Backend không có NumPy.
- Backend có NumPy.
- Backend Linux disposable test stack.
- Backend integration tests.
- Test isolation.
- Agent configuration tests.
- Node harness.
- Python harness.
- Documentation consistency.
- Flutter analyze.
- Flutter test.
- Kiểm thử trình duyệt thật với annotation tool.

Kiểm tra môi trường Linux trước khi push các thay đổi liên quan Docker, fixture hoặc backend để tránh lặp lại sự cố CI tại commit `092510e`.

Nếu Docker chưa chạy, kiểm tra khả năng sử dụng môi trường hiện tại trước khi kết luận BLOCKED. Không tự sửa cấu hình máy hay làm mất dữ liệu.

Không bắt buộc chạy lại Android benchmark nếu không có thay đổi ảnh hưởng native hoặc pipeline Android.

Nếu không chạy, ghi NOT RUN và giải thích.

Không yêu cầu Owner test qua LAN.

Không coi Flutter Web là kiểm thử tương đương Android native.

## 9. PERFORMANCE & RUST DECISION

Giữ nguyên nguyên tắc ADR-022.

Baseline tham khảo:

- MediaPipe inference khoảng 64,2%.
- Android decode khoảng 27,3%.
- Chuyển màu và sao chép khoảng 5,2%.
- Phần ARTY tự kiểm soát được ước tính tối đa khoảng 6%.
- Clip 60 giây, Lite + libyuv khoảng 77,043 giây trên emulator ở Prompt 14.
- Engine Dart khoảng 0,29 giây trên emulator trong phép đo riêng.
- Prompt 15 tăng khoảng 38 ms khi đọc kết quả 1.800 khung trên laptop.

Không trộn các phép đo khác thiết bị hoặc khác phạm vi.

Đo riêng chi phí của:

- Subject annotation validation.
- Subject evaluation.
- ROI selection.
- Tracking.
- Coordinate transformation.
- Confidence checks.
- Subject quality checks.

Nếu phát hiện phần mã do ARTY kiểm soát chiếm từ khoảng 15–20% tổng thời gian, phân tích bằng số liệu và đề xuất nghiên cứu riêng.

Chỉ báo cáo một trong các kết luận:

- KEEP CURRENT STACK.
- MORE PROFILING REQUIRED.
- CONSIDER RUST SPIKE IN A FUTURE PROMPT.

Dù kết quả thế nào, Prompt 16 không được triển khai Rust.

## 10. DOCUMENTATION & PROJECT GOVERNANCE

Sau khi hoàn thành, cập nhật đầy đủ các file Markdown liên quan.

Bắt buộc rà soát:

- `docs/STATUS.md`
- `docs/DECISIONS.md`
- `docs/ARCHITECTURE.md`
- `docs/CONVENTIONS.md`
- `docs/specs/SPEC-003-POSE-MOTION.md`
- `docs/agents/multi-agent.md`
- `docs/agents/developer-tooling.md`
- `AGENTS.md`
- `CLAUDE.md`
- `README.md`
- `tests/evidence/SPEC-003/README.md`
- `tests/fixtures/football/README.md`
- `tests/fixtures/football/PILOT-GUIDE.md`
- `tests/fixtures/football/CONSENT-FORM.md`
- `tests/fixtures/football/ACCURACY-REPORT-TEMPLATE.md`

Chỉ sửa file khi nội dung thực sự cần thay đổi.

Không tạo diff vô nghĩa để thể hiện đã cập nhật tài liệu.

Tạo báo cáo evidence theo quy ước hiện có, ưu tiên:

`tests/evidence/SPEC-003/prompt16-report.md`

Các bằng chứng chi tiết có thể chia theo nhóm security, annotation, subject evaluation, benchmark và QA khi cần thiết.

Cập nhật Handoff log sau mỗi phiên theo AGENTS.md.

Ghi đầy đủ:

- Baseline.
- Commit.
- Những file được tạo, sửa, đổi tên hoặc xóa.
- Lý do từng nhóm thay đổi.
- Tests và kết quả.
- Phạm vi chưa kiểm thử.
- Blockers.
- Unknowns.
- Quyết định còn chờ Owner.
- Next action.
- Git và CI.
- Disk cleanup.

Không ghi dữ liệu riêng tư, username máy, secrets, raw video, raw annotation hoặc đường dẫn cá nhân vào Git.

Ghi nhận bàn giao từ Codex về hai tài liệu ngoài repository, nếu nhật ký chưa có:

- `ARTY_Product_and_Business_Overview_v2.1.pdf` — báo cáo quản trị 24 trang, cập nhật đến Prompt 15C.
- `ARTY_Technical_Architecture_and_Engineering_Report_v2.1.pdf` — báo cáo kỹ thuật 46 trang, cập nhật đến Prompt 15C.

Hai tài liệu nằm tại thư mục cha của checkout trên máy Owner, ngoài Git. Codex đã kiểm tra bố cục, mục lục và sơ đồ.

Chỉ ghi nhận bàn giao bằng tên file và mục đích. Không cần mở, sửa, di chuyển, sao chép hoặc đưa hai PDF này lên GitHub.

Không tự thay đổi trạng thái phê duyệt giao diện.

Không tự chuyển SPEC-003 sang DONE.

Không chuyển SPEC-004 sang IN_PROGRESS.

## 11. DISK MANAGEMENT

Tuân thủ AGENTS.md mục 8.

Đặc biệt lưu ý lịch sử ổ C từng gần hết dung lượng.

Trước khi tạo dữ liệu benchmark:

- Kiểm tra dung lượng ổ C và ổ chứa workspace.
- Ước lượng dung lượng cần dùng.
- Ưu tiên vị trí tạm phù hợp trên ổ D khi khả thi.
- Giới hạn số dữ liệu trung gian tồn tại cùng lúc.
- Không giữ video dựng không cần thiết.

Sau mỗi phiên thực hiện quy trình cleanup của dự án.

Lưu ý lệnh compact Docker đúng có cả:

`scripts\\cleanup_disk.ps1 -CompactDocker -AcceptDockerRestart`

Chỉ sử dụng theo điều kiện đã được duyệt và quy trình trong repository.

Nếu cần UAC mà không thực hiện được, ghi BLOCKED riêng cho bước đó.

Không xóa:

- Docker volume có dữ liệu.
- Database dev.
- Fixture cần giữ.
- Dữ liệu người thật.
- Annotation.
- Evidence cần thiết.
- File chưa commit của Owner.
- PDF báo cáo.
- Stash.

Không xóa dữ liệu benchmark duy nhất cần để thực hiện kiểm toán lại mà chưa xác định cách bảo toàn bằng chứng tối thiểu.

Báo cáo dung lượng trước và sau.

## 12. SESSION MANAGEMENT

Prompt 16 có khối lượng lớn. Chủ động chia phiên để tránh tiêu tốn context và quota không cần thiết.

Khuyến nghị:

### Session 16A

- Repository audit.
- Agent security.
- Data inventory.
- Permission hardening.
- Privacy regression tests.
- Runtime verification.
- Documentation.
- Commit, push và CI.

### Session 16B

- Subject annotation.
- Dataset contract.
- Annotation tool.
- Comparison.
- Evaluation metrics.
- Regression tests.
- Documentation.
- Commit, push và CI.

### Session 16C

- Subject selection prototype.
- Benchmark.
- Independent QA.
- Pilot readiness.
- Tổng hợp kết quả.
- Documentation.
- Commit, push và CI cuối.

Có thể chia nhỏ thêm khi có lý do thực tế.

Không gộp toàn bộ vào một context khổng lồ.

Nếu cần phiên mới để nạp cấu hình permission hoặc agent, hoàn thành bàn giao và yêu cầu Owner mở phiên mới đúng lúc.

Cuối mỗi phiên ghi rõ câu lệnh hoặc đoạn nhắc ngắn nhất để Owner tiếp tục từ đúng checkpoint, không cần dán lại toàn bộ Prompt 16.

Không yêu cầu Owner duyệt lại những phần đã được phê duyệt trong prompt này.

Nếu gần hết hạn mức:

- Không mở thêm công việc lớn.
- Hoàn thành phần đang kiểm thử nếu có thể.
- Ghi checkpoint rõ ràng.
- Bảo toàn thay đổi.
- Không đánh dấu phần chưa làm là hoàn thành.

## 13. GIT, GITHUB & CI

Owner cho phép commit và push các thay đổi thuộc Prompt 16 lên `origin/main` theo quy trình hiện tại.

Thực hiện:

1. Kiểm tra Git diff.
2. Kiểm tra staged và untracked files.
3. Kiểm tra không có dữ liệu người thật hoặc nội dung nhạy cảm.
4. Kiểm tra không có artifact nặng ngoài ý muốn.
5. Chạy test liên quan.
6. Cập nhật STATUS và Handoff log.
7. Commit theo từng nhóm thay đổi hợp lý.
8. Push lên GitHub.
9. Xác minh remote HEAD đúng commit.
10. Theo dõi GitHub Actions của chính commit đó.
11. Nếu CI đỏ do thay đổi của mình, điều tra và sửa nguyên nhân.
12. Chạy lại test liên quan.
13. Push bản sửa và kiểm tra CI mới.
14. Chỉ báo CI xanh khi đã xác minh kết quả thực tế.

Không force push.

Không rewrite Git history.

Không vô hiệu hóa CI.

Không bỏ test để qua CI.

Không thay đổi branch protection.

Không commit secret hoặc file cấu hình cá nhân.

Không deploy.

## 14. FINAL REPORT

Báo cáo cuối bằng tiếng Việt, rõ ràng, trung thực, tối đa khoảng một trang trong chat. Báo cáo chi tiết nằm trong evidence.

Phải có các mục sau.

### A. Executive summary

- Prompt 16 đã hoàn thành đến đâu?
- SPEC-003 hiện ở trạng thái nào?
- P14-22 đã giải quyết được phần nào?
- Có đủ điều kiện mở SPEC-004 chưa?
- Có thay đổi model, UI, thuật toán hoặc contract nào không?

### B. Data privacy

- Agent đã bị chặn đọc dữ liệu nào?
- Những biện pháp nào đã được triển khai?
- Những lớp nào đã kiểm thử runtime?
- Những đường truy cập nào còn tồn tại?
- Có đủ điều kiện nhận dữ liệu người thật chưa?

### C. Subject annotation

- Schema thay đổi thế nào?
- Dataset v2 còn tương thích không?
- Annotation tool làm được gì mới?
- Hai người gán nhãn có thể làm độc lập không?
- Đã có nhãn người thật chưa?

### D. AI & Computer Vision

- Mô tả phương pháp đã thử.
- Bảng so sánh trước và sau.
- Các trường hợp cải thiện.
- Các trường hợp còn thất bại.
- False acceptance.
- False rejection.
- Unknown.
- Khả năng bám nhầm người.
- Giới hạn của kết quả thử nghiệm.

### E. Performance

- Thời gian từng khâu.
- RAM nếu đo được.
- Chi phí bổ sung của tracker.
- Bottleneck hiện tại.
- Kết luận về Rust.

### F. Multi-agent efficiency

- Agent nào được gọi.
- Model và effort thực tế.
- Skill và MCP thực sự được sử dụng.
- Token mới.
- Token nạp lại.
- Context cao nhất.
- Compact count.
- Những gói việc vượt mục tiêu.
- Đề xuất tối ưu tiếp theo nếu có bằng chứng.

### G. Testing

Bảng PASS / FAIL / SKIP / NOT RUN / BLOCKED theo môi trường.

Ghi rõ những lỗi mới tìm được với mã P16-01, P16-02... tiếp tục theo thứ tự.

Không che giấu lỗi ngoài phạm vi.

Không tuyên bố đã sửa nếu chưa kiểm chứng.

### H. Files & Documentation

- Tổng số file thêm, sửa, xóa.
- Những file quan trọng.
- Đường dẫn đến evidence.
- Handoff log.
- Những ADR đang Proposed, Accepted hoặc chờ quyết định.

### I. GitHub

- Danh sách commit.
- Commit cuối.
- Branch.
- Link GitHub.
- Link CI.
- Trạng thái từng job.
- Local HEAD và remote HEAD.
- Trạng thái working tree.
- Dung lượng đĩa trước và sau.

### J. Owner decisions

Liệt kê chính xác những quyết định Owner cần đưa ra để tiếp tục.

Phân biệt:

- Việc Owner cần quyết định.
- Việc cần dữ liệu người thật.
- Việc cần HLV.
- Việc cần điện thoại thật.
- Việc Claude có thể tự tiếp tục thực hiện.
- Đề xuất phạm vi Prompt 17.

Không tự bắt đầu Prompt 17.

## 15. FINAL NON-NEGOTIABLE CONSTRAINTS

- Không đọc dữ liệu riêng tư của người thật.
- Không tự duyệt consent.
- Không tự thu thập video.
- Không dùng video chưa có quyền.
- Không dùng lại năm clip trận đấu đã bị loại.
- Không sử dụng 11 video ứng viên chưa duyệt.
- Không nhận diện khuôn mặt.
- Không xác định danh tính người trong video.
- Không tự tạo ground truth giả.
- Không dùng kết quả model làm nhãn người.
- Không công bố accuracy thiếu bằng chứng.
- Không tự đặt ngưỡng production.
- Không đổi model.
- Không đổi giao diện ứng dụng ARTY.
- Không tự tích hợp thử nghiệm vào pipeline mặc định.
- Không triển khai Rust.
- Không tự đóng SPEC-003.
- Không mở SPEC-004.
- Không deploy.
- Không sử dụng dịch vụ trả phí.
- Không phá vỡ các tính năng đã nghiệm thu.
- Không làm mất dữ liệu hoặc thay đổi của Owner.

Mục tiêu quan trọng nhất của Prompt 16 là bảo vệ dữ liệu người thật, xây dựng khả năng đánh giá đúng người thực hiện và chứng minh bằng số liệu liệu phương án chọn người theo ADR-031 có thực sự cải thiện chất lượng phân tích hay không.

Hãy bắt đầu từ Session 16A ngay bây giờ.
