# Prompt 15 · phạm vi Owner đã duyệt

Nguyên văn yêu cầu còn phải làm của Prompt 15, để phiên sau tiếp quản mà Owner không phải gửi lại. **Không phải nơi theo dõi tiến độ:** đã làm gì, còn gì và việc kế tiếp nằm ở [STATUS](../../../docs/STATUS.md) và [báo cáo Prompt 15](prompt15-report.md).

Thứ tự ưu tiên khi mâu thuẫn: lời Owner mới nhất → "Điều chỉnh của Owner" → các mục còn lại. Đã bỏ mục 1 (đọc tài liệu, thay bằng Điều chỉnh 2 và [AGENTS §1](../../../AGENTS.md#1-read-before-write--continuity)) và mục 2 (Phase A, xong ở 15A). Chữ giữ nguyên, chỉ đổi cấp tiêu đề và dấu đầu dòng.

Giới hạn của Phase A vẫn áp dụng cho 15B và 15C: giữ đội 7 agent, model, effort, skill, quyền và Graphify cho cả bảy; không thêm agent, plugin hay MCP; không tắt hook. Cách làm việc của đội: [multi-agent](../../../docs/agents/multi-agent.md#ngữ-cảnh-và-quota).

| Phiên | Làm | Đọc trong file này |
|---|---|---|
| 15B | Phase B (W25–W29) và C (P14-19, P14-20) | Điều chỉnh 1–4, 6–8, 10, 11; mục 0, 3, 4; phần của mục 7–13 chạm tới việc này |
| 15C | Phase D (P14-22) và E (dữ liệu, gán nhãn) | Điều chỉnh 1–3, 5, 6, 8, 10, 11; mục 0, 5, 6; phần của mục 7–13 chạm tới việc này |

## Điều chỉnh của Owner (27/12/2026)

Anh duyệt phương án chia Prompt 15 thành ba phiên riêng biệt, với những điều chỉnh sau. Nội dung này được ưu tiên nếu có mâu thuẫn với Prompt 15 trước đó.

### Điều chỉnh 1. Chia ba phiên

- Prompt 15A thực hiện Phase A.
- Prompt 15B thực hiện Phase B và C.
- Prompt 15C thực hiện Phase D và E.
- Phase F–J áp dụng tương ứng cho từng phiên.
- Cuối mỗi phiên phải kiểm thử, cập nhật tài liệu Markdown, evidence, STATUS, Handoff log, commit, push GitHub, xác minh CI của commit cuối rồi dừng.
- Không tự bắt đầu phiên tiếp theo.
- Nếu sắp hết hạn mức, hoàn thành và bàn giao phần đang thực hiện ở trạng thái an toàn, không mở thêm gói việc mới.

### Điều chỉnh 2. Tối ưu việc đọc tài liệu

Đồng ý giảm context bằng cách đọc có chọn lọc theo phạm vi công việc.
Orchestrator vẫn phải bảo đảm tuân thủ các yêu cầu bắt buộc trong AGENTS.md. Không tự bỏ qua nguồn quyết định kiến trúc, SPEC, dependency hoặc quy định dự án.
Chuyên gia chỉ đọc tài liệu và code liên quan đến gói việc.
Không bắt mọi chuyên gia đọc lại toàn bộ dự án.

### Điều chỉnh 3. Tối ưu sử dụng chuyên gia

Mốc 5 phút và 100k context là hướng dẫn mềm để cân nhắc việc tiếp tục chuyên gia cũ hoặc khởi tạo chuyên gia mới.
Không áp dụng máy móc.
Kiểm tra khả năng nạp lại cấu hình `.claude/agents/` theo phiên bản Claude Code thực tế và tài liệu Anthropic. Không mặc định mọi thay đổi đều cần restart.
Giữ nguyên toàn bộ 7 agent, model, effort, Skills, quyền và Graphify đã chốt.
Không tự hạ model, xóa agent hoặc mở rộng quyền để tối ưu chi phí.

### Điều chỉnh 4. P14-20

Anh đồng ý cho sửa trực tiếp lỗi tính trung vị góc nghiêng thân quanh ±180°.
Được tăng method_version riêng cho metric chịu ảnh hưởng khi cần.
Không tăng version của toàn bộ metric không liên quan.
Bảo toàn khả năng đọc dữ liệu phiên bản cũ. Không sửa golden fixture lịch sử để che thay đổi kết quả.
Bổ sung fixture riêng cho hành vi đã sửa, kiểm tra Python/Dart parity và version compatibility.
Nếu phát sinh thay đổi public contract ngoài phạm vi trên, tuân thủ quy trình ADR.

### Điều chỉnh 5. P14-22

Đồng ý triển khai dưới dạng chẩn đoán và thử nghiệm độc lập.

- Không thay đổi pipeline mặc định.
- Không thay đổi public contract khi chưa được duyệt.
- Không tự bật threshold thử nghiệm cho người dùng.
- Không tích hợp production UI.
- Được thu nhỏ clip có quyền vào khung lớn để mô phỏng tình huống quay xa.
- Không tính dữ liệu biến đổi thành shot group mới.
- Phân biệt rõ dữ liệu giả lập và video quay xa thực tế.
- Ghi rõ giới hạn khi model bám ổn định một người sai trong toàn bộ clip.
- Không tuyên bố giải quyết hoàn toàn P14-22 nếu chưa có ground truth.
- Chuẩn bị đề xuất ADR cho việc gán nhãn đúng người sút và lựa chọn subject trong tương lai.

### Điều chỉnh 6. Hiệu quả đội agent

Bỏ mục tiêu bắt buộc giảm 30% token.
Đánh giá bằng số liệu thực tế khi có thể thu thập:

- Token mới.
- Tỷ lệ nạp lại context.
- Cache read và cache creation.
- Số lần compact trên mỗi lượt.
- Context lớn nhất của Orchestrator.
- Số lượt gọi chuyên gia.
- Thời gian chờ.
- Số lỗi QA phát hiện.
- Số vòng sửa lại.
- Số lần CI thất bại.
- Khối lượng công việc hoàn thành.

Không tự kết luận hiệu quả khi chưa có baseline tương đương.

### Điều chỉnh 7. W29 và benchmark

Được sửa dữ liệu mẫu kiểm thử có timing phi lý để phản ánh workload thực tế.
Phải giữ riêng những dữ liệu phi lý làm negative test để chứng minh validator mới bắt được lỗi.
Không chỉnh sửa dữ liệu benchmark lịch sử Prompt 14.
Chỉ kiểm toán lại phần timing còn đủ artifact. Ghi rõ raw pose đã bị xóa nên không thể xác minh lại toàn bộ checksum và nội dung pose.

### Điều chỉnh 8. Docker và disk cleanup

Được sửa dòng lệnh compact Docker trong AGENTS.md mục 8 cho đúng implementation hiện tại:
`scripts\cleanup_disk.ps1 -CompactDocker -AcceptDockerRestart`
Ghi rõ tác động dừng Docker Desktop và WSL, yêu cầu UAC và điều kiện cần thực hiện.
Không tự ý vô hiệu hóa các biện pháp bảo vệ dữ liệu.

### Điều chỉnh 9. Năm clip trận đấu

Chọn XÓA khỏi máy năm clip trận đấu có cầu thủ có tên đã bị loại trong Prompt 14.
Chỉ xóa đúng năm file đã xác minh và các bản phát sinh trực tiếp của chúng trong phạm vi dữ liệu thử nghiệm của dự án.
Đối chiếu đường dẫn, checksum và nguồn trước khi xóa.
Không xóa nhầm các fixture hợp lệ, clip khác của Owner, dữ liệu gốc ngoài phạm vi hoặc evidence đã được ẩn danh.
Nếu không xác định chắc chắn file nào thì giữ nguyên file đó và báo cáo.
Không rewrite Git history.

### Điều chỉnh 10. Bàn giao giữa các phiên

Đây là yêu cầu bắt buộc để không mất phạm vi của Prompt 15 khi chuyển phiên.
Cuối mỗi phiên, cập nhật STATUS và evidence với đầy đủ:

- Phần đã hoàn thành.
- Phần chưa hoàn thành.
- Acceptance criteria còn lại.
- Các quyết định Owner đã duyệt.
- Các giới hạn không được vượt qua.
- Commit và CI.
- Công việc chính xác của phiên tiếp theo.

Cuối Prompt 15A và 15B, cung cấp cho anh một đoạn prompt tiếp tục ngắn gọn để anh dán vào phiên mới.
Phiên tiếp theo phải có thể tiếp quản từ tài liệu trong repo và đoạn prompt bàn giao mà không cần anh giải thích lại lịch sử hoặc gửi lại toàn bộ Prompt 15.
Không tạo thêm hệ thống tracker hay nguồn quản lý tiến độ riêng ngoài quy trình dự án hiện có.

### Điều chỉnh 11. Báo cáo

Báo cáo trong chat tối đa khoảng một trang, tập trung vào kết quả, lỗi, rủi ro và quyết định cần Owner.
Báo cáo kỹ thuật đầy đủ lưu trong evidence của dự án.
Giữ nguyên toàn bộ yêu cầu còn lại của Prompt 15.
Chưa triển khai Rust. Chưa mở SPEC-004. Chưa bật scoring. Chưa tự đánh dấu SPEC-003 DONE.
Bắt đầu triển khai Prompt 15A ngay bây giờ. Không cần hỏi lại những nội dung anh đã duyệt.

## 0. OWNER DECISIONS — BẮT BUỘC TUÂN THỦ

### 0.1. Phạm vi được phê duyệt

1. Tối ưu cách vận hành đội 7 agent.
2. Sửa toàn bộ W25–W29 do Codex phát hiện sau Prompt 14.
3. Xử lý ba vấn đề tồn đọng P14-19, P14-20 và P14-22.
4. Kiểm tra và sửa các lỗi cùng nguyên nhân trong phạm vi SPEC-003.
5. Nâng độ tin cậy của pipeline phân tích chuyển động.
6. Hoàn thiện công cụ gán nhãn và đánh giá dữ liệu.
7. Chuẩn bị quy trình đánh giá bằng video bóng đá thực tế.
8. Chạy regression test, benchmark, kiểm tra tài liệu và CI.
9. Cập nhật Markdown, evidence, STATUS và Handoff log.
10. Commit, push lên `origin/main` và theo dõi CI tới kết quả cuối cùng.

### 0.2. Những việc chưa được phê duyệt

- Không triển khai Rust dưới bất kỳ hình thức nào.
- Không tạo Cargo project, Rust prototype, FFI, JNI bridge dành cho Rust hay dependency Rust mới.
- Không rewrite Flutter, Python hoặc Kotlin.
- Không thay đổi model AI hiện tại.
- Không tự thay đổi MediaPipe Lite/Full hoặc pipeline mặc định.
- Không tự thay đổi thuật toán reliability mặc định.
- Không bật scoring.
- Không tự đặt rubric huấn luyện.
- Không bắt đầu SPEC-004.
- Không chuyển phase.
- Không tích hợp pipeline thử nghiệm vào ứng dụng production khi chưa đạt các điều kiện ADR-010.
- Không thêm Firebase.
- Không triển khai cloud service, paid service hoặc subscription mới.
- Không thay đổi giao diện Home, Analyze, Training, Progress và Profile ngoài phạm vi được duyệt.
- Không tự đánh dấu SPEC-003 DONE.
- Không tự chấp nhận ADR đang Proposed.
- Không deploy hoặc publish ứng dụng.

Owner tiếp tục hoãn kiểm thử điện thoại thật, iPhone, Xcode, Safari iPhone, nhiệt độ và pin.

Không yêu cầu kiểm thử qua LAN.

Sử dụng Android Studio Emulator, Flutter Web localhost, Brave/Chromium, integration tests và GitHub Actions theo quy định hiện tại.

## 3. PHASE B — FIX W25–W29

Đây là các vấn đề Codex đã kiểm tra độc lập sau Prompt 14.

Không được đóng chúng chỉ dựa vào code review.

Mỗi lỗi cần có:

1. Reproduction.
2. Root cause.
3. Regression test thất bại trước khi sửa.
4. Bản sửa.
5. Regression test thành công.
6. Kiểm tra những trường hợp tương tự.
7. Evidence.
8. Kiểm chứng độc lập.

Nếu không tái hiện được, ghi rõ nguyên nhân, môi trường, test đã chạy và bằng chứng. Không mặc định kết luận Codex sai.

Không sửa test để hợp thức hóa hành vi sai của implementation.

### W25 — HIGH — Motion result can contain measurements unsupported by usable landmarks

#### Vị trí cần kiểm tra

- `backend/app/modules/analysis/result.py`
- `backend/app/modules/pose/`
- `backend/app/modules/motion/`
- `backend/app/tools/dataset.py`
- `frontend/lib/features/motion/`
- Các validator và contract tương ứng.

#### Reproduction của Codex

Sử dụng fixture synthetic clip kick gồm 78 frame.

Kết quả ban đầu có right knee angle khoảng 170,003°, coverage 78/78.

Thay đổi toàn bộ frame:

- Landmark index 26, right knee.
- Visibility bằng 0.
- Presence bằng 0.
- Cập nhật đúng `unusable.low_presence` chứa landmark 26.
- Giữ nguyên phần motion đã tính trước đó.

Kết quả engine khi tính lại:

- `unknown`.
- `landmarks_unusable`.
- Coverage 0/78.

Tuy nhiên bộ đọc kết quả vẫn chấp nhận motion cũ với giá trị đo khoảng 170,003° và coverage 78/78.

#### Yêu cầu

Kiểm tra tính nhất quán giữa:

- PoseSequence.
- Landmark usability.
- Landmark dependency của từng metric.
- Motion series.
- MetricObservation.
- Coverage.
- Phase và at-mark observations.

Một frame có `status=pose` không đồng nghĩa tất cả landmark trong đó đều sử dụng được.

Không được chấp nhận một metric có số đo khi landmark bắt buộc của metric đó không đủ điều kiện.

Phân biệt:

- Tài liệu tự mâu thuẫn phải bị từ chối.
- Pose hợp lệ thiếu dữ liệu phải trả `unknown/null` và coverage đúng.

Không được biến missing measurement thành 0.

Ưu tiên dùng chung nguồn định nghĩa dependency và quy tắc eligibility của engine để tránh duplicated business logic.

Đánh giá cả trường hợp dữ liệu đo cũ nhưng các landmark vẫn hợp lệ và tọa độ đã thay đổi. Xác định phạm vi bảo đảm của validator, tránh tuyên bố toàn vẹn toán học nếu implementation chỉ kiểm tra eligibility.

#### Test bắt buộc

- Toàn bộ landmark liên quan không sử dụng được.
- Một phần frame không sử dụng được.
- Landmark không liên quan bị thiếu.
- Low presence.
- Low visibility.
- Out of frame.
- Non-finite.
- Sai coverage.
- Giá trị motion cũ.
- Observation theo phase.
- Observation tại contact mark.
- Left/right symmetry.
- Pose bình thường phải tiếp tục được chấp nhận.
- Python/Dart parity trong phần hợp đồng hai bên cùng hỗ trợ.

### W26 — HIGH — Annotation comparison can approve inconsistent embedded reference data

#### Vị trí

- `backend/app/tools/annotation/compare.py`
- `backend/app/tools/annotation/labels.py`
- `backend/app/tools/dataset.py`
- Các export/import validator.
- `backend/tests/unit/test_annotation_compare.py`

#### Reproduction của Codex

Tạo hai annotation export hợp lệ từ fixture có sẵn với hai annotator độc lập.

Cả hai phần `labels` cùng ghi một góc 90°.

Chỉ thay đổi ở bản B:

`dataset_item.annotation.reference.angles[0].degrees`

Từ 90° thành 5°.

Giữ nguyên labels.

Kết quả công cụ so sánh hiện tại vẫn có thể báo `agreed` và exit code 0.

Dataset validator cũng có thể chấp nhận giá trị reference đã sửa.

#### Yêu cầu

Xác thực đầy đủ tính nhất quán của annotation export trước khi cho phép so sánh.

Kiểm tra các trường liên quan:

- Fixture identity.
- Video checksum.
- Annotator.
- Annotation version.
- Method.
- Status.
- Subject.
- Coordinate space.
- Time origin.
- Phase intervals.
- Contact.
- Kicking side.
- Angle metric, timestamp, value và uncertainty.
- Các trường khác được tạo từ labels theo contract.

Ưu tiên xây dựng lại canonical reference từ labels bằng logic export đáng tin cậy rồi đối chiếu với dữ liệu nhúng.

Không so sánh mù quáng những trường có cách biểu diễn khác nhau nhưng tương đương về ngữ nghĩa.

Không tự sửa dữ liệu của người gán nhãn.

Không biến annotation mâu thuẫn thành `agreed`.

Không ghi `human` hoặc `coach_reviewed` chỉ vì hai bản export giống nhau.

Bổ sung test mutation cho từng nhóm trường quan trọng.

### W27 — HIGH — Annotation comparison depends on ordering and duplicate data

#### Vị trí

`backend/app/tools/annotation/compare.py`

Đặc biệt kiểm tra logic duyệt phases và chuyển danh sách angles thành dictionary.

#### Reproduction 1

Trong cùng annotation, thêm hai giá trị góc khác nhau tại cùng:

- Metric ID.
- Timestamp 120 ms.

Một giá trị 10°, một giá trị 90°.

Đảo thứ tự danh sách angles.

Kết quả có thể chuyển từ `agreed` sang `disputed`.

#### Reproduction 2

Xóa `swing` khỏi phần `labels.phases` của một annotation export.

So sánh A với B rồi B với A.

Một chiều có thể báo `agreed`, chiều còn lại báo lỗi.

#### Yêu cầu

- Không cho phép duplicate metric và timestamp ghi đè âm thầm.
- Validate cả hai phía trước khi so sánh.
- Không dùng riêng danh sách phase phía A làm nguồn chân lý.
- Phân biệt missing field không hợp lệ với một phase hợp lệ chưa được gán nhãn.
- Tôn trọng partial annotation theo contract.
- Đảm bảo trạng thái so sánh không phụ thuộc thứ tự.
- Giữ nguyên thông tin A/B của báo cáo khi đổi phía.
- Không phát sinh traceback không kiểm soát.
- Không tạo output được đánh dấu hợp lệ nếu input bị lỗi.

#### Acceptance

Với input hợp lệ:

- Đổi thứ tự hai người không làm thay đổi verdict tổng thể.
- Đảo thứ tự danh sách angles không làm thay đổi verdict.
- Các điểm chưa được cả hai người đánh giá phải được phản ánh trung thực.

Với input không hợp lệ:

- Từ chối nhất quán ở cả hai chiều.
- Mã thoát và thông báo lỗi đúng contract CLI.

Bổ sung permutation, parameterized hoặc property tests phù hợp. Không thêm dependency chỉ vì mục tiêu này nếu thư viện chuẩn đã đủ.

### W28 — MEDIUM — Temporal inconsistency between swing and contact annotations

#### Vị trí

- `backend/app/tools/annotation/labels.py`
- `backend/app/tools/dataset.py`
- Công cụ gán nhãn và tài liệu hướng dẫn.

#### Reproduction của Codex

Tạo annotation:

- Swing start 560 ms.
- Swing end 720 ms.
- Follow-through bắt đầu 720 ms.
- Contact 920 ms.
- Uncertainty của swing 80 ms.
- Uncertainty của contact 40 ms.

Công cụ vẫn cho phép xuất và dataset vẫn chấp nhận.

Hiện có kiểm tra contact trước swing start nhưng thiếu xử lý đầy đủ trường hợp contact nằm quá xa sau swing.

#### Yêu cầu

Kiểm tra quan hệ giữa:

- Swing interval.
- Follow-through interval.
- Contact timestamp.
- Frame timestamps.
- VFR.
- Annotation uncertainty.
- Partial annotations.

Không tự đặt quy tắc sinh cơ học cứng rằng contact luôn phải trùng tuyệt đối với swing end.

Nếu có bằng chứng mâu thuẫn rõ theo contract hiện tại, từ chối với lỗi phù hợp.

Nếu chỉ có dấu hiệu bất thường nhưng chưa có quy tắc được Owner hoặc HLV duyệt, bổ sung cảnh báo và yêu cầu review ở công cụ nội bộ.

Không tự tạo ngưỡng nghiệm thu chính thức.

Giữ nguyên giá trị người gán nhãn đã nhập.

#### Acceptance

- Case 560–720 ms và contact 920 ms không được đi qua âm thầm như một annotation bình thường.
- Contact hợp lệ được giữ.
- Contact nằm trong khoảng bất định hợp lý được xử lý đúng.
- Partial, missing và unknown không bị suy diễn.
- Không phá vỡ annotation hợp lệ có sẵn.
- Có test boundary trước, trong và sau swing.

### W29 — HIGH — Benchmark accepts impossible timing relationships

#### Vị trí

- `scripts/spike_bench.py`
- `frontend/android/pose_spike/`
- `PoseBenchmark.kt`
- Bộ test benchmark harness.

Kiểm tra đặc biệt:

- `_timing_problems`
- `_pair_problem`

#### Reproduction 1

Tạo bộ benchmark 56 dòng hợp lệ bằng test harness hiện tại.

Hai phần của một pair chạy tuần tự:

- Clip A mất 120 ms.
- Clip B mất 120 ms.
- Tổng pair chỉ 130 ms.

Validator vẫn có thể trả PASS 56/56.

#### Reproduction 2

Một lượt single benchmark:

- Inference mất 9.999 ms.
- Tổng thời gian chỉ 10 ms.

Validator vẫn có thể trả PASS.

#### Yêu cầu

Đối chiếu cách đo thực tế trong Kotlin và Python trước khi sửa validator.

Kiểm tra:

- Wall time.
- Inference.
- Decode.
- Color conversion.
- Frame copy.
- Initialization.
- Serialization.
- Pair-first.
- Pair-second.
- Pair total.
- Các stage được đo tuần tự hoặc chồng lấp.

Đối với pair thực sự chạy tuần tự, tổng thời gian phải phù hợp với tổng hai phần, có tolerance được giải thích từ độ phân giải đồng hồ và rounding.

Không cộng các stage có thể chạy chồng lấp một cách cơ học.

Không tự đặt tolerance lớn để hợp thức hóa dữ liệu sai.

Không cho phép NaN, Infinity, negative time, missing required timings hay số liệu tự mâu thuẫn.

#### Acceptance

- Hai reproduction trên phải bị từ chối.
- Timing hợp lệ ở biên rounding phải được chấp nhận.
- Pair có overhead thực tế phải được chấp nhận.
- Expected failure phải tiếp tục được xử lý đúng.
- Các regression test W16 và A2 phải giữ nguyên tác dụng.
- Harness phải bắt được các mutation mới.
- Giữ exit code chính xác và thông báo rõ trường sai.

#### Kiểm toán benchmark cũ

Dùng bằng chứng Prompt 14:

- `prompt14-android-release-plan.json`
- `prompt14-android-release-runs.json`
- `prompt14-android-release.csv`
- `prompt14-android-release-verdict.json`

Kiểm tra lại các invariant timing mới trên dữ liệu còn lưu.

Đối chiếu baseline 168 lượt, gồm 156 lượt thành công và 12 lượt Main10 bị từ chối như dự kiến.

Nếu thiếu raw artifacts để chạy lại toàn bộ validator, ghi rõ chỉ kiểm được phần nào.

Không sửa dữ liệu lịch sử để phù hợp với validator mới.

Nếu phát hiện số liệu sai, đánh dấu kết quả bị ảnh hưởng và đo lại.

## 4. PHASE C — RESOLVE PROMPT 14 REMAINING ISSUES

Sau khi W25–W29 được xử lý và kiểm chứng, tiếp tục xử lý các lỗi tồn đọng.

### C1. P14-19 — Invalid measurement metadata

Theo báo cáo Prompt 14, bộ đọc vẫn chấp nhận một số giá trị vô nghĩa:

- Measurement `measured` có `min_visibility` bằng 0 trong trường hợp không thể hợp lệ theo quy tắc engine.
- Tên phương pháp xác định phase không được hỗ trợ.
- `method_version` âm.

Yêu cầu:

- Kiểm tra schema, domain model và validator thực tế.
- Đồng bộ Python và Dart ở phần cùng hỗ trợ.
- Áp dụng kiểm tra theo đúng phiên bản hợp đồng.
- Tránh đóng cứng danh sách sai khiến extension hợp lệ về sau không thể sử dụng.
- Không vô tình từ chối tài liệu lịch sử hợp lệ.
- Bổ sung negative cases và boundary cases.
- Kiểm tra toàn bộ fixture cũ.

Nếu cần thay đổi contract công khai, làm theo quy trình ADR thay vì tự thay contract.

### C2. P14-20 — Incorrect median around ±180°

Hiện tại trung vị thông thường có thể cho kết quả sai khi dữ liệu góc nằm hai phía của điểm wrap-around.

Ví dụ:

- −179°.
- +179°.

Kết quả trung vị tuyến tính có thể bằng 0° dù hai hướng gần nhau quanh ±180°.

Yêu cầu:

1. Xác định chính xác metric nào có tính chu kỳ.
2. Phân biệt góc khớp 0–180° với góc định hướng có dấu.
3. Đánh giá phương pháp circular median hoặc phương pháp tương đương có cơ sở toán học.
4. Xử lý tình huống không xác định duy nhất.
5. Xử lý wrap-around nhất quán.
6. Giữ Python/Dart parity.
7. Kiểm tra ảnh hưởng tới phép đo đã lưu, series, observation, validator và evaluation.
8. Không tự thay đổi công thức của tất cả metric.

Test tối thiểu:

- −179° và +179°.
- −180° và +180°.
- Các góc quanh 0°.
- Giá trị lặp.
- Số phần tử chẵn và lẻ.
- Góc đối nhau.
- Dữ liệu thiếu.
- Trường hợp không có median duy nhất.
- Ordinary knee angle.
- Historical fixtures.

Đây là thay đổi có khả năng ảnh hưởng kết quả thuật toán mặc định.

Nếu giải pháp nằm trong phạm vi sửa lỗi toán học của contract hiện tại, triển khai và chứng minh tương thích.

Nếu cần thay đổi định nghĩa metric, version hoặc baseline đã được phê duyệt, chuẩn bị implementation thử nghiệm độc lập, test và đề xuất ADR. Không tự bật thay đổi chưa được duyệt.

Không được regenerate toàn bộ golden fixture chỉ để làm test xanh.

## 5. PHASE D — P14-22: WRONG SUBJECT DETECTION

Đây là ưu tiên AI quan trọng nhất của Prompt 15 sau khi hoàn tất các lỗi toàn vẹn dữ liệu.

### D1. Problem statement

Prompt 14 đã phát hiện MediaPipe có thể bám nhầm khán giả hoặc cầu thủ khác khi người thực hiện động tác ở quá xa.

Trong một clip, khoảng 70% khung hình được model trả về một pose.

Không được diễn giải tỷ lệ phát hiện pose này thành tỷ lệ xác định nhầm người nếu chưa có ground truth từng frame.

Điều cần giải quyết là rủi ro ARTY phân tích nhầm người rồi tạo ra dữ liệu kỹ thuật có vẻ hợp lệ.

### D2. Scope và giới hạn

PRD, SPEC-003 hiện tại giới hạn PoC ở một người thực hiện động tác.

Trong Prompt 15, ưu tiên triển khai khả năng phát hiện dữ liệu không đủ tin cậy và từ chối phân tích sai trong pipeline thử nghiệm.

Không mở rộng ứng dụng thành hệ thống phân tích toàn trận bóng đá.

Không triển khai nhận dạng khuôn mặt.

Không xác định danh tính cá nhân.

Không nhận dạng cầu thủ nổi tiếng.

Không sử dụng biometric identification.

Không tự thêm UI chọn người vào ứng dụng hiện tại.

Nếu cần chức năng người dùng chọn người hoặc vùng quan tâm, thực hiện nghiên cứu và prototype cô lập trong phạm vi được phép, kèm đề xuất change request hoặc ADR trước khi tích hợp vào app.

### D3. Subject reliability research

Đánh giá bằng các công cụ và thư viện hiện có trước khi bổ sung dependency.

Nghiên cứu các tín hiệu sau nếu phù hợp:

- Pose bounding region.
- Normalized body size.
- Full-body visibility.
- Landmark presence và visibility.
- Hip và shoulder continuity.
- Body scale consistency.
- Temporal displacement.
- Pose continuity.
- Sudden subject switch.
- Multiple-person detection.
- Occlusion.
- Subject entering or leaving frame.
- Camera motion.
- Góc quay và orientation.
- Các frame thiếu dữ liệu.

Không mặc định:

- Người lớn nhất là người sút.
- Người gần trung tâm nhất là người sút.
- Người có confidence cao nhất là người sút.
- Người di chuyển nhanh nhất là người sút.
- Model trả về một pose nghĩa là clip chỉ có một người.

Những yếu tố trên có thể là tín hiệu nghiên cứu, không phải ground truth.

### D4. Fail-safe behavior

Thiết kế chính sách xử lý thận trọng trong pipeline thử nghiệm.

Các tình huống cần được phân biệt nếu có đủ bằng chứng:

- Single subject đủ tin cậy.
- Subject quá nhỏ.
- Nhiều người.
- Subject bị che khuất.
- Subject thay đổi giữa clip.
- Không đủ landmark.
- Không xác định được người thực hiện.
- Không đủ bằng chứng để kết luận.

Khi không đủ tin cậy:

- Không trả số đo giả.
- Không tự suy diễn chân sút.
- Không tự phát hiện pha khi thiếu bằng chứng.
- Không cho điểm.
- Không biến unknown thành 0.
- Không tự động lựa chọn một người khác để tiếp tục.

Ưu tiên sử dụng contract và mã lý do hiện có.

Nếu cần mã mới hoặc schema mới, đánh giá compatibility và tuân thủ quy trình ADR.

Không thay đổi pipeline mặc định bằng threshold chưa được duyệt.

### D5. Recording guidance

Đề xuất nội dung hướng dẫn có thể sử dụng trong ứng dụng về sau, ví dụ:

- Move closer to the camera.
- Keep your entire body visible.
- Record one player at a time.
- Keep other people outside the frame.
- Make sure the kicking motion is visible.

Chuẩn bị nội dung tiếng Anh và tiếng Việt khi phù hợp.

Đây là nội dung đề xuất cho luồng xử lý lỗi. Chưa tự thêm màn hình hoặc thay đổi UI đã được Owner duyệt.

### D6. Test matrix

Tạo test bằng dữ liệu synthetic hoặc video có quyền hợp lệ.

Tối thiểu phải kiểm tra:

1. Một người toàn thân rõ ràng.
2. Một người đứng xa.
3. Hai người cùng xuất hiện.
4. Người thứ hai đi ngang.
5. Người thực hiện động tác rời khung hình.
6. Người khác thay thế vị trí.
7. Khớp gối bị che.
8. Chân sút bị khuất.
9. Nhiều frame mất pose.
10. Camera rung.
11. Camera thay đổi framing.
12. Portrait.
13. Landscape.
14. VFR.
15. Rotation.
16. Frame timestamps bất thường.
17. Một người không thực hiện cú sút.
18. Một clip hợp lệ bị ảnh hưởng bởi background movement.

Phân biệt rõ:

- Test logic trên PoseSequence tổng hợp.
- Test inference thật trên video.
- Test nhận diện đúng subject có human annotation.

Không dùng synthetic pose để tuyên bố đã giải quyết hoàn toàn khả năng nhận nhầm người trên video thực tế.

### D7. Evaluation

Nếu có ground truth phù hợp, báo cáo:

- Correct subject rate.
- Wrong subject acceptance rate.
- Rejection rate.
- False rejection rate.
- Subject switch count.
- Unknown rate.
- Coverage.
- Processing overhead.
- Memory overhead.

Đánh giá riêng tình huống model chỉ trả về một người nhưng thực tế đã nhận sai subject.

Nếu chưa có nhãn, ghi `NOT EVALUATED`.

Không tuyên bố P14-22 đã được giải quyết hoàn toàn chỉ vì test synthetic đạt.

## 6. PHASE E — DATASET & HUMAN ANNOTATION READINESS

### E1. Bảo vệ dữ liệu đánh giá

Giữ nguyên quyết định:

- Không sử dụng video người nổi tiếng trong dataset hiện tại.
- Không lấy video từ YouTube, TikTok hoặc mạng xã hội.
- Không tự tải clip trận đấu để bổ sung dataset.
- Không tự gửi video cho AI provider.
- Không dùng video chưa có quyền.
- Không dùng dữ liệu riêng tư làm fixture public.

Năm clip trận đấu đã bị loại ở Prompt 14 tiếp tục bị loại khỏi mọi benchmark và dataset mới.

Xác định chính xác vị trí và những artifact phát sinh liên quan nếu cần xử lý.

Không xóa dữ liệu cá nhân hoặc video nguồn khi chưa có phê duyệt xóa rõ ràng của Owner. Không rewrite Git history.

Không nhầm năm clip đã bị loại với các fixture hợp lệ hiện tại.

### E2. Audit toàn bộ annotation pipeline

Kiểm tra luồng:

Video → Select frame → Annotate → Export → Import → Compare → Review → Dataset registration → Evaluation.

Kiểm tra:

- Input validation.
- Schema version.
- Checksum.
- Timestamp.
- Duplicate annotation.
- Annotation ownership.
- Independent annotators.
- Incomplete annotation.
- Tampered export.
- Wrong video.
- Wrong fixture.
- Invalid method.
- Invalid uncertainty.
- Disputed labels.
- Review status.
- Dataset split leakage.
- Duplicate shot groups.
- Scoring eligibility.

Đảm bảo:

- Model prediction không được sử dụng làm ground truth.
- Synthetic reference không được tính là human accuracy.
- Unlabeled không được chấm.
- Disputed không được chấm.
- Coach reviewed chỉ xuất hiện sau khi HLV thực sự duyệt.
- Không tự chuyển trạng thái annotation bằng suy đoán.
- Không ghi dữ liệu người thật vào Git.

### E3. Pilot dataset

Thay vì yêu cầu Owner quay ngay 20–30 video, chuẩn bị quy trình pilot nhỏ trước.

Mục tiêu ban đầu là 3–5 cú sút độc lập, có consent và quyền sử dụng phù hợp.

Ưu tiên:

- Người lớn đồng ý cho sử dụng video.
- Một người trong khung hình.
- Một động tác rõ ràng.
- Camera ổn định.
- Nhìn thấy toàn thân.
- Có cú sút chân trái và chân phải khi khả thi.
- Có khác biệt nhỏ về góc quay và khoảng cách.

Một cú sút được cắt, xoay, nén hoặc thay đổi FPS vẫn chỉ là một shot group.

Không được đếm bản biến đổi thành cú sút độc lập.

Sử dụng các clip hiện có đáp ứng điều kiện khi phù hợp.

Nếu chưa đủ video, tiếp tục hoàn thiện phần tooling và test bằng synthetic fixtures.

Không tự tạo số liệu hoặc giả lập hai người gán nhãn để công bố kết quả human evaluation.

### E4. Annotation workflow

Hoàn thiện hướng dẫn thực tế để Owner và người gán nhãn có thể sử dụng.

Ghi rõ:

1. Chuẩn bị video.
2. Quyền sử dụng.
3. Cách đặt mã clip.
4. Cách mở công cụ trên localhost.
5. Cách chọn frame.
6. Cách đánh dấu các pha.
7. Cách đánh dấu contact.
8. Cách gán góc.
9. Cách ghi uncertainty.
10. Cách xuất kết quả.
11. Cách chạy annotator A.
12. Cách chạy annotator B độc lập.
13. Cách so sánh.
14. Cách xử lý disagreement.
15. Cách nhập vào dataset sau khi review.
16. Cách chạy evaluation.
17. Cách đọc kết quả.

Không để người gán nhãn thứ hai mặc định nhìn thấy dữ liệu người thứ nhất hoặc kết quả model.

Không tự tuyên bố hai annotator độc lập nếu chỉ kiểm tra bằng dữ liệu giả lập.

Nếu thay đổi giao diện công cụ annotation nội bộ, kiểm tra trình duyệt thật trên localhost, lưu screenshot bằng dữ liệu synthetic và ghi rõ đây là tooling nội bộ.

### E5. Real-world accuracy report

Chuẩn bị báo cáo có khả năng cung cấp các chỉ số sau khi có nhãn:

- Số clip.
- Số shot group độc lập.
- Số video có quyền.
- Số video human-labeled.
- Số video coach-reviewed.
- Số video disputed.
- Angle MAE.
- Median absolute error.
- P90/P95 error khi đủ mẫu.
- Phase timing error.
- Contact timing evaluation khi thực sự có prediction độc lập.
- Missing measurement rate.
- Unknown rate.
- Coverage.
- Incorrect subject acceptance.
- Wrong kicking-side rate.
- Kết quả theo FPS, orientation và chất lượng clip.

Không chấm các giá trị đã được người dùng cung cấp làm input như thể engine tự dự đoán.

Báo cáo sample size và giới hạn của kết quả.

Bộ pilot 3–5 cú sút dùng để kiểm tra quy trình, chưa đủ để kết luận độ chính xác toàn bộ sản phẩm.

## 7. PHASE F — PERFORMANCE & REGRESSION

### F1. Performance baseline

Baseline Prompt 14, Android emulator, MediaPipe Lite + libyuv:

| Clip | Median |
|---|---:|
| 3,2 giây | 4,593 giây |
| 12 giây | 16,023 giây |
| 30 giây | 39,146 giây |
| 60 giây | 77,043 giây |

Phân bổ thời gian:

- MediaPipe inference khoảng 64,2%.
- MediaCodec decode khoảng 27,3%.
- Color conversion và copy khoảng 5,2%.
- Initialization, landmark và JSON khoảng 0,8%.
- Dart engine đo riêng khoảng 0,4%.

Code ARTY tự viết ước tính nhiều nhất khoảng 6%.

Owner quyết định giữ nguyên stack.

### F2. Benchmark sau thay đổi

Đo ảnh hưởng của:

- Validator mới.
- Landmark eligibility checks.
- Annotation validation.
- Subject reliability.
- Các thuật toán thử nghiệm mới.
- Thay đổi xử lý góc nếu được triển khai.

Đo riêng overhead từng phần khi có thể.

Với thay đổi ảnh hưởng pipeline Android, chạy lại benchmark release tương ứng bằng kế hoạch đã xác định trước.

Duy trì khả năng so sánh với Prompt 14.

Ghi rõ:

- APK mode.
- Device/emulator.
- CPU và RAM.
- Model variant.
- Converter.
- Model checksum.
- Fixture checksum.
- Frame count.
- Warm-up.
- Số lần chạy.
- Median.
- Min/max.
- Variance khi có ý nghĩa.
- Failures và unsupported outcomes.

Không thay đổi tiêu chí benchmark sau khi xem kết quả.

Không tính expected failure thành successful inference.

Không gọi một thay đổi nhỏ nằm trong khoảng dao động là cải thiện performance chắc chắn.

Không dùng kết quả emulator để kết luận hiệu năng điện thoại ARM64 thật.

### F3. Rust decision gate

Không triển khai Rust trong Prompt 15.

Chỉ cập nhật báo cáo quyết định kỹ thuật dựa trên số liệu mới.

Đánh giá Rust trong tương lai khi có bằng chứng như:

- Thuật toán riêng của ARTY chiếm khoảng 15–20% tổng thời gian trở lên.
- Có hotspot CPU hoặc bộ nhớ rõ ràng thuộc quyền kiểm soát của ARTY.
- Các thư viện native hiện có không đáp ứng.
- Có benchmark chứng minh lợi ích tiềm năng đủ lớn.
- Có nhu cầu dùng chung thuật toán nặng giữa nhiều nền tảng.

Đây là trigger để đánh giá lại, không phải quyền tự động triển khai Rust.

Mọi quyết định tích hợp Rust phải được Owner duyệt trong prompt sau.

### F4. Reliability and FPS

Giữ kết quả và bằng chứng Prompt 14 về ba phương án thử nghiệm reliability theo FPS đã không đạt.

Không tự bật phương án thất bại.

Không thay đổi `arty.reliability` v0 mặc định chỉ để có kết quả đẹp.

Nếu phát hiện phương án cải thiện trong phạm vi P14-22, đánh giá độc lập, có baseline, test và bằng chứng rõ ràng.

Không thay đổi ADR-030 từ Proposed sang Accepted.

## 8. PHASE G — INDEPENDENT QA & FULL TESTING

Sau khi implementation hoàn tất, giao QA Engineer kiểm tra độc lập.

Không cung cấp kết luận mong muốn để QA làm theo.

QA phải tự xác định hành vi đúng từ SPEC, contract, dữ liệu gốc và phép tính độc lập.

### G1. Regression scope

Kiểm tra:

- W16–W23.
- W25–W29.
- A1–A3.
- P14-01 đến P14-27 trong phạm vi liên quan.
- P14-19.
- P14-20.
- P14-22.
- SPEC-003 T01–T03.
- PoseSequence validation.
- Motion result validation.
- Dataset integrity.
- Annotation comparison.
- Python/Dart parity.
- Android pose spike.
- Benchmark validation.
- Agent configuration.
- Hook behavior.
- Documentation consistency.

Giữ bằng chứng W24 về quy trình phối hợp agent, đồng thời ghi nhận quy trình thực tế của Prompt 15.

Nếu phát hiện lỗi mới có cùng nguyên nhân hoặc trực tiếp thuộc phạm vi, sửa và bổ sung regression test trước khi kết thúc.

Đánh số lỗi phát hiện trong đợt này bằng `P15-01`, `P15-02`... Không sử dụng trước dãy W30 trở đi dành cho đợt kiểm toán độc lập tiếp theo.

### G2. Backend

Theo đúng lệnh đã khóa trong README và CI, chạy đầy đủ các nhóm phù hợp:

- Ruff.
- Pyright.
- Pytest.
- Unit tests.
- Integration tests.
- Dataset tests.
- Annotation tests.
- Contract tests.
- Property/mutation tests hiện có.
- Backend stack smoke tests.
- Pose inference smoke tests.
- Test isolation verification.

Kiểm tra cả môi trường:

- Có NumPy.
- Không có NumPy theo CI.
- Worker dependencies khi được yêu cầu.
- Linux container khi khả dụng.

Không vô tình biến dependency optional thành dependency bắt buộc.

Không sử dụng skip để che lỗi thực sự.

Nếu Docker đang tắt, thử khởi động môi trường dev đã có theo quy trình dự án khi cần. Không thay đổi dữ liệu hoặc cấu hình production.

### G3. Flutter / Dart

Chạy:

- Dart format check.
- Flutter analyze.
- Flutter tests.
- Motion engine tests.
- Python/Dart parity.
- Shared fixture validation.
- Contract negative cases.
- Integration tests phù hợp.
- Web release build theo CI.

Đối chiếu các fixture cũ, không chỉ so số test pass.

Giữ sai số góc theo tiêu chí SPEC-003 và các invariant còn lại phải khớp.

### G4. Android

Khi thay đổi ảnh hưởng Android spike hoặc native pipeline, chạy:

- PoseSpikeTest.
- PoseLifecycleTest.
- PixelConversionTest.
- Release benchmark.
- Decoder cancellation.
- Timeout.
- Resource release.
- HEVC 8-bit.
- HEVC 10-bit expected rejection.
- HDR/BT.2020 expected rejection.
- VFR.
- Rotation.
- Timestamp integrity.
- Lite/Full regression khi liên quan.

Kiểm tra hồi quy SPEC-002 ở mức phù hợp với phạm vi sửa và quy định repo.

Giữ nguyên các điều kiện release hiện tại:

- Không thêm quyền INTERNET ngoài phê duyệt.
- Không đưa model, MediaPipe, libyuv hoặc annotation tooling thử nghiệm vào APK production ngoài phạm vi ADR.
- Không làm rò rỉ debug preview, gallery hoặc fixture.
- Không làm hỏng navigation đã được Owner duyệt.

Emulator phải chạy với `-no-snapshot-save`.

### G5. Security and privacy

Security Engineer phải review độc lập các phần liên quan:

- Quyền video.
- Annotation export/import.
- Local file handling.
- File overwrite.
- Dataset integrity.
- Consent.
- Dữ liệu nhận diện cá nhân.
- Log.
- Path handling.
- Telemetry.
- Release artifact.
- Thay đổi quyền agent, hook hoặc MCP nếu có.

Không ghi secrets, credentials, đường dẫn cá nhân, tên tài khoản Windows, video riêng tư, raw landmarks hoặc thông tin người gán nhãn thật vào Git.

Không sử dụng dữ liệu thật trong dịch vụ bên ngoài.

Không thay đổi chế độ telemetry mặc định khi chưa có quyết định của Owner.

### G6. Test reporting

Mỗi nhóm test ghi rõ:

- PASS.
- FAIL.
- SKIP.
- NOT RUN.
- BLOCKED.
- NOT EVALUATED.
- DEFERRED BY OWNER.

Phân biệt từng môi trường.

Không gộp số test giữa các môi trường thành tổng giả.

Không dùng kết quả cũ làm bằng chứng đã chạy lại trong Prompt 15.

Không báo ALL PASS nếu còn những nhóm chưa chạy hoặc thất bại.

## 9. PHASE H — DOCUMENTATION & PROJECT MEMORY

Bắt buộc cập nhật tài liệu quản trị để Claude Code, Codex và các phiên làm việc sau hiểu chính xác những gì đã thay đổi.

### H1. Các file cần xem xét và cập nhật theo thay đổi thực tế

- `docs/STATUS.md`
- `docs/agents/multi-agent.md`
- `docs/agents/developer-tooling.md`
- `.claude/agents/` nếu thay đổi hướng dẫn vận hành.
- `AGENTS.md` nếu cần phản ánh quy trình đã được Owner phê duyệt.
- `CLAUDE.md` nếu tồn tại và có nội dung liên quan.
- `README.md` nếu thay đổi lệnh sử dụng.
- `backend/README.md` nếu thay đổi tooling.
- `docs/specs/SPEC-003-POSE-MOTION.md`
- `tests/evidence/SPEC-003/README.md`
- `tests/evidence/SPEC-003/contracts/README.md`
- `tests/fixtures/football/README.md`
- Tài liệu liên quan đến benchmark, annotation và dataset.
- `docs/DECISIONS.md` chỉ khi thực sự cần ADR mới hoặc cập nhật quyết định theo đúng quy trình.

Không sửa hàng loạt Markdown chỉ để báo cáo đã cập nhật.

Không đưa tiến độ trùng lặp vào nhiều nguồn.

`docs/STATUS.md` tiếp tục là nguồn theo dõi tiến độ duy nhất.

### H2. Evidence

Đặt báo cáo thực tế tại:

`tests/evidence/SPEC-003/prompt15-report.md`

Tổ chức evidence theo convention hiện có.

Báo cáo phải chứa:

- Baseline commit.
- Implementation commits.
- Ngày thực hiện.
- Môi trường.
- Danh sách thay đổi.
- W25–W29.
- P14-19, P14-20, P14-22.
- Các lỗi P15 phát hiện thêm.
- Root cause.
- Reproduction.
- Red/green evidence.
- Independent QA.
- Test commands.
- Kết quả thật.
- Performance.
- Annotation readiness.
- Dataset readiness.
- Multi-agent efficiency.
- Security.
- Limitations.
- Owner decisions pending.
- Disk cleanup.
- Next action.

Không commit raw log quá lớn, video, dữ liệu cá nhân hoặc artifact có thể tái tạo không cần thiết.

Nếu thay đổi UI, áp dụng `docs/UI-REVIEW.md`, lưu ảnh thật dưới `tests/evidence/SPEC-003/ui/` và ghi hướng dẫn preview.

### H3. STATUS và Handoff

Cập nhật đồng thời:

- Phần bàn giao hiện tại.
- Dòng SPEC-003.
- Handoff log.
- Blocker.
- Test results.
- Evidence links.
- Commit tham chiếu phù hợp.
- Quyền ghi checkout sau khi hoàn thành.
- Việc cần làm tiếp.

Dòng Handoff phải liệt kê đầy đủ từng file thêm, sửa, đổi tên hoặc xóa và mục đích.

Kiểm tra cả untracked files.

Các artifact ngoài Git cần cách tìm an toàn, không ghi đường dẫn cá nhân vào Git.

Không xóa lịch sử cũ.

Giữ SPEC-001 và SPEC-002 ở trạng thái DONE theo quyết định trước đó.

Giữ SPEC-003 ở `IN_PROGRESS` nếu còn thiếu bằng chứng thực tế, điều kiện nghiệm thu hoặc quyết định của Owner.

Không chuyển sang SPEC-004.

## 10. PHASE I — DISK MANAGEMENT

Owner từng gặp tình trạng ổ C từ hơn 60 GB trống xuống gần hết dung lượng vì cache Docker, emulator và build artifacts.

Bắt buộc tuân thủ AGENTS mục 8.

Ghi dung lượng ổ C và D trước và sau công việc.

Thực hiện đúng quy trình:

1. Báo cáo dung lượng bằng `scripts\cleanup_disk.ps1 -ReportOnly`.
2. Dọn cache có thể tái tạo bằng `scripts\cleanup_disk.ps1`.
3. Dùng `-PackageCaches` và `-ProjectBuild` khi thực sự cần.
4. Kiểm tra Docker disk usage và kích thước VHDX khi Docker khả dụng.

Lưu ý quan trọng từ kiểm toán Codex:

Lệnh `scripts\cleanup_disk.ps1 -CompactDocker` đứng riêng không thực sự compact trong phiên bản script hiện tại.

Script yêu cầu thêm `-AcceptDockerRestart`.

Khi đạt điều kiện cần compact theo AGENTS, kiểm tra lại implementation và tác động thực tế trước khi thực hiện vì thao tác này có thể dừng Docker Desktop và mọi WSL distro, đồng thời cần UAC.

Không tự xác nhận quyền thay Owner. Nếu cần Owner thao tác, báo rõ và ghi BLOCKED đối với riêng bước đó.

Không tự dừng workload của Owner.

Không xóa:

- Named Docker volumes.
- `arty_db-data`.
- `arty_redis-data`.
- Git stash.
- Untracked files của Owner.
- Fixture.
- Evidence.
- Dữ liệu cá nhân.
- Source videos chưa có phê duyệt xóa.

Không sử dụng `docker compose down -v`.

Không sử dụng `docker system prune --volumes`.

Chỉ dọn các tiến trình, file tạm và cache thuộc phạm vi được phép.

Nếu trước đó có script tạm của agent còn sót lại, xác minh chính xác quyền sở hữu trước khi xử lý.

Không tìm cách vượt qua permission guard để xóa file.

## 11. PHASE J — COMMIT, PUSH & VERIFY GITHUB

Owner đã cho phép Orchestrator commit và push toàn bộ công việc hợp lệ của Prompt 15 lên `origin/main`.

Không cần hỏi lại quyền commit hoặc push.

Chỉ Orchestrator được thao tác Git.

### J1. Pre-push validation

Trước khi push:

- Kiểm tra đúng repository và branch.
- Kiểm tra remote mới nhất.
- Đối chiếu diff.
- Kiểm tra staged diff.
- Kiểm tra untracked files.
- Chạy `git diff --check`.
- Chạy `uv run --no-project python scripts/check_docs_consistency.py`.
- Kiểm tra secrets và dữ liệu riêng tư.
- Kiểm tra dependency và lockfile ngoài phạm vi.
- Kiểm tra không xóa hoặc thay đổi nhầm tài liệu lịch sử.
- Kiểm tra các test quan trọng trong môi trường gần CI nhất có thể.

Ưu tiên các commit nhỏ, có ý nghĩa theo nhóm:

1. Multi-agent workflow optimization.
2. Motion and annotation integrity fixes.
3. Benchmark validation.
4. Remaining Prompt 14 fixes.
5. Subject reliability and dataset readiness.
6. Regression tests and evidence.
7. Documentation and handoff.

Điều chỉnh cách nhóm commit theo dependency thực tế.

Không commit code đang biết là hỏng.

Không stage toàn bộ một cách thiếu kiểm soát.

### J2. Push

- Push lên `origin/main`.
- Không force push.
- Không rewrite history.
- Không merge thay đổi ngoài phạm vi.
- Không đẩy file không thuộc công việc của Prompt 15.

Nếu remote tiến thêm trong lúc làm, kiểm tra thay đổi và xử lý an toàn.

### J3. CI monitoring

Sau khi push:

1. Xác nhận GitHub nhận đúng commit.
2. Xác nhận remote main trùng local HEAD.
3. Tìm GitHub Actions run của chính commit cuối.
4. Theo dõi toàn bộ job tới trạng thái kết thúc.
5. Nếu CI đỏ do thay đổi của Prompt 15, phân tích log, sửa đúng nguyên nhân, chạy lại test, commit và push tiếp.
6. Tiếp tục cho tới khi CI xanh hoặc có blocker thực sự.
7. Nếu commit tài liệu cuối kích hoạt CI mới, phải kiểm tra CI của commit tài liệu đó.
8. Kiểm tra lại Git status cuối cùng.

Không báo CI xanh dựa trên commit trước.

Không báo đã push nếu code, STATUS hoặc evidence còn nằm local.

Nếu Graphify tự re-index, kiểm tra lại trạng thái index khi có thể. Nếu chưa cập nhật, ghi rõ, không giả định index đã mới.

## 12. DEFINITION OF DONE FOR PROMPT 15

Prompt 15 cần đáp ứng các điều kiện sau trong phạm vi có thể thực hiện:

- Quy trình tối ưu đội agent đã được áp dụng thực tế và có tài liệu duy trì.
- Không thay đổi đội hình, model hoặc effort đã chốt.
- Graphify vẫn khả dụng cho cả 7 agent.
- W25–W29 được sửa và có regression test.
- P14-19 được xử lý.
- P14-20 được xử lý đúng phạm vi algorithm và contract.
- P14-22 có biện pháp giảm rủi ro thực tế và bằng chứng đúng mức.
- Không công nhận subject selection khi chưa đủ bằng chứng.
- Annotation export và comparison không chấp nhận dữ liệu mâu thuẫn.
- Benchmark từ chối số liệu thời gian vô lý.
- Công cụ gán nhãn sẵn sàng cho pilot.
- Không giả lập human accuracy.
- Không triển khai Rust.
- Không tích hợp pipeline chưa đủ điều kiện vào app release.
- Không thay đổi UI đã duyệt ngoài phạm vi.
- Các test khả dụng được chạy.
- Các hạn chế được ghi trung thực.
- Documentation và evidence được cập nhật.
- Disk cleanup được thực hiện trong phạm vi cho phép.
- GitHub nhận đủ thay đổi.
- CI của commit cuối được xác minh.
- SPEC-003 giữ đúng trạng thái.
- SPEC-004 chưa được khởi động.

Nếu thiếu video có consent, hai annotator thật, HLV, thiết bị ARM64 hoặc quyết định về telemetry, vẫn hoàn thành toàn bộ công việc kỹ thuật độc lập có thể làm.

Không dùng những điều kiện đó làm lý do dừng sớm toàn bộ Prompt 15.

## 13. FINAL REPORT — TRẢ LỜI OWNER BẰNG TIẾNG VIỆT

Sau khi hoàn thành, gửi báo cáo rõ ràng, dễ hiểu, trung thực.

### A. Executive summary

- Đã hoàn thành những gì.
- Chưa hoàn thành những gì.
- SPEC-003 đang ở trạng thái nào.
- Có thể chuyển SPEC-004 chưa và vì sao.

### B. Bug resolution

Lập bảng:

| ID | Mức độ | Tái hiện | Nguyên nhân | Giải pháp | Test | QA độc lập | Trạng thái |
|---|---|---|---|---|---|---|---|

Bao gồm W25–W29, P14-19, P14-20, P14-22 và các lỗi mới.

### C. AI reliability

- AI còn nguy cơ nhận nhầm người không.
- Những trường hợp nào bị từ chối.
- Những trường hợp nào được chấp nhận.
- Phần nào mới chỉ kiểm tra bằng synthetic.
- Phần nào đã kiểm tra inference thật.
- Phần nào có ground truth từ con người.
- Mức độ sẵn sàng tích hợp vào ứng dụng.

### D. Dataset

- Số video hợp lệ.
- Số nhóm cú sút độc lập.
- Số human annotation.
- Số coach-reviewed.
- Số disputed.
- Số clip còn thiếu.
- Hướng dẫn cụ thể Owner cần làm để chạy pilot 3–5 clip.

### E. Performance

So sánh Prompt 14 và Prompt 15 trên cùng điều kiện khi có thể.

Nêu rõ:

- Thời gian xử lý.
- Inference.
- Decode.
- Algorithm overhead.
- Memory.
- Ảnh hưởng của subject reliability.
- Regression nếu có.
- Có cần nghiên cứu Rust trong prompt tiếp theo hay chưa và bằng chứng.

Không triển khai Rust.

### F. Multi-agent efficiency

| Agent | Model thực tế | Effort | Lượt gọi | Token mới | Compact | Công việc | Kết quả |
|---|---|---|---:|---:|---:|---|---|

Đối chiếu với Prompt 14.

Nêu rõ:

- Tối ưu nào đã áp dụng.
- Tối ưu nào chưa có hiệu lực.
- Có giảm token hay không.
- Có giảm số lần compact hay không.
- Agent nào được dùng nhiều nhất.
- Agent nào không cần kích hoạt.
- Graphify được dùng ở đâu.
- Skills và MCP nào thực sự có ích.
- Điểm nghẽn còn lại.
- Mức độ tin cậy của phép so sánh chi phí.

Không bịa số token, cache hoặc quota nếu không lấy được.

### G. Test results

Bảng riêng từng môi trường với số PASS, FAIL, SKIP, NOT RUN và BLOCKED.

### H. Security and privacy

Các vấn đề phát hiện, đã sửa, còn mở và dữ liệu nào chưa được phép sử dụng.

### I. Files changed

Liệt kê nhóm file, mục đích và đường dẫn evidence đầy đủ.

### J. GitHub

- Danh sách commit.
- Commit cuối.
- Link GitHub commit.
- Link GitHub Actions.
- Trạng thái từng CI job.
- Local HEAD.
- Remote main.
- Working tree.
- Trạng thái Graphify nếu xác minh được.

### K. Disk cleanup

- Dung lượng C trước/sau.
- Dung lượng D trước/sau.
- Những cache đã dọn.
- Docker VHDX.
- Những việc còn bị chặn.

### L. Remaining blockers and recommendation

Đưa ra danh sách ưu tiên cho Prompt 16 dựa trên kết quả thật.

Phân biệt:

- Có thể tiếp tục lập trình ngay.
- Cần Owner cung cấp dữ liệu.
- Cần HLV duyệt.
- Cần thiết bị thật.
- Cần quyết định kiến trúc.

Không tự bắt đầu Prompt 16.

## FINAL INSTRUCTION

Hãy thực hiện toàn bộ Prompt 15 với sự chủ động cao.

Ưu tiên chất lượng kỹ thuật, tính toàn vẹn của dữ liệu, khả năng kiểm chứng và hiệu quả sử dụng subscription.

Không overengineering.

Không mở rộng kiến trúc khi chưa có bằng chứng cần thiết.

Không che lỗi bằng fallback, skip test, thay đổi fixture, giảm tiêu chuẩn hoặc điều chỉnh benchmark sau khi đã thấy kết quả.

Không báo hoàn thành dựa trên việc code đã được viết.

Mỗi kết luận quan trọng phải có bằng chứng tương ứng.

Sử dụng đội agent đúng chuyên môn, tối ưu context, hoàn thành công việc trong phạm vi Owner đã duyệt, cập nhật đầy đủ Markdown, kiểm thử kỹ, commit, push GitHub và theo dõi CI trước khi báo cáo cuối cùng.

Bắt đầu thực hiện ngay.
