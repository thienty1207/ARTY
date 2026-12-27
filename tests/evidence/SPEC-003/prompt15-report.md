# Prompt 15 · báo cáo

Prompt 15 chia ba phiên theo quyết định của Owner ngày 27/12/2026. Yêu cầu đầy đủ, nguyên văn: [phạm vi đã duyệt](prompt15-scope.md). Tiến độ chung: [STATUS](../../../docs/STATUS.md).

| Phiên | Phạm vi | Trạng thái |
|---|---|---|
| **15A** | Phase A: cách vận hành đội agent; xóa năm clip; lệnh nén Docker | xong 27/12/2026, báo cáo này |
| **15B** | Phase B, C: W25–W29, P14-19, P14-20 | **chưa bắt đầu** |
| **15C** | Phase D, E: P14-22, dữ liệu và gán nhãn | **chưa bắt đầu** |

SPEC-003 giữ `IN_PROGRESS`. 15A không đổi mã ứng dụng, engine, hợp đồng, giao diện, model hay ngưỡng nào.

# Phiên 15A

| Mục | Nội dung |
|---|---|
| Ngày | 27/12/2026 (UTC+7) |
| Nền | `77c04d3`, cây sạch, trùng `origin/main`; stash của Owner còn nguyên |
| Môi trường | Windows 11 Pro, RAM 15,3 GB, Claude Code 2.1.358, Node, `uv`, Python 3.14; Docker, emulator và Gradle không bật |
| Kiểm hook | `guard/check` từ chối đúng; phiên chính chạy `claude-opus-5-6` · `xhigh` như cấu hình |
| Graphify | index ở `77c04d3`, trùng HEAD |

## Đội agent: nguyên nhân tốn token

Đo lại 14 lượt chuyên gia trong phiên chính của Prompt 14 bằng [`scripts/agent_usage.py`](../../../scripts/agent_usage.py) (6,60 triệu token mới):

| Nguồn token mới | Triệu | Tỷ lệ |
|---|---:|---:|
| Nội dung đọc và làm thêm | 3,33 | 51 % |
| Nạp lại cả ngữ cảnh vì cache 5 phút hết hạn trong lúc chờ | 1,81 | 27 % |
| Nạp lại sau khi bị tóm tắt | 0,99 | 15 % |
| Khởi động | 0,46 | 7 % |

- **Đọc quá rộng lúc đầu là nguyên nhân lớn nhất, và báo cáo Prompt 14 chưa thấy.** Mỗi lượt đọc 95–550 nghìn ký tự trong 5 lượt gọi đầu; tính cả phiên trước, 12 trong 16 lượt có việc thật vượt 100k token ngay ở lượt gọi thứ 3–6. Hơn một phần ba số ký tự đến từ Bash (nhiều file in ra một lần).
- Con số "2,8 triệu nạp lại" của Prompt 14 gộp hai nguồn khác nhau: 1,81 do chờ và 0,99 do tóm tắt.
- Tin nhắn dài của Owner được Claude Code chép vào ngữ cảnh của từng chuyên gia. Prompt 15 nguyên văn khoảng 49 nghìn ký tự, nên prompt bàn giao cho 15B, 15C phải ngắn.

## Đội agent: đã đổi gì

Đội hình, model, effort, skill, công cụ, quyền, hook và Graphify của cả bảy agent **giữ nguyên**. Chỉ đổi lời dẫn:

| Quy tắc mới | Ở đâu |
|---|---|
| Một gói một mục tiêu; đầu vào là `path:từ-đến`; gói có thêm hành vi mong đợi; nhắm dưới khoảng 100k token, chia nhỏ khi riêng phần đọc quá khoảng 80 nghìn ký tự | [`arty-orchestrator.md`](../../../.claude/agents/arty-orchestrator.md) |
| Lệnh dự kiến trên khoảng 4 phút do Orchestrator chạy; một việc nặng mỗi lúc theo RAM; chạy như CI (không NumPy, rồi stack Linux) trước khi push backend | như trên |
| Khi nào gọi tiếp, khi nào gọi mới; QA một lần mỗi nhóm thay đổi, nhận yêu cầu chứ không nhận kết luận; đồ QA viết do người khác kiểm | như trên |
| Đọc theo đoạn, bàn giao sớm, trả lệnh dài qua `Needs run` | sáu file chuyên gia (phần dùng chung) |
| Đọc theo phạm vi: phần nào đọc trọn, phần nào đọc theo mục | [`AGENTS.md`](../../../AGENTS.md#1-read-before-write--continuity) §1 |
| Số đo, cách đo, cách nạp lại cấu hình, dành cho Owner | [`multi-agent.md`](../../../docs/agents/multi-agent.md#ngữ-cảnh-và-quota) |

Các mốc 100k, 80 nghìn ký tự, 4 phút và 5 phút là hướng dẫn mềm, có câu cấm bỏ test bắt buộc để giữ mốc.

**Đã cân nhắc và không làm:**

- *Cache 1 giờ cho chuyên gia* (`experimental.cacheTtl: 1h`). Ước tính trên 14 lượt trên, theo hệ số giá API (ghi 5 phút 1,25; ghi 1 giờ 2; đọc 0,1): phần token vào đắt hơn khoảng 16 %; chỉ lượt Android rẻ hơn rõ (khoảng 30 %). Hệ số tính vào quota thuê bao không được công bố, nên đây không phải ước tính quota.
- *Bỏ Graphify khỏi chuyên gia* để khởi động nhẹ hơn: Owner giữ cho cả bảy agent, và khởi động chỉ chiếm 7 %.

## Nạp lại cấu hình: tài liệu và thực tế

[Tài liệu Anthropic](https://code.claude.com/docs/en/sub-agents) nói Claude Code theo dõi `.claude/agents/` và lượt gọi sau dùng bản mới, không cần mở lại. Đã thử trong phiên này (2.1.358, mở bằng `--resume`):

| Lần | Sau khi sửa file | Lời dẫn mới | Hook thêm vào file agent |
|---|---:|---|---|
| 1, DevOps | 4 giây | không thấy | không chạy |
| 2, DevOps | 20 giây | không thấy | không chạy |
| 3, QA | 41 giây | không thấy | không chạy |
| 4, phiên `claude -p` mới | — | Orchestrator và QA đều trích đúng câu mới | không thử |

Nguyên nhân ở lần 1–3 chưa rõ, và chưa thử một phiên mới mở rồi sửa file giữa chừng. Hook ghi dấu là một mục thêm tạm bên cạnh hook bảo vệ, đã gỡ; hook bảo vệ không bị tắt. **Phạm vi hiệu lực:** quy tắc mới có hiệu lực từ phiên mở sau commit này. Hai gói việc của 15A chạy bằng lời dẫn cũ của chuyên gia, nhưng gói việc đã viết theo mẫu mới.

## Kiểm độc lập

QA kiểm `scripts/agent_usage.py` do Orchestrator viết, tính lại bằng mã riêng: `requests`, `new`, `read`, `out`, `peak`, `compactions` khớp tuyệt đối ở cả 15 lượt (tổng 826 / 9.249.298 / 104.791.810 / 1.377.974 / 371.988 / 25). QA tìm 7 điểm, đều được xử lý trước khi commit:

| Điểm QA nêu | Xử lý |
|---|---|
| F1 cột phút sai vì bản ghi mở đầu bằng tin cũ hàng giờ | tính từ yêu cầu đầu tới trả lời cuối; thêm cột chờ; có test |
| F2 mất trả lời khi nội dung có ký tự xuống dòng Unicode; dòng hỏng bị bỏ qua im lặng | cắt theo `\n`; đếm và báo ra stderr; test của QA |
| F3 lỗi in ra đường dẫn máy khi bản ghi hoặc meta hỏng | đọc an toàn từng dòng; test của QA |
| F4 ghi cache lẫn 5 phút và 1 giờ tính sai giá; F5 trả lời ngược thứ tự thời gian | sửa; test của QA |
| F6 yêu cầu tóm tắt không có trong bản ghi; F7 chi phí không cân giữa các model, hai đầu khoảng thời gian đều tính | ghi rõ ở đầu file; `--until` không tính đầu cuối; có test |

Sáu test QA thêm đỏ trên bản đầu, xanh sau khi sửa. Kiểm tra mới trong `claude_agents.test.mjs` đỏ 7/7 trên file agent cũ, xanh trên bản mới.

## Kết quả kiểm thử của 15A

| Kiểm | Lệnh | Kết quả |
|---|---|---|
| Cấu hình agent, vùng file, quyền, hook, model, effort, Graphify, mẫu bàn giao | `node --test tests/harness/*.test.mjs` | PASS 55, SKIP 0 (đội agent 42) |
| Harness Python | `uv run --no-project python -m unittest discover -s tests/harness -p "test_*.py"` | PASS 247 (233 cũ, 14 mới) |
| File agent | `claude plugin validate .claude/agents` | PASS |
| Phiên thật với cấu hình mới | `claude -p` chỉ đọc, gọi một chuyên gia | PASS: Orchestrator Opus 5.6 `xhigh`, QA Sonnet 5.6 `high`, theo bản ghi phiên |
| Tài liệu | `scripts/check_docs_consistency.py` | PASS 22/22 |
| Ruff cho `scripts/` | `uv run ruff check ../scripts`, `ruff format --check` | PASS |
| Phạm vi 15B, 15C chép đủ | so từng dòng với bản gốc, đúng thứ tự | PASS 979/979 dòng |
| Bộ dữ liệu sau khi xóa clip | `app.tools.dataset check` | PASS |
| Backend, Flutter | CI của `dfdc302` | PASS ([số liệu](#git-và-ci)); NOT RUN trên máy vì không đổi mã liên quan |
| Android (emulator) | — | NOT RUN: không đổi mã liên quan |
| Hook trong file agent ở phiên mới, sáu chuyên gia chạy đủ | — | NOT RUN: hook không đổi, đã thử ở Prompt 13.5 và 14; bốn chuyên gia không có việc |

## Mức dùng của 15A

Đo bằng `scripts/agent_usage.py` từ 08:45 (lúc Owner duyệt) tới 09:15, trước khi commit; đơn vị nghìn token. Bước commit, push và theo dõi CI chưa tính vào đây.

| Lượt chạy | Lượt gọi model | Token mới | Trong đó nạp lại | Đọc từ cache | Đỉnh ngữ cảnh | Tóm tắt | Phút | Chờ (phút) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Orchestrator (Opus 5.6 `xhigh`) | 55 | 463 | 159 (34 %) | 12.404 | 365 | 1 | 24,1 | 5,5 |
| QA: kiểm công cụ đo | 15 | 105 | 0 | 1.043 | 105 | 0 | 5,2 | 0 |
| DevOps: hai lần thử nạp lại cấu hình | 4 | 67 | 0 | 85 | 41 | 0 | < 0,1 | 0 |
| **Tổng** | **74** | **636** | **159 (25 %)** | **13.533** | | **1** | | |

- Bảng cộng cả lần ghi cache vào "token mới". Phiên `claude -p` riêng để thử cấu hình: 84 nghìn token mới, không nằm trong bảng.
- 4 lần gọi chuyên gia, gồm 3 lần chỉ để thử cấu hình và 1 gói việc thật. QA nêu 7 điểm; 1 vòng sửa.
- **Orchestrator là phần tốn nhất, 73 % token mới.** Phiên này nối tiếp phiên Prompt 14 nên bắt đầu với ngữ cảnh đã lớn, đỉnh 365 nghìn, và phần nạp lại 159 nghìn là do bị tóm tắt một lần. Vì vậy 15B nên chạy ở phiên mới.

**Chưa kết luận được đội rẻ hơn hay nhanh hơn trước:** 15A là việc cấu hình và tài liệu, khác hẳn khối lượng Prompt 14. Điều quan sát được: gói QA theo mẫu mới xong trong 15 lượt gọi và 5 phút, đỉnh 105k token, không bị tóm tắt, một vòng sửa. 15B là phép thử thật đầu tiên.

## Năm clip trận đấu

Owner chọn xóa ngày 27/12/2026. Trước khi xóa: SHA-256 của từng clip khớp bản ghi trong Git trước `0eec5d6` (`dataset.json`) và file `.facts.json`; SHA-256 của bản gốc khớp `sources.json` cùng thời điểm.

| Clip | Bản gốc | Trong repo (Git bỏ qua) | Bản sao trong thư mục tạm của agent |
|---|---|---:|---:|
| `real_beach_penalty_a` | `beach-31.webm` | 3 | 9 |
| `real_beach_penalty_b` | `beach-32.ogv` | 3 | 9 |
| `real_set_piece_60fps` | `set-piece-60fps.webm` | 3 | 10 |
| `real_penalty_50fps` | `penalty-50fps.ogv` | 3 | 9 |
| `real_penalty_480p` | `penalty-cup-2010.webm` | 3 | 10 |

- Xóa 62 file, 299 MB: clip, bản gốc, `.facts.json`, pose JSON, ảnh overlay và ảnh xem trước.
- Kiểm lại bằng cách băm riêng 4.573 file: 0 bản sao còn lại. Năm clip `lic-*` và hai nguồn đã đăng ký vẫn khớp checksum.
- Không đụng: Git (video chưa từng vào Git, số đo tổng hợp giữ nguyên, lịch sử không viết lại).
- **Còn lại, chưa xóa vì ngoài năm clip đã duyệt:** 11 video ứng viên khác tải từ Wikimedia Commons lúc khảo sát ở Prompt 14 (thư mục tạm của agent, không dùng, không đăng ký) và clip thử cắt từ một trong số đó. Bản ghi phiên Claude Code trên máy có thể còn ảnh agent đã xem.

## P15-01 · lệnh nén Docker không nén gì

`AGENTS.md` §8, `CONVENTIONS.md`, `developer-tooling.md` và báo cáo Prompt 14 ghi `cleanup_disk.ps1 -CompactDocker`. Script cố ý bỏ qua bước này khi thiếu `-AcceptDockerRestart` (Codex phát hiện). Đã sửa cả bốn nơi; §8 ghi thêm tác động (dừng Docker Desktop và mọi bản WSL), UAC và điều kiện phải có Owner đồng ý trong phiên. Script không đổi. Các dòng lịch sử trong STATUS giữ nguyên.

## Đính chính báo cáo Prompt 14

- "Gói nhỏ rẻ hơn gói to 2–5 lần" → khoảng 1,3–5 lần giữa những việc khác nhau, chưa chứng minh quan hệ nhân quả.
- Lệnh nén Docker ở mục Ổ đĩa (P15-01).

## Git và CI

| Commit | Nội dung |
|---|---|
| `14588e9` | `scripts/agent_usage.py` và test |
| `dfdc302` | quy tắc đội agent, AGENTS §1 và §8, tài liệu đội |
| commit ngay sau `dfdc302` | báo cáo này, phạm vi 15B và 15C, đính chính, STATUS; chỉ có tài liệu |

CI của `dfdc302` ([run 52043152771](https://github.com/thienty1207/ARTY/actions/runs/52043152771)): xanh cả ba job. Backend trên Linux 1.774 đạt, 54 bỏ qua; môi trường không NumPy 901 đạt, 103 bỏ qua; cách ly test 17/17; Flutter 1.689 đạt; harness Node 55, Python 247. CI của commit tài liệu: xem [trang Actions](https://github.com/thienty1207/ARTY/actions).

# Bàn giao cho 15B

Yêu cầu: [mục 3](prompt15-scope.md#3-phase-b--fix-w25w29), [mục 4](prompt15-scope.md#4-phase-c--resolve-prompt-14-remaining-issues) và Điều chỉnh 4, 7. Chưa có dòng mã nào của phần này.

## Đã tái hiện tại `77c04d3` (27/12/2026)

| ID | Cách làm | Thấy | Chỗ gây lỗi |
|---|---|---|---|
| W25 | `clip(kick)` của `tests/support/pose_synthetic.py`, `analyze_clip(..., dominant_foot="right", contact_pts_ms=1600)`; đặt visibility và presence của landmark 26 về 0 ở mọi khung, thêm 26 vào `unusable.low_presence`, giữ motion cũ | `ClipAnalysis` nhận 170,003°, 78/78; tính lại ra `unknown`, `landmarks_unusable`, 0/78 | `backend/app/modules/analysis/result.py:41` chỉ xét `frame.status` |
| W26 | hai bản xuất từ `_export(..., *ONE_KICK, *LEG)` của `tests/unit/test_annotation_compare.py`; đổi `dataset_item.annotation.reference.angles[0].degrees` của B từ 90 thành 5 | `agreed`, mã 0 | `backend/app/tools/annotation/compare.py:46` (`_own_item`) chỉ xét fixture, checksum, người gán |
| W27 | hai góc cùng chỉ số, cùng 120 ms, 10° và 90°; đảo thứ tự | `agreed` mã 0 ↔ `disputed` mã 1 | `compare.py:128` (`values`) ghi đè trong dictionary |
| W27 | xóa `swing` khỏi `labels.phases` của B | A–B lỗi `KeyError`, mã 2; B–A `agreed`, mã 0 | `compare.py:120` duyệt pha của phía A |
| W28 | swing 560–720 ms ± 80, chạm bóng ở khung 23 (920 ms) ± 40 | `problems()` trả rỗng | `backend/app/tools/annotation/labels.py:372` chỉ có hai luật chạm bóng |
| W29 | `wall_ms` của hai phần pair là 120, của pair là 130 | PASS 56/56 | `scripts/spike_bench.py:1010` (`_pair_problem`) chỉ đòi tổng ≥ phần dài nhất |
| W29 | một lượt đơn: `inference_ms` 9999, `total_ms` 10 | PASS 56/56 | `spike_bench.py:791` (`_timing_problems`) không so các khâu với tổng |

Điều cần biết trước khi làm:

- **W29:** dữ liệu mẫu của chính harness đã phi lý (`tests/harness/test_spike_bench.py:231`: mọi lượt kể cả pair đều 120 ms; mỗi khâu bằng tổng). Sửa mẫu cho hợp lý và giữ bản phi lý làm negative test (Điều chỉnh 7).
- **Dữ liệu Prompt 14:** kiểm nhanh bằng bất biến dự kiến cho thấy 144 lượt có thời gian từng khâu đều hợp lý và 12 pair dài hơn tổng hai phần 23–69 ms. Đây chưa phải kiểm toán chính thức. Số đo từng lượt của phiên 168 lượt còn đủ trong Git (`benchmarks/prompt14-android-release-runs.json`); file pose thô của nó đã bị xóa khi dọn đĩa ngày 26/12/2026, nên checksum và nội dung pose không kiểm lại được. Phiên thử ngắn 48 lượt (`prompt14-short-plan2.json`) chỉ còn kế hoạch, kết luận và số tổng hợp (min, trung vị, max của 2 vòng): không kiểm lại được từng lượt ([lý do](#ổ-đĩa)).
- **P14-20:** trung vị thường ở `backend/app/modules/motion/metrics.py:119` và `frontend/lib/features/motion/domain/metrics.dart:140`. Chỉ `trunk_lean_image_plane` có dấu (−180 đến 180°). Owner cho sửa thẳng và tăng `method_version` riêng cho chỉ số này.
- **P14-19:** ba giá trị là `measured` với `min_visibility` 0, tên phương pháp pha lạ, `method_version` âm (`backend/app/modules/motion/domain.py:93` trở đi, và bộ đọc Dart).

Gói việc gợi ý, theo thứ tự, mỗi gói một mục tiêu: W25 và P14-19 (AI & CV) → W26, W27, W28 (AI & CV) → P14-20 cả Python và Dart (AI & CV) → W29 và kiểm toán số cũ (QA viết, AI & CV hoặc Orchestrator kiểm) → QA kiểm chung một lượt.

## Tiêu chí còn lại

- **15B:** tám bước cho mỗi lỗi ở [mục 3](prompt15-scope.md#3-phase-b--fix-w25w29); các test bắt buộc của W25–W29, C1, C2; mọi fixture cũ vẫn đọc được; Python và Dart khớp; kiểm toán timing Prompt 14; QA độc lập; bộ test backend (có và không có NumPy, Linux), Flutter, harness; CI của commit cuối.
- **15C:** [mục 5](prompt15-scope.md#5-phase-d--p14-22-wrong-subject-detection) và [mục 6](prompt15-scope.md#6-phase-e--dataset--human-annotation-readiness) với Điều chỉnh 5: chẩn đoán đứng riêng, 18 ca, hướng dẫn quay song ngữ, đề xuất ADR về nhãn và cách chọn người sút, rà luồng gán nhãn, hướng dẫn 17 bước cho 3–5 cú sút, mẫu báo cáo độ chính xác, báo cáo quyết định Rust (chỉ tài liệu).

## Chờ Owner

1. Xóa hay giữ 11 video ứng viên còn trong thư mục tạm (không chặn việc nào).
2. Nén Docker: cần Owner có mặt bấm UAC. Chưa gấp.
3. Cho 15C: 3–5 cú sút có đồng ý bằng văn bản và hai người gán nhãn. Thiếu thì phần công cụ vẫn làm được.
4. Vẫn mở từ trước: máy Android thật, telemetry MediaPipe (ADR-010), HLV duyệt ngưỡng (ADR-030).

## Ổ đĩa

| | Trước dọn | Sau dọn |
|---|---:|---:|
| C còn trống | 94,1 GB | 96,0 GB |
| D còn trống | 74,3 GB | 74,3 GB |

Đã xóa tám thư mục thử tạm của chính agent, gần hết từ Prompt 14 (bản dựng, bản sao dữ liệu, kết quả chạy lại). `cleanup_disk.ps1` chạy đủ các bước nhưng không có gì để xóa: Docker, emulator và Gradle không chạy trong phiên này. Giữ nguyên volume, fixture, bằng chứng và stash. **BLOCKED:** nén `docker_data.vhdx` (23,0 GB), cần Owner đồng ý và bấm UAC; chưa gấp vì ổ C còn trên 30 GB.

**Sơ suất của Orchestrator:** tám thư mục trên bị xóa trước khi xem bên trong. Tra lại bản ghi phiên thì một thư mục còn giữ dữ liệu thô chưa có trong Git: từng lượt và pose của phiên thử ngắn 48 lượt, pose của các lượt thử luồng CPU, GPU và độ ổn định ở Prompt 14. Số tổng hợp của chúng vẫn ở `benchmarks/prompt14-{short-plan2,android-trials,android-stability,pose-parity}.json`; không kết luận nào của Prompt 14 thay đổi, nhưng các số đó không tính lại được từ dữ liệu gốc. Phiên 168 lượt, dùng cho kết luận về tốc độ, không bị ảnh hưởng. Từ 15B: xem nội dung thư mục trước khi xóa.
