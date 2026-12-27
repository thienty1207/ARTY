# Prompt 15 · báo cáo

Prompt 15 chia ba phiên theo quyết định của Owner ngày 27/12/2026. Yêu cầu đầy đủ, nguyên văn: [phạm vi đã duyệt](prompt15-scope.md). Tiến độ chung: [STATUS](../../../docs/STATUS.md).

| Phiên | Phạm vi | Trạng thái |
|---|---|---|
| **15A** | Phase A: cách vận hành đội agent; xóa năm clip; lệnh nén Docker | xong 27/12/2026 ([chi tiết](#phiên-15a)) |
| **15B** | Phase B, C: W25–W29, P14-19, P14-20 | xong 27/12/2026 ([chi tiết](#phiên-15b)) |
| **15C** | Phase D, E, F2, F3: P14-22, dữ liệu và gán nhãn | xong 27/12/2026 ([chi tiết](#phiên-15c)); **P14-22 còn mở** |

SPEC-003 giữ `IN_PROGRESS`. 15A không đổi mã ứng dụng, engine, hợp đồng, giao diện, model hay ngưỡng nào. 15B đổi bộ đọc kết quả, công cụ nội bộ và trung vị góc nghiêng thân; không đổi model, thuật toán pha, ngưỡng hay giao diện. 15C chỉ thêm thử nghiệm đứng riêng, công cụ nội bộ và tài liệu.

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

*Đã dùng xong; giữ làm lịch sử. Kết quả: [Phiên 15B](#phiên-15b).*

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

# Phiên 15B

| Mục | Nội dung |
|---|---|
| Ngày | 27/12/2026 (UTC+7) |
| Nền | `3298343`, cây sạch, trùng `origin/main`; stash của Owner còn nguyên |
| Yêu cầu | [mục 3](prompt15-scope.md#3-phase-b--fix-w25w29), [mục 4](prompt15-scope.md#4-phase-c--resolve-prompt-14-remaining-issues), Điều chỉnh 4 và 7 |
| Môi trường | Windows 11 Pro, Python 3.14 (`uv`, có và không có NumPy 2.5.5), Flutter, Node; Docker, emulator và Gradle không bật |
| Không đổi | model, engine đo góc khớp, thuật toán pha, quy tắc độ tin cậy, ngưỡng, JSON Schema, giao diện app, Kotlin, fixture và số đo cũ |

SPEC-003 giữ `IN_PROGRESS`.

## Kết quả từng lỗi

Mỗi lỗi: dựng lại được trước khi sửa, viết test đỏ trên mã cũ, sửa, chạy xanh, rồi QA khác người viết kiểm.

| ID | Nguyên nhân | Sau khi sửa | Đỏ trên mã cũ |
|---|---|---|---|
| **W25** | Bộ đọc chỉ xét trạng thái khung, không xét điểm khớp có được phép dùng hay không | Tính lại từng góc, số khung dùng được, `min_visibility`, trung vị và số khung thấy chân sút trong mỗi pha từ chính `pose` đi kèm. Vẫn đọc được khi máy không có NumPy | [100, thêm 2 chạy riêng](logs/prompt15-w25-red.txt) |
| **P14-19** | Không có danh sách phương pháp và phiên bản hợp lệ | Danh sách theo cặp (phương pháp, phiên bản) cho góc và pha; `measured` với `min_visibility` 0 chỉ được nhận khi các điểm khớp đúng là như vậy | cùng log W25 |
| **W26** | So hai bản xuất mà không kiểm mục dataset nhúng trong đó | [`reader.py`](../../../backend/app/tools/annotation/reader.py): dựng lại bản nháp từ `labels`, xuất lại, đòi giống hệt | [90](logs/prompt15-w26-w27-red.txt) |
| **W27** | Ghi đè trong dictionary; duyệt theo phía A | Cả hai file luôn được kiểm trước; A–B và B–A cho cùng mã lỗi, cùng mã thoát, không ghi file khi từ chối | cùng log W26 |
| **W28** | Chỉ có luật chạm bóng trước cú vung | Chạm bóng nằm hẳn sau cú vung (kể cả sai số người gán tự ghi) là dấu hiệu cần xem lại: phải sửa mốc hoặc ghi lý do mới xuất được; nhãn giữ nguyên; `dataset check` và `evaluate` liệt kê ở `review`. [Ảnh trang công cụ](ui/prompt15-annotation-late-contact.png) | [32](logs/prompt15-w28-red.txt) |
| **P14-20** | Trung vị thường trên một góc quay vòng | `trunk_lean_image_plane` phiên bản 2: hướng gần mọi giá trị nhất theo vòng tròn, quyết định bằng số nguyên phần nghìn độ nên Python, Dart và bộ đọc luôn giống nhau; không có hướng duy nhất thì `unknown` | [Python 55, Dart 59](logs/prompt15-p14-20-red.txt) |
| **W29** | Mỗi thời gian được xét riêng | Các khâu, tổng, thời gian tường và hai nửa của pair phải chứa được nhau; sai số cho phép chỉ là làm tròn 0,005 ms mỗi số | [20 test, 26 ca con](logs/prompt15-w29-red.txt) |

**Lỗi mới, tìm và sửa trong 15B** ([log đỏ](logs/prompt15-qa-red.txt), 25 test):

| ID | Lỗi | Người tìm |
|---|---|---|
| P15-02 | Clip chỉ có một khung dùng được không bao giờ qua được bộ kiểm benchmark, vì máy ghi `null` cho thời gian "ấm" | QA (gói W29) |
| P15-03 | Số nguyên khổng lồ trong bản xuất làm `compare` văng traceback, mã thoát 1 thay vì 2 | QA độc lập |
| P15-04 | `review` bỏ sót mục khi mốc đầu cú vung có sai số rộng | QA độc lập |
| P15-05 | Mục dataset sai kiểu vẫn được ghi ra file `disputed` mà `dataset check` từ chối | QA độc lập |
| P15-06 | Hai bản xuất có thời gian khung không thể thuộc một video vẫn được so | QA độc lập |
| P15-07 | Thiếu mốc hết `swing` nhưng có mốc bắt đầu `follow_through`: chạm bóng muộn đi qua âm thầm | QA độc lập |
| P15-08 | Tên sự kiện ở biên pha để trống vẫn được nhận | QA độc lập |

## P14-20: giữ dữ liệu cũ

- Chỉ chỉ số này lên phiên bản 2; sáu góc khớp giữ phiên bản 1. Tài liệu phiên bản 1 vẫn đọc theo quy tắc cũ. [Quy tắc phiên bản](contracts/README.md).
- `motion_cases.v1.json.gz` và mọi fixture cũ không đổi một byte. Test nêu đích danh hai khác biệt duy nhất so với đáp án cũ: số phiên bản ở các dòng góc thân, và một số phụ của ca `upside_down_sway` (độ lệch khi rung thử điểm khớp, 4,289° → 1,14°; kết luận không đổi). Không góc thân nào trong 40 ca cũ đổi giá trị.
- Fixture mới, đọc bởi cả hai ngôn ngữ: [`motion_median_cases.v1.json`](../../contract/motion_median_cases.v1.json) (23 ca giá trị, 3 clip quanh ±180°).

## Kiểm toán lại thời gian benchmark cũ (W29)

Emulator API 37 x86_64 trên laptop, APK release; không phải điện thoại. File: [`prompt15-timing-audit.json`](benchmarks/prompt15-timing-audit.json).

Mỗi phiên (Prompt 14 và Prompt 13): 168 lượt, 156 thành công, 12 bị từ chối đúng dự kiến, 144 lượt có thời gian từng khâu, 12 dòng pair. **Vi phạm: 0.** Độ dư nhỏ nhất:

| Quy tắc | P14 (ms) | P13 (ms) |
|---|---:|---:|
| tổng ≥ các khâu cộng lại | 34,70 | 30,52 |
| tiền xử lý ≥ bốn bước con | 19,14 | 16,46 |
| thời gian tường ≥ tổng + ghi kết quả | 82,62 | 86,74 |
| pair ≥ hai nửa cộng lại | 23,03 | 22,23 |

**Không kiểm lại được:** file pose của các lượt đã bị xóa khi dọn đĩa ngày 26/12/2026, nên checksum và nội dung pose không xác minh được nữa. File lượt chạy không lưu số khung đã phân tích, nên luật đếm khung chỉ áp ở dạng chặt nhất cho clip dài. `prompt14-short-plan2.json`, các bảng tổng hợp và các lượt thử chỉ còn trung vị, nhỏ nhất, lớn nhất. Dữ liệu Prompt 13 và 14 không bị sửa.

## Kiểm độc lập

| Ai kiểm | Phần | Cách làm | Kết quả |
|---|---|---|---|
| QA 1 | W25, P14-19, P14-20 | tự viết bộ sinh và cách tính vét cạn; khoảng 53.000 tài liệu do engine Python và Dart viết | 0 tài liệu bị từ chối oan; trung vị khớp vét cạn ở 151.364 ca (Python) và cùng các ca đó ở Dart |
| QA 2 | W26–W28, P15-02 | 4.000 phiên gán nhãn ngẫu nhiên, 3.458 lần đổi một giá trị, 1.210 cặp đảo chiều, trang thật trong trình duyệt | 0 bản hợp lệ bị từ chối; P15-03 tới P15-07 |
| Orchestrator | W29 (QA viết) | đọc từng luật cạnh mã Kotlin, chạy lại hai bản dựng lỗi | đúng thứ tự đo của máy; bổ sung P15-02 |
| Orchestrator | P15-03 tới P15-08 (Orchestrator sửa) | chạy lại chính script của QA 2 trên bản đã sửa | 4.586 bản xuất hợp lệ, 0 bị từ chối oan; 1.210 cặp đảo chiều, 0 lệch; mọi bản dựng lỗi ra đúng kết quả. Script chỉ đổi một dòng cho khớp luật P15-07 |

Đọc kết quả clip 60 giây, 60 khung/giây (4,7 MB) mất khoảng 0,5 giây trên laptop.

## Kết quả kiểm thử của 15B

| Kiểm | Môi trường | Kết quả |
|---|---|---|
| Backend, không NumPy (như CI) | Windows, Python 3.14 | PASS 1.117, SKIP 106 |
| Backend, có NumPy 2.5.5 | Windows, Python 3.14 | PASS 2.061, SKIP 27 |
| Backend trên Linux, tích hợp, cách ly test | CI | xem [Git và CI](#git-và-ci-của-15b); NOT RUN trên máy vì Docker không bật |
| Ruff, format, Pyright | Windows | PASS, 0 lỗi |
| `flutter test`, `flutter analyze`, `dart format` | Windows | PASS 1.721, SKIP 1; 0 cảnh báo |
| Python và Dart cùng số | Windows | PASS: 40 ca cũ lệch 0,0; 60.000 bộ giá trị ngẫu nhiên giống hệt |
| Harness | Windows | PASS Python 269, Node 55 |
| Trang gán nhãn | Chromium, clip vẽ, không có video thật | PASS: báo đúng, chặn xuất, cho xuất khi có ghi chú |
| Tài liệu | `scripts/check_docs_consistency.py` | PASS 22/22 |
| Android (emulator), điện thoại thật | — | NOT RUN: không đổi Kotlin; máy thật do Owner hoãn |
| Độ chính xác trên người thật | — | NOT EVALUATED: chưa có nhãn của người |

## Mức dùng của 15B

Đo bằng `scripts/agent_usage.py` từ 10:05 tới lúc viết phần này (khoảng 12:35); nghìn token, "mới" gồm cả ghi cache.

| Lượt chạy | Lượt gọi model | Token mới | Trong đó nạp lại | Đỉnh ngữ cảnh | Tóm tắt | Phút |
|---|---:|---:|---:|---:|---:|---:|
| Orchestrator (Opus 5.6 `xhigh`) | 67 | 392 | 97 (25 %) | 365 | 1 | 141 |
| AI & CV: W25, P14-19 | 23 | 231 | 49 | 167 | 1 | 16 |
| AI & CV: W26, W27, rồi W28 | 34 | 306 | 40 | 164 | 1 | 23 |
| AI & CV: P14-20 | 39 | 294 | 43 | 166 | 1 | 27 |
| QA: W29 | 30 | 221 | 46 | 165 | 1 | 20 |
| QA 1, kiểm độc lập | 39 | 343 | 178 | 164 | 1 | 35 |
| QA 2, kiểm độc lập | 34 | 415 | 273 | 160 | 0 | 33 |
| Thử nạp lại cấu hình | 2 | 41 | 0 | 41 | 0 | < 1 |
| **Tổng** | **268** | **2.242** | **725 (32 %)** | | **6** | |

- Đọc từ cache 37,1 triệu token. 7 lượt gọi chuyên gia và 2 lần gọi tiếp; Orchestrator chờ khoảng 2 giờ. Hai QA chạy song song vì chỉ đọc.
- QA nêu 7 điểm, sửa cả 7. Một lần chuyên gia dừng để hỏi đúng chỗ (P14-20), một vòng sửa sau QA. CI: xem bên dưới.
- Orchestrator còn 17 % token mới, so với 73 % ở 15A. **Hai lượt QA là chỗ phí nhất:** 408 nghìn token nạp lại vì cache 5 phút hết hạn trong lúc script kiểm của chính QA chạy lâu.
- **Chưa kết luận được đội rẻ hơn hay nhanh hơn:** 15A là việc cấu hình, Prompt 14 lớn hơn nhiều; chưa có khối lượng tương đương để so.

## Giới hạn còn lại

- Đạt bộ đọc nghĩa là số đo khớp với `pose` trong cùng tài liệu, **không** nghĩa là đúng với cơ thể thật. Bộ đọc không tính lại biên pha, chân sút, lý do `unknown` và ngưỡng của engine.
- Một bản xuất nhãn không chứng minh được người gán đánh dấu đúng khung; điều đó chỉ thấy khi so với người thứ hai.
- `contact_after_swing` chưa được HLV duyệt nên là dấu hiệu, không phải lỗi; ghi chú nào cũng được nhận là lý do.
- Trung vị phiên bản 2 mới kiểm trên dữ liệu tổng hợp; chưa có video thật nào quay người lộn ngược.
- Khi rung thử điểm khớp mà không còn hướng duy nhất, lý do ghi là `unstable_phase`; tên này chưa sát nghĩa, kết luận vẫn là không dùng số đó.
- Luật thời gian dựa vào việc spike đo tuần tự trên một luồng. Nếu Kotlin đổi sang chạy chồng khâu, luật phải đổi theo.

## Nạp lại cấu hình agent: có hiệu lực muộn

15A thấy ba lần gọi trong vòng 41 giây sau khi sửa file vẫn dùng lời dẫn cũ. Trong cùng phiên đó, khi 15B bắt đầu (khoảng một giờ sau, ở lượt kế tiếp của Owner), chuyên gia AI & CV đã trích đúng câu mới. Vậy thay đổi có vào phiên đang mở, nhưng muộn; chưa rõ mốc chính xác. [Cách kiểm](../../../docs/agents/multi-agent.md#nạp-lại-cấu-hình) giữ nguyên.

## Ổ đĩa sau 15B

C còn trống 95,1 GB, D còn 74,2 GB, trước và sau khi dọn như nhau: `cleanup_disk.ps1` chạy đủ nhưng không có gì để xóa (Docker, emulator và Gradle không chạy trong phiên). Không xóa file nào ngoài Git. **BLOCKED:** nén `docker_data.vhdx` (23,0 GB), cần Owner có mặt bấm UAC; chưa gấp.

## Git và CI của 15B

| Commit | Nội dung |
|---|---|
| `dee9ee6` | W25, P14-19 |
| `7199719` | W26, W27 |
| `889366b` | W28 |
| `b24518f` | P14-20 |
| `e022591` | W29, P15-02, kiểm toán thời gian |
| `f810e21` | P15-03 tới P15-08 |
| commit ngay sau `f810e21` | báo cáo này, STATUS, đính chính; chỉ có tài liệu |

CI của `f810e21` ([run 52063379931](https://github.com/thienty1207/ARTY/actions/runs/52063379931)): xanh cả ba job. Backend trên Linux, có tích hợp và phần worker: 2.202 đạt, 54 bỏ qua; môi trường không NumPy: 1.119 đạt, 104 bỏ qua; cách ly test 17/17; harness Python 269, Node 55; Flutter xanh. Không có lượt CI nào đỏ trong 15B. CI của commit tài liệu: xem [trang Actions](https://github.com/thienty1207/ARTY/actions).

# Bàn giao cho 15C

*Đã dùng xong; giữ làm lịch sử. Kết quả: [Phiên 15C](#phiên-15c).*

Yêu cầu: [mục 5](prompt15-scope.md#5-phase-d--p14-22-wrong-subject-detection), [mục 6](prompt15-scope.md#6-phase-e--dataset--human-annotation-readiness) và Điều chỉnh 5. Điều cần biết trước khi làm:

- Hợp đồng bỏ hẳn điểm khớp ở khung `multiple_people`. Ca nguy hiểm của P14-22 là model bám **ổn định một người sai** suốt clip: khi đó pose trông bình thường, không tín hiệu nào chỉ từ pose nhận ra được. Phải nói rõ giới hạn này.
- Công cụ gán nhãn chưa có nhãn "ai là người sút". Đây là phần cho đề xuất ADR, không tự thêm vào hợp đồng.
- Clip có giấy phép còn dùng được: `lic-punt` (3,2 giây, kèm bản VFR và bản xoay), `lic-single-kick` (0,57 giây), `lic-two-people` (0,57 giây). Bản thu nhỏ vào khung lớn là dữ liệu biến đổi: không tính thành `shot_group` mới, không gọi là video quay xa thật.
- Chưa có mẫu phiếu đồng ý quay; hướng dẫn 17 bước cần nói rõ phần này do Owner chuẩn bị.
- Thử nghiệm đứng riêng: không đổi pipeline mặc định, hợp đồng, ngưỡng hay giao diện app.

# Phiên 15C

| Mục | Nội dung |
|---|---|
| Ngày | 27/12/2026 (UTC+7) |
| Nền | `07bf9cf`, cây sạch, trùng `origin/main`; stash của Owner còn nguyên |
| Yêu cầu | [mục 5](prompt15-scope.md#5-phase-d--p14-22-wrong-subject-detection), [mục 6](prompt15-scope.md#6-phase-e--dataset--human-annotation-readiness), F2, F3 và Điều chỉnh 5 |
| Môi trường | Windows 11 Pro, RAM 15,3 GB, Python 3.14, Docker Desktop (do phiên này bật), image `arty-p3-dev:local` với MediaPipe 1.4.0, chạy không mạng |
| Không đổi | model, engine, hợp đồng, ngưỡng, giao diện app, Kotlin, Dart, fixture cũ. Không file nào trong `app/modules` dùng phần thử nghiệm |

SPEC-003 giữ `IN_PROGRESS`. **P14-22 còn mở.**

## P14-22: bám nhầm người

Chẩn đoán đầy đủ, có bảng số: [trang riêng](subject/prompt15-subject.md). Tóm tắt:

- **Trường hợp Owner nêu chưa giải quyết được.** Khi người khác to gấp đôi, MediaPipe Lite thường chỉ trả về người đó. Ở 11/56 clip ghép, model bám người khác gần như suốt clip trong khi người thực hiện vẫn trong hình. Engine đưa ra số đo ở cả 11; thêm bản kiểm tra vẫn còn 10. Một dãy tư thế liền mạch không cho biết đó là ai.
- **Bản kiểm tra thử nghiệm có ích một phần.** `arty.subject_check` (phiên bản 1) đứng riêng, đọc file kết quả và nói vì sao không nên tin: nhiều người, đổi người, người quá nhỏ, chân bị che, mất dấu, nhảy vị trí. Trong 73 clip model bám sai người, số clip vẫn có số đo giảm từ 49 xuống 34.
- **Không giữ lại oan clip thật quay ngang nào** trong bốn clip một người đang có. Chúng chỉ là hai cảnh quay.
- **Tỷ lệ bám đúng người trên video thật: NOT EVALUATED.** Chưa ai gắn nhãn người thực hiện.

Dữ liệu là **mô phỏng**: clip có giấy phép được thu nhỏ hoặc ghép, từ ba cảnh quay. Đây không phải video quay xa thật và không tính thành nhóm cú sút mới. Tiêu chí được viết trước khi chạy; 48 clip thêm sau được đánh dấu và có tỷ lệ riêng.

Đề xuất: [ADR-031](../../../docs/DECISIONS.md#adr-031) (**Proposed**): người dùng chỉ ra người thực hiện, sau khi có nhãn để đo. Lời hướng dẫn quay song ngữ, chưa đưa vào app: [nội dung đề xuất](subject/recording-guidance.md).

## Dữ liệu và gán nhãn

| Phần | Kết quả |
|---|---|
| Hướng dẫn cho Owner và người gán nhãn | [17 bước](../../fixtures/football/PILOT-GUIDE.md), kèm cách xóa khi có người rút lại đồng ý |
| [Mẫu đồng ý](../../fixtures/football/CONSENT-FORM.md) | **Bản nháp, chưa được duyệt**; có danh sách điều Owner phải quyết |
| [Mẫu báo cáo độ chính xác](../../fixtures/football/ACCURACY-REPORT-TEMPLATE.md) | Sẵn sàng; hiện ghi `NOT EVALUATED` |
| `dataset evaluate` | Thêm P90, kết quả theo fps và chiều hình, và dòng nói rõ chưa đo được bám nhầm người |
| `dataset combine` | Mới: ghép các bản xuất thành một bộ |
| `scripts/predict_clips.py` | Mới: chạy engine cho cả bộ, trong container không mạng, không đưa nhãn cho engine |

Dữ liệu hiện có: 5 video có giấy phép từ 3 cảnh quay (2 bóng đá), 13 mục tổng hợp. Nhãn của người: **0**. HLV duyệt: **0**. Năm clip trận đấu loại ở Prompt 14 đã xóa ở 15A và không được dùng lại.

**Rà soát E2.** QA làm theo hướng dẫn từ bước 4 tới 17 bằng PowerShell và trình duyệt thật, đóng vai hai người gán nhãn. Dấu mốc là dữ liệu thử, không phải nhãn của người và không được công bố thành độ chính xác. Bị từ chối đúng: một người xuất hai lần, hai clip khác nhau, đổi video sau khi gán, hai nhãn cho một clip, một video hai mã, nhãn từ model, sai số âm, chạm bóng ngoài clip, file không phải bản xuất.

## Lỗi mới, tìm và sửa trong 15C

Test đỏ trên mã cũ: [14 test, rồi 3 test](logs/prompt15-15c-red.txt), thêm 26 ca đường dẫn của P15-11 và các test của P15-09.

| ID | Mức | Lỗi | Sau khi sửa | Người tìm |
|---|---|---|---|---|
| P15-09 | cao | Bản kiểm tra bỏ qua mọi cú nhảy một khung hình; cứ ba khung có một khung là người khác vẫn được nhận | Đếm và hiện ra; quá 10 % thì giữ lại. Đếm lại từ tư thế đã lưu: không tỷ lệ nào đổi | QA |
| P15-10 | cao | Người gán xuất lại bản sửa, làm theo hướng dẫn vẫn dùng bản cũ mà không báo | `combine` và `compare` từ chối bản đã có bản mới hơn | QA |
| P15-11 | vừa | Thiếu `..\` trong một lệnh là nhãn, video hoặc kết quả về người thật rơi vào chỗ Git nhận | `.gitignore` chặn ở mọi thư mục, có test; bộ có clip riêng không ghi được vào repo ngoài `.annotations/` | Security |
| P15-12 | vừa | README chỉ cách chạy MediaPipe thẳng trên máy, và câu từ chối gợi ý cờ cho phép mạng | Thay bằng lệnh chạy trong container không mạng; bỏ gợi ý | Security |
| P15-13 | vừa | `predict_clips.py`: các clip dùng chung một thư mục kết quả; hai lỗi văng traceback, một lỗi mất công chạy | Mỗi clip một thư mục, danh sách phải khớp đáp án, từ chối trước khi chạy | Security, QA |
| P15-14 | vừa | Người B gõ nhầm `annotator-a` là thấy và sửa được nhãn của A | Bản nháp đã có nhãn chỉ mở lại khi có `--resume` | Security |
| P15-15 | thấp | Clip có sẵn bị đổi về mã cũ mà không báo | Báo mã đúng và dừng | QA |
| P15-16 | thấp | Lần chạy bị tắt ngang để lại bản sao video trong `%TEMP%` | `cleanup_disk.ps1` xóa sau một ngày; hướng dẫn có nêu | Security |
| P15-17 | vừa | Hướng dẫn thiếu: đối chiếu số clip và số `disputed`, cách xóa khi rút đồng ý, điều Owner phải duyệt trước | Đã bổ sung | QA, Security |

## Chi phí của phần thêm vào (F2)

[Số đo](benchmarks/prompt15-overhead.json) trên laptop, mã trước Prompt 15 so với mã hiện nay, cùng tài liệu.

| | Trước | Sau |
|---|---:|---:|
| Đọc kết quả, clip 60 giây (1.800 khung) | 169 ms | 207 ms |
| Đọc kết quả, clip 65 khung | 5,4 ms | 7,2 ms |
| Engine Python, clip 60 giây | 227 ms | 230 ms |
| So hai bản xuất nhãn, 1.200 khung | 3,9 ms | 5,0 ms |

Thời gian engine chồng khoảng dao động nên không kết luận nhanh hay chậm hơn. Bản kiểm tra người: khoảng 0,03 ms mỗi khung, so với 21 ms của MediaPipe Lite. **Benchmark Android: NOT RUN**, vì không đổi mã native, model, bộ giải mã hay bộ đổi màu.

## Rust (F3)

**Chưa có lý do dùng Rust.** Chỉ cập nhật đánh giá, không có mã.

| Điều kiện xét lại | Hiện nay |
|---|---|
| Thuật toán riêng của ARTY chiếm 15–20 % thời gian trở lên | Ước tính nhiều nhất khoảng 6 % (Prompt 14); engine Dart khoảng 0,4 % |
| Có điểm nóng CPU hay bộ nhớ thuộc quyền ARTY | Không. Khoảng 91 % là MediaPipe và giải mã video |
| Thư viện có sẵn không đáp ứng | Chưa thấy |
| Có số đo chứng minh lợi ích | Không có |

Phần thêm ở Prompt 15 không đổi kết luận này: vài chục mili giây cho clip 60 giây, trong công cụ Python. Trên điện thoại ARM64 thật chưa đo, nên cần xem lại khi có máy.

## Kiểm độc lập

| Ai kiểm | Phần | Kết quả |
|---|---|---|
| QA | Mọi con số chính của thử nghiệm P14-22, tính lại bằng mã riêng từ tư thế đã lưu | Khớp tuyệt đối |
| QA | P90, theo fps, theo chiều hình, các tổng của `evaluate` | 0 sai lệch trên 9 mục × 60 bộ ngẫu nhiên |
| QA | Làm theo hướng dẫn trong trình duyệt thật; tấn công ba công cụ | P15-09, 10, 13, 15, 17 |
| Security | Video, nhãn, đường dẫn, log, đồng ý, telemetry, cấu hình agent (chỉ đọc) | Không có lỗi nghiêm trọng, không lộ dữ liệu; P15-11 tới 14, 16, 17 |
| QA, lượt hai | Bản sửa của cả đợt, làm lại hướng dẫn với hai người gán | Bảy điểm đóng; thêm hai điểm nhỏ (bản `disputed` cũng có phiên bản; danh sách lồng quá sâu), đã sửa kèm test |
| Security, lượt hai | Bản sửa P15-11 tới P15-17 | Đóng hoặc chấp nhận kèm lý do; thêm hai câu chữ, đã sửa |

**Chờ Owner quyết:** agent AI có được đọc nhãn và video của người thật không. Cần trả lời trước khi có clip thật đầu tiên.

## Kết quả kiểm thử của 15C

| Kiểm | Môi trường | Kết quả |
|---|---|---|
| Backend, không NumPy (như CI) | Windows, Python 3.14 | PASS 1.384, SKIP 115 (Docker tắt: 1.383 và 116) |
| Backend, có NumPy 2.5.5 | Windows, Python 3.14 | PASS 2.333, SKIP 31 |
| Backend trên Linux, tích hợp, cách ly test | CI | xem [Git và CI](#git-và-ci-của-15c); NOT RUN trên máy |
| Ruff, format, Pyright | Windows | PASS, 0 lỗi |
| Harness | Windows | PASS Python 271, Node 55 |
| Inference thật (MediaPipe Lite 203 clip, Full 35 clip) | container không mạng trên laptop | chạy hết; dữ liệu mô phỏng |
| `predict_clips.py` chạy thật | như trên, 2 clip có giấy phép | PASS |
| Tài liệu | `scripts/check_docs_consistency.py` | PASS 22/22 |
| Flutter | CI | không đổi mã Dart; NOT RUN trên máy |
| Android (emulator), điện thoại thật | — | NOT RUN: không đổi Kotlin; máy thật do Owner hoãn |
| Độ chính xác và bám đúng người trên video thật | — | NOT EVALUATED: chưa có nhãn của người |

## Mức dùng của 15C

Đo bằng `scripts/agent_usage.py` từ 12:44 tới khi CI của `bcf9cba` xanh (khoảng 15:05); nghìn token, "mới" gồm cả ghi cache.

| Lượt chạy | Lượt gọi model | Token mới | Trong đó nạp lại | Đỉnh ngữ cảnh | Tóm tắt | Phút |
|---|---:|---:|---:|---:|---:|---:|
| Orchestrator (Opus 5.6 `xhigh`) | 76 | 398 | 89 (22 %) | 366 | 1 | 120 |
| AI & CV: bản kiểm tra | 15 | 162 | 50 | 160 | 1 | 17 |
| AI & CV: đo trên clip dựng, rồi P15-09 | 55 | 609 | 239 | 167 | 2 | 78 |
| QA, hai lượt (Sonnet 5.6) | 97 | 526 | 193 | 166 | 2 | 45 |
| Security, hai lượt | 15 | 311 | 99 | 163 | 1 | 38 |
| **Tổng** | **258** | **2.006** | **670 (33 %)** | | **7** | |

- Đọc từ cache 38,9 triệu token. Bốn lượt gọi chuyên gia và ba lần gọi tiếp; Orchestrator chờ khoảng 65 phút. Phút của chuyên gia gồm cả lúc nằm chờ lượt gọi tiếp.
- Hai vòng sửa sau kiểm độc lập, một lượt CI đỏ. QA nêu 9 điểm, Security 9 điểm; đã sửa hoặc chấp nhận kèm lý do, trừ một điểm chờ Owner.
- Chỗ phí nhất là 305 nghìn token nạp lại sau lúc chờ quá 5 phút, chủ yếu khi chuyên gia chờ model chạy trong container.
- **Chưa kết luận được đội rẻ hơn hay nhanh hơn**: chưa có khối lượng tương đương để so.

## Giới hạn còn lại

- P14-22 chưa giải quyết: bám ổn định một người sai thì không luật nào trên dãy tư thế nhận ra được.
- Bản kiểm tra là thử nghiệm: ngưỡng chưa ai duyệt, chưa gắn vào engine hay app, chưa thử trên video quay xa thật. Hai người bằng cỡ đổi chỗ sát nhau vẫn lọt; một điểm gối hay cổ chân bay xa có thể che một cú nhảy.
- Clip một người ở xa thường không được model tìm thấy; bản kiểm tra không sửa được điều đó.
- Nhãn không được ký: người cố ý sửa file cho khớp nhau thì công cụ không phát hiện. Đây là giới hạn có chủ đích của công cụ nội bộ.
- Mốc hết vung chân: engine lấy lúc cổ chân nhanh nhất, người gán lấy lúc chạm bóng. Sai số mốc này gồm cả khác biệt định nghĩa.
- Mỗi clip gán nhãn được coi là một nhóm cú sút riêng; đưa hai bản cắt của một cú sút vào dưới hai mã thì công cụ không biết.

## Chờ Owner

1. Agent AI có được đọc nhãn và video của người thật không.
2. Duyệt hoặc sửa mẫu đồng ý; quyết thời hạn giữ, bản sao lưu, HLV có được xem không.
3. Quay 3–5 cú sút có đồng ý và mời hai người gán nhãn, sau khi xong mục 1 và 2.
4. [ADR-031](../../../docs/DECISIONS.md#adr-031): có đi theo hướng người dùng chỉ ra người thực hiện không.
5. Còn từ trước: ngưỡng do HLV duyệt (ADR-030), telemetry của MediaPipe và máy Android thật (ADR-010), nén Docker, 11 video ứng viên trong thư mục tạm.

## Ổ đĩa sau 15C

C còn trống 94,6 GB, D còn 74,2 GB, trước và sau khi dọn như nhau: `cleanup_disk.ps1` chạy đủ, không có gì để xóa. Đã xóa bốn thư mục tạm do phiên này tạo (bản sao mã, bản dựng clip thứ hai, dữ liệu đo chi phí và thử pilot, khoảng 335 MB). Còn giữ trong thư mục tạm: clip dựng và tư thế của thử nghiệm P14-22 (42 MB), để đếm lại khi cần. Docker Desktop do phiên này bật đã tắt; container cũ `arty-db-1` và volume có tên không bị động tới. **BLOCKED:** nén `docker_data.vhdx` (23,0 GB), cần Owner có mặt bấm UAC; chưa gấp.

## Git và CI của 15C

| Commit | Nội dung |
|---|---|
| `f862ce7` | bản kiểm tra thử nghiệm và tiêu chí |
| `b687191` | đo trên clip dựng từ video có giấy phép |
| `4429c28` | `evaluate`, `combine`, `predict_clips.py` |
| `7b432b8` | hướng dẫn, mẫu, ADR-031, chi phí |
| `54babbc` | P15-09 |
| `47a6b83` | P15-10 tới P15-17 |
| `092510e` | hai điểm nhỏ của QA lượt hai |
| `bcf9cba` | cho container test trên Linux đọc thư mục bằng chứng |
| commit ngay sau `bcf9cba` | báo cáo này và STATUS; chỉ có tài liệu |

**Một lượt CI đỏ:** `092510e` ([run 52077000511](https://github.com/thienty1207/ARTY/actions/runs/52077000511)). Hai file test mới đọc tiêu chí trong `tests/evidence/`, nhưng container test trên Linux không thấy thư mục đó nên không nạp được. Kiểm trên máy không lộ vì máy có đủ thư mục, và phiên này không chạy bộ test Linux trước khi push. Đã dựng lại bố cục của container, thấy đúng lỗi, rồi gắn thư mục vào container ở chế độ chỉ đọc; không test nào bị bỏ qua để lấy màu xanh.

CI của `bcf9cba` ([run 52078132988](https://github.com/thienty1207/ARTY/actions/runs/52078132988)): xanh cả ba job. Backend trên Linux, có tích hợp và phần worker: 2.448 đạt, 84 bỏ qua; môi trường không NumPy: 1.385 đạt, 114 bỏ qua; cách ly test 17/17; stack 13/13; harness Python 271, Node 55; Flutter xanh. CI của commit tài liệu: xem [trang Actions](https://github.com/thienty1207/ARTY/actions).

# Sau Prompt 15

Ba phiên đã xong phần kỹ thuật làm được. SPEC-003 giữ `IN_PROGRESS`: còn thiếu nhãn của người, máy Android thật, ngưỡng của HLV và quyết định về telemetry. SPEC-004 chưa mở. Không tự bắt đầu Prompt 16.

**Việc kế tiếp đúng thứ tự:** Owner trả lời mục 1 và 2 ở [Chờ Owner](#chờ-owner-1); rồi quay 3–5 cú sút và gán nhãn theo [hướng dẫn](../../fixtures/football/PILOT-GUIDE.md); rồi điền báo cáo độ chính xác đầu tiên. Lỗi mới của đợt kiểm toán tiếp theo đánh số từ W30.
