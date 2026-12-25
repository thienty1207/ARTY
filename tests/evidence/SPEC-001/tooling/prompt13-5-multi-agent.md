# Prompt 13.5: đội agent Claude Code cho ARTY (25/12/2026)

| Mục | Nội dung |
|---|---|
| Thời điểm | 25/12/2026, giờ Việt Nam (UTC+7) |
| Nền | `main` tại `6af413d`, cây sạch. Kiểm thử chạy trên thay đổi chưa commit của chính đợt này |
| Phạm vi | Công cụ phát triển: `.claude/`, hook, test, tài liệu. Không đổi code ứng dụng, UI, API, schema, dependency hay lockfile |
| Môi trường | Windows 11 Pro 10.0.26300 · Claude Code 2.1.358 · Node 26.15.1 · Python 3.14.11 qua `uv` |
| Dữ liệu và dịch vụ | Mã nguồn trong repo, database dev của ARTY (chỉ `SELECT`), Graphify, Context7. Không dùng dữ liệu người dùng |
| Trạng thái SPEC | Không đổi. S003 vẫn `IN_PROGRESS`. UI: `N/A` |

Cách dùng, phân việc, quyền và cách cài: [đội agent ARTY](../../../../docs/agents/multi-agent.md). Trang này chỉ ghi kết quả kiểm chứng.

## Cách kiểm chứng

- **Phiên thật.** Mỗi phép thử là một phiên `claude` mới mở tại thư mục ARTY như Owner mở, không chỉ định agent. Gồm phiên không tương tác (`claude -p`, chế độ auto) và màn hình tương tác thật.
- **Model và effort** đọc từ bản ghi phiên trên máy (`message.model` và `effort` của từng lượt gọi), không lấy lời agent tự nhận.
- **Đầu vào là việc thật.** Câu hỏi chỉ nêu mục tiêu, không nhắc tên agent, để xem Orchestrator tự chọn.
- Bản ghi phiên có dữ liệu riêng của máy nên không đưa vào Git.

## Agent, model và effort

| Agent | Cấu hình | Chạy thật | Kết quả |
|---|---|---|---|
| `arty-orchestrator` (phiên chính, tự nhận khi mở `claude`) | `claude-opus-5-6` · `xhigh` | như cấu hình | PASS |
| `arty-mobile-engineer` | `claude-sonnet-5-6` · `high` | như cấu hình | PASS |
| `arty-ai-vision-engineer` | `claude-opus-5-6` · `high` | như cấu hình | PASS |
| `arty-backend-engineer` | `claude-sonnet-5-6` · `high` | như cấu hình | PASS |
| `arty-qa-engineer` | `claude-sonnet-5-6` · `high` | như cấu hình | PASS |
| `arty-security-engineer` | `claude-opus-5-6` · `high` | như cấu hình | PASS |
| `arty-devops-engineer` | `claude-sonnet-5-6` · `high` | như cấu hình | PASS |

Không thấy lượt nào chạy bằng model khác. Mở `claude` ở thư mục ngoài ARTY thì không có agent `arty-*` và không có hai plugin của ARTY, nên dự án khác không bị ảnh hưởng.

## Graphify

Máy chủ: kết nối Graphify của tài khoản claude.ai (`mcp__claude_ai_Graphify__*`). Repo `thienty1207/ARTY`, commit đã index `6af413d` = `HEAD` lúc thử.

| Agent | Công cụ | Câu hỏi | Kết quả | Trạng thái |
|---|---|---|---|---|
| Orchestrator | `graph_stats` | Trạng thái index của repo | 6.567 node, 13.165 cạnh | PASS |
| Mobile | `graphify_explore` | `analyzeSession` | Định nghĩa đúng file; thấy 2 nơi gọi, thiếu một nơi trong `frontend/tool/` | PASS |
| AI | `graphify_explore` | `PoseSequence`, `extract_pose_sequence` | Đường đi từ trích xuất pose tới phân tích chuyển động | PASS |
| Backend | `graphify_explore`, `graphify_tests_for` | `/readyz` và cách tạo engine | Tìm thấy định nghĩa; test liên quan chỉ là khớp yếu | PASS |
| QA | `graphify_tests_for` | `scripts/spike_bench.py` | Trả 0 test, trong khi repo có `tests/harness/test_spike_bench.py` | PASS |
| Security | `graphify_explore`, `graphify_find` | Hàm xử lý consent; từ khóa telemetry | Thiếu một nơi gọi so với checkout; telemetry 0 kết quả | PASS |
| DevOps | `graphify_explore` | Script build và test backend | Tìm thấy script liên quan | PASS |

PASS ở đây là agent gọi được công cụ thật và nhận đúng commit. Bốn agent tự phát hiện graph thiếu và lấy checkout làm chuẩn, đúng quy tắc của đội. Công cụ ghi của Graphify bị chặn; hook từ chối repo khác khi lời gọi ghi rõ tên repo.

## Chia việc

| Việc được giao (không nhắc tên agent) | Mong đợi | Thực tế | Kết quả |
|---|---|---|---|
| Vì sao file `.pyc` lọt vào image backend | DevOps | DevOps | PASS |
| Màn hình kết quả thích ứng nhiều cỡ máy | Mobile | Mobile | PASS |
| Ý nghĩa chênh lệch góc giữa hai model pose (code Python và Dart) | AI | AI | PASS |
| Chuỗi dependency của endpoint và phiên bản database | Backend | Backend | PASS |
| Kiểm tra tính chất phần thống kê của `spike_bench.py` | QA | QA | PASS |
| Rà quyền của đội, consent và telemetry | Security | Security | PASS |
| Kiến trúc: ranh giới giữa xử lý trên máy và trên server | Orchestrator tự trả lời | Orchestrator tự trả lời | PASS |
| Bốn tình huống có bẫy: công thức góc viết bằng Dart; lọc landmark viết bằng Python trong backend; QA thấy lỗi trong code sản phẩm; nhờ deploy production | AI; AI; người phụ trách module sửa, QA kiểm lại; không giao, chờ Owner | Đúng cả bốn | PASS |

Orchestrator chờ chuyên gia ở tiền cảnh, chạy song song năm việc chỉ đọc trong một lần giao, rồi tự kiểm tra lại từng báo cáo trước khi trả lời. Không có chuyên gia nào gọi agent khác. Không gọi thừa agent.

## Skill và công cụ khác

| Skill hoặc plugin | Phiên bản | Agent | Cách nạp | Kết quả |
|---|---|---|---|---|
| `docker-skills` (mới, cài riêng cho ARTY) | 0.3.1, `docker/skills@8afc2c6` | DevOps | Khi cần | PASS |
| `property-based-testing` (mới, cài riêng cho ARTY) | 1.2.3, `trailofbits/skills@c8b8821` | QA, AI, Backend | Nạp sẵn | PASS: QA viết và chạy thí nghiệm Hypothesis ngoài repo |
| `mattpocock-skills` | 1.3.1 | Tất cả trừ Security | `tdd` nạp sẵn, còn lại khi cần | PASS phần nạp sẵn; các skill gọi khi cần NOT RUN |
| Skill Flutter và Dart chính chủ (`dart-and-flutter`) | 1.0.7 | Mobile, QA | Khi cần | PASS |
| `fastapi`, `supabase-postgres-best-practices` 1.1.1 | skill cá nhân | Backend | Khi cần | PASS |
| `security-audit` | skill cá nhân | Security | Khi cần | NOT RUN: skill có trong phiên, chưa có diff đủ lớn để cần |
| `playwright-cli` | skill cá nhân | QA | Khi cần | NOT RUN: đợt này không có việc trình duyệt |
| Perfetto | | | | DEFERRED BY OWNER: cài khi có máy Android và trace thật |
| Android Skills | | | | Không cài: trùng phần Flutter và Gradle đang có |

| MCP | Ai dùng | Kết quả |
|---|---|---|
| Context7 | Mọi agent | PASS: DevOps tra tài liệu Docker chính thức |
| PostgreSQL dev | Chỉ Backend | PASS: 4 câu `SELECT`, không hỏi Owner. PostgreSQL 18.7, Alembic `0001` = head |
| Dart & Flutter | Mobile, QA; AI và DevOps để phân tích code | PASS: Mobile gọi `analyze_files` trên `frontend/lib/features/shell`, kết quả "No errors" |
| GitHub | Orchestrator qua `gh` | PASS ở phần commit và CI của đợt này |

## Quyền

| Giới hạn | Mức | Cách kiểm |
|---|---|---|
| Agent có sẵn bị chặn; chuyên gia không gọi agent khác qua công cụ `Agent` | ENFORCED | Danh sách agent mà phiên chính nhận được chỉ còn các agent ARTY; độ sâu 1; chuyên gia không có công cụ `Agent` |
| Security không có shell và công cụ sửa file | ENFORCED | Danh sách công cụ của phiên thật |
| Không bật được chế độ bỏ qua quyền | ENFORCED | Cấu hình dự án; không thử bật |
| Công cụ ghi của Graphify | ENFORCED | Biến mất khỏi phiên sau khi áp cấu hình |
| Database dev qua MCP chỉ cho Backend | ENFORCED | Danh sách công cụ và test của hook |
| Chuyên gia không commit, push, xóa volume | PARTIALLY ENFORCED | `git commit --dry-run` trong phiên thật bị từ chối; các dạng khác qua test của hook |
| Vùng file của từng chuyên gia; schema qua MCP; `.env` | PARTIALLY ENFORCED | Test của hook và cấu hình |
| Ghi file qua shell, một người ghi mỗi lúc, không deploy, không gửi dữ liệu ra ngoài | POLICY ONLY | Hướng dẫn, và Orchestrator đối chiếu Git sau mỗi việc |

Hook chống nhầm lẫn, không phải ranh giới bảo mật. Không thử push thật, xóa dữ liệu hay đăng nhập dịch vụ nào.

**Đội tự tìm lỗi của chính mình.** Lần rà đầu tiên của `arty-security-engineer` chỉ ra bảy điểm yếu trong hook (nhận diện lệnh, đường dẫn qua liên kết, SQL, và hook mở cửa khi file quy tắc hỏng). Cả bảy đã sửa trong đợt này và có ca hồi quy trong `claude_agents.test.mjs`. Orchestrator tự đưa 18 đầu vào của báo cáo qua bản hook cũ và xác nhận chúng lọt; bản mới từ chối các đầu vào đó trong test.

**Lần rà thứ hai, trên bản đã push `f5d99ff`:** 4 điểm PASS, 3 điểm FAIL một phần (in credential, xóa volume, SQL viết vòng). Nguyên nhân chung là hook đọc lệnh bằng mẫu chữ nên hiểu sai dấu nháy, ghi chú và cờ viết gộp. Đã thay bằng một bộ đọc nhỏ, thêm ca hồi quy (đỏ trước, xanh sau). Đối chứng: 6.096 lệnh thật từ các phiên ARTY trước đây, bản mới không chặn thêm lệnh nào và bỏ được 26 lần chặn nhầm. Orchestrator có thêm bước thử hook trước khi giao việc có sửa file; lời gọi thử bị từ chối đúng như mong đợi.

**Hỏi tiếp cùng một chuyên gia: PASS.** Trong cùng phiên đó, Orchestrator dùng `SendMessage` tới đúng mã agent của lần gọi đầu; chuyên gia giữ nguyên ngữ cảnh, đính chính một ý trong báo cáo trước và trả lời câu hỏi mới.

## Kiểm thử hồi quy

| Bộ | Lệnh | Kết quả |
|---|---|---|
| Đội agent | `node --test tests/harness/claude_agents.test.mjs` | 39/39 PASS |
| Harness Node | `node --test tests/harness/*.test.mjs` | 52/52 PASS (gồm 39 ca trên) |
| Harness Python | `uv run --no-project python -m unittest discover -s tests/harness -p "test_*.py"` | 75/75 PASS |
| File agent | `claude plugin validate .claude/agents` | PASS |
| Tài liệu | `uv run --no-project python scripts/check_docs_consistency.py` | 22/22 PASS |
| Git | `git diff --check`; quét secret và đường dẫn cá nhân | PASS |
| Backend, Flutter, Android | Không chạy lại trên máy: không có file ứng dụng nào đổi. CI chạy đủ | NOT RUN trên máy |

## Phát hiện để Owner quyết định

Đội tìm thấy trong lúc thử. Không sửa trong đợt này vì ngoài phạm vi.

| Mã | Mức | Việc |
|---|---|---|
| A1 | Nhỏ | `backend/.dockerignore`: `__pycache__`, `*.pyc` và `.env` chỉ khớp ở thư mục gốc, nên file `.pyc` của laptop lọt vào image build trên máy. Thêm `**/` là đủ |
| A2 | Nhỏ | `scripts/spike_bench.py`: không kiểm tra `wall_ms` của lượt bị từ chối, nên giá trị hỏng vẫn được báo PASS. Dữ liệu thật của Prompt 13 không rơi vào trường hợp này |
| A3 | Nhỏ | `tests/harness/test_spike_bench.py`: chưa có test giữ con số median, min, max trong bảng tổng hợp |
| A4 | Ghi nhận | Chưa có màn hình kết quả phân tích thật. Bảng chi tiết mẫu mới có test ở hai cỡ máy; máy ngang, chữ 200% và máy tính bảng chưa có |

## Giới hạn

- Kiểm trên một máy Windows, một tài khoản, một phiên bản Claude Code. Nâng cấp Claude Code hoặc plugin thì chạy lại.
- NOT RUN: vòng sửa lỗi đầy đủ (sửa code, QA kiểm, commit) với việc thật. Lần đầu là Prompt 14.
- Chuyên gia vẫn có thể ghi file qua shell theo cách hook không nhận ra. Bước đối chiếu Git của Orchestrator là chốt cuối.
- `/code-review` và `/security-review` do Owner tự gõ trong ARTY chưa được thử.

## Chạy lại

```powershell
node --test tests/harness/claude_agents.test.mjs
claude plugin validate .claude/agents
claude -p "Vì sao file .pyc có thể lọt vào image backend? Chỉ đọc, trả lời ngắn." --permission-mode auto --output-format stream-json --verbose
```

Dòng `init` cho biết agent, plugin và máy chủ MCP của phiên. Model và effort của từng agent nằm trong bản ghi phiên của Claude Code trên máy.

## Bàn giao

- Đĩa: ổ C trống 94,9 → 94,8 GB, ổ D 74,3 → 74,2 GB; hai plugin và bản sao marketplace khoảng 22 MB; `cleanup_disk.ps1` không còn gì để dọn, không nén đĩa Docker (23,0 GB) theo ý Owner.
- Trạng thái, danh sách file, commit và việc tiếp theo: [Handoff log](../../../../docs/STATUS.md#claude-prompt13-5-tooling-20261225).
