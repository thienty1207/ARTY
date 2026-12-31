# Đội agent ARTY trong Claude Code

Mở `claude` tại thư mục ARTY là gặp ngay `arty-orchestrator`. Owner chỉ nói chuyện với agent này; nó chia việc cho sáu chuyên gia, kiểm tra kết quả, ghi nhật ký, commit, push và theo dõi CI.

Đội này là công cụ phát triển, không phải tính năng của ARTY. Codex và người đóng góp khác vẫn làm việc theo [AGENTS](../../AGENTS.md) mà không cần Claude Code hay plugin nào dưới đây.

## Dùng hằng ngày

| Muốn | Làm |
|---|---|
| Bắt đầu | Tại thư mục ARTY chạy `claude`. Đầu màn hình hiện `@arty-orchestrator`. |
| Bỏ qua phần lớn câu hỏi cấp quyền trong một phiên | Từ gốc ARTY chạy `claude --dangerously-skip-permissions`. Lệnh có thể sửa cả cấu hình và Git mà không hỏi. Anthropic [khuyến nghị môi trường cách ly](https://code.claude.com/docs/en/permission-modes#skip-all-checks-with-bypasspermissions-mode). Để trở về chế độ thông thường, thoát rồi mở phiên mới bằng `claude`. |
| Giao việc | Nói mục tiêu bằng lời bình thường. Không cần chọn agent hay model. |
| Chỉ định chuyên gia | Nhắc tên, ví dụ "nhờ `arty-qa-engineer` tái hiện lỗi này". |
| Xem ai đang chạy, model và effort | `/tasks` khi chuyên gia đang chạy: `Enter` để xem chi tiết, `x` để dừng. `/model` và `/effort` cho phiên chính. |
| Theo dõi trên điện thoại | `/remote-control` trong phiên đang mở; tiến độ của chuyên gia hiện cùng cuộc trò chuyện. |
| Dừng một việc | `Esc`, hoặc nhắn thẳng yêu cầu mới. Tin nhắn mới nhất của Owner được ưu tiên. |
| Mở phiên không dùng đội | `claude --agent claude` |
| Đưa phiên chính về đúng mức đã chốt | `/effort xhigh` và `/model claude-opus-5-6` |

Cấu hình đội vừa đổi thì mở phiên mới cho chắc: [nạp lại cấu hình](#nạp-lại-cấu-hình).

## Đội hình

```mermaid
flowchart TD
  owner([Owner]) <--> orch[arty-orchestrator]
  orch -->|gói việc| build["mobile · ai-vision · backend · devops"]
  build -->|bàn giao| orch
  orch -->|kiểm chứng độc lập| qa[qa]
  orch -->|khi chạm dữ liệu hoặc quyền| sec["security (chỉ đọc)"]
  qa --> orch
  sec --> orch
  orch --> close["STATUS · bằng chứng · commit · push · CI"]
```

| Agent | Lo việc | Model · effort |
|---|---|---|
| [`arty-orchestrator`](../../.claude/agents/arty-orchestrator.md) | Làm việc với Owner, kiến trúc, chia việc, nghiệm thu, tài liệu, Git và CI | `claude-opus-5-6` · `xhigh` |
| [`arty-mobile-engineer`](../../.claude/agents/arty-mobile-engineer.md) | Giao diện Flutter, điều hướng, state, phần native của app | `claude-sonnet-5-6` · `high` |
| [`arty-ai-vision-engineer`](../../.claude/agents/arty-ai-vision-engineer.md) | Pose, góc, thời gian, độ tin cậy; cả Python, engine Dart và spike Android | `claude-opus-5-6` · `high` |
| [`arty-backend-engineer`](../../.claude/agents/arty-backend-engineer.md) | FastAPI, đăng nhập, PostgreSQL, tác vụ nền, lưu trữ | `claude-sonnet-5-6` · `high` |
| [`arty-qa-engineer`](../../.claude/agents/arty-qa-engineer.md) | Tái hiện lỗi, kiểm chứng độc lập, bộ kiểm tra benchmark | `claude-sonnet-5-6` · `high` |
| [`arty-security-engineer`](../../.claude/agents/arty-security-engineer.md) | Rà soát quyền, dữ liệu người dùng, telemetry, secret | `claude-opus-5-6` · `high` |
| [`arty-devops-engineer`](../../.claude/agents/arty-devops-engineer.md) | Docker, Compose, CI, Gradle, script, dung lượng ổ đĩa | `claude-sonnet-5-6` · `high` |

File của từng agent là nguồn gốc cho mục tiêu, cách làm, giới hạn và điều kiện xong việc. Trang này chỉ ghi những gì chung cho cả đội.

## Chia việc

Chọn theo **bản chất**, không theo ngôn ngữ: phép đo viết bằng Dart là việc của AI, endpoint viết bằng Python là việc của Backend.

| Công việc | Người làm | Người kiểm tra |
|---|---|---|
| Hỏi đáp, trạng thái, sửa nhỏ, tài liệu, kiến trúc | Orchestrator | Chuyên gia liên quan khi cần |
| Giao diện, điều hướng, state Flutter | Mobile | QA |
| Trích xuất pose, góc khớp, đánh giá dữ liệu, engine chuyển động Dart, spike Android và bộ giải mã trong đó | AI | QA; Mobile khi liên quan app |
| Endpoint, tác vụ nền, truy vấn | Backend | QA |
| Migration PostgreSQL | Backend | QA; Security khi chạm dữ liệu người dùng |
| Bộ kiểm tra benchmark và công cụ test | QA | AI hoặc Orchestrator |
| Docker, Compose, GitHub Actions, script | DevOps | Orchestrator; Backend khi đổi dịch vụ |
| Riêng tư, consent, telemetry, quyền truy cập | Người phụ trách module | Security |

- **Không giao việc** khi viết gói việc còn tốn hơn tự làm: giải thích code, xem một file, sửa câu chữ, trả lời trạng thái.
- **Một chuyên gia là mức thường.** Thêm QA khi hành vi có thể hỏng lại. Gọi Security khi chạm đăng nhập, phân quyền, video hoặc landmark của người dùng, telemetry, secret, nhà cung cấp ngoài, lưu trữ, quyền MCP hoặc cấu hình phát hành.
- **Việc chạm hai vùng** đi theo thứ tự: chốt hợp đồng chung trước, rồi mỗi người làm phần của mình, lần lượt.

Vùng file mỗi chuyên gia được sửa nằm ở mục "Files you may change" trong file agent, và hook đọc cùng danh sách đó từ [`arty-rules.mjs`](../../.claude/hooks/arty-rules.mjs). Orchestrator giữ `docs/`, `.claude/`, các file hướng dẫn ở gốc repo và mọi thao tác Git.

## Một việc đi qua đội như thế nào

1. **Nhận việc.** Orchestrator đọc STATUS, SPEC, ADR và Git theo [START-HERE](../../START-HERE.md).
2. **Giao gói việc.** Một mục tiêu, SPEC, mốc Git, đầu vào, file được sửa, hành vi mong đợi, tiêu chí nghiệm thu, test và điều kiện dừng ([mẫu](../../.claude/agents/arty-orchestrator.md)). Chuyên gia chỉ đọc những gì gói việc dẫn tới, không đọc lại cả bộ tài liệu.
3. **Một người ghi.** Mỗi lúc chỉ một agent sửa checkout; các agent chỉ đọc có thể chạy song song. Không tạo worktree riêng cho từng agent.
4. **Bàn giao.** Chuyên gia trả một mẫu ngắn: file đã sửa, test đã chạy, kết quả thật, lệnh dài cần Orchestrator chạy (`Needs run`), rủi ro, việc tiếp. Thay đổi để nguyên, chưa commit.
5. **Kiểm chứng.** Orchestrator đối chiếu diff với gói việc và tự thấy test quyết định chạy qua, hoặc nhờ QA. QA lấy kết quả mong đợi từ SPEC, không từ code đang kiểm tra, và không sửa code sản phẩm để test xanh.
6. **Có lỗi.** QA đưa cách tái hiện, người phụ trách viết test đỏ rồi sửa, QA kiểm tra lại. Sau hai lần sửa không xong cùng một nguyên nhân thì xem lại giả định.
7. **Đóng việc.** Owner cho phép thường trực từ 25/12/2026: sau khi nghiệm thu, Orchestrator tự ghi bằng chứng, STATUS và Handoff log, dọn ổ đĩa, commit, push lên `main` và theo dõi CI.

Deploy, phát hành, chi phí, duyệt giao diện, đánh dấu SPEC `DONE`, chấp nhận ADR và xóa dữ liệu vẫn chờ Owner.

## Skill và công cụ

| Agent | Nạp sẵn | Gọi khi cần |
|---|---|---|
| Orchestrator | không | `codebase-design`, `domain-modeling`, `diagnosing-bugs`, `writing-for-agents` |
| Mobile | `tdd` | Skill Flutter và Dart chính chủ, `diagnosing-bugs` |
| AI | `tdd`, `property-based-testing` | `diagnosing-bugs` |
| Backend | `tdd`, `property-based-testing` | `fastapi`, `supabase-postgres-best-practices` (kiến thức PostgreSQL chung), `diagnosing-bugs`, `docker-compose-patterns` |
| QA | `property-based-testing` | `tdd`, `diagnosing-bugs`, `playwright-cli`, skill test Flutter và Dart |
| Security | không | `security-audit` |
| DevOps | không | Bốn skill Docker, `diagnosing-bugs` |

| Agent | Graphify | Context7 | Dart & Flutter | PostgreSQL dev | GitHub |
|---|---|---|---|---|---|
| Orchestrator | đọc | có | khi cần | qua Backend | `gh` |
| Mobile | đọc | có | có | không | không |
| AI | đọc | có | phân tích code | không | không |
| Backend | đọc | có | không | có, tự chạy | không |
| QA | đọc | có | có | không | `gh` để đọc |
| Security | đọc | có | không | không | không |
| DevOps | đọc | có | phân tích code | không | `gh` để đọc |

- **Graphify** trả lời theo commit đã index. So `commitSha` với `HEAD`; file sửa sau mốc đó, chưa commit hoặc không được index thì đọc trong checkout. Bản local luôn thắng, và "graph không thấy" không có nghĩa là "không tồn tại". Chỉ hỏi repo `thienty1207/ARTY`. Index tự theo `main` sau khi push; lập lại bằng tay là việc của Owner.
- **PostgreSQL dev**: Backend chạy SQL trực tiếp, không hỏi. Đổi schema vẫn qua Alembic. Quy tắc đầy đủ ở [developer-tooling](developer-tooling.md).
- Quy tắc của ARTY thắng mặc định của skill. Skill chỉ là hướng dẫn, không cấp thêm quyền.

## Quyền

| Giới hạn | Giữ bằng | Mức |
|---|---|---|
| Chuyên gia không gọi agent khác qua công cụ `Agent`; phiên chính không gọi được agent có sẵn | Danh sách `tools`, độ sâu 1, quy tắc chặn | ENFORCED |
| Không khởi động agent bằng workflow | `disableWorkflows` | ENFORCED theo tài liệu Claude Code; chưa thử ở runtime |
| Phiên chính không gọi agent cá nhân hoặc agent của plugin | Hook | PARTIALLY ENFORCED |
| Security không có shell và công cụ sửa file | Danh sách `tools` của agent | ENFORCED |
| Gốc ARTY cho phép chọn chế độ khi mở phiên, cấu hình chung không tự bật bỏ qua quyền. Phiên mở từ `backend/` hoặc `frontend/` vẫn chặn chế độ này. | `disableBypassPermissionsMode` chỉ đặt ở hai thư mục con. Các quy tắc `deny`, hook và [AGENTS §9](../../AGENTS.md#9-dữ-liệu-người-thật) vẫn áp dụng. | Theo thư mục khởi động. Hook không cách ly được mọi lệnh shell. |
| Năm công cụ ghi đã biết của Graphify, ở cả hai tên kết nối | Quy tắc chặn trong `.claude/settings.json` | ENFORCED |
| Năm chuyên gia ngoài Backend không có PostgreSQL MCP | Danh sách `tools` | ENFORCED |
| Orchestrator và agent con không rõ danh tính không dùng PostgreSQL MCP | Hook | PARTIALLY ENFORCED: tắt hook là hết |
| Không vào database dev bằng đường khác (`docker compose exec db psql`, `psql`, script, phiên `claude -p` do Orchestrator tự mở) | Hướng dẫn cho agent | POLICY ONLY |
| Model và effort của sáu chuyên gia | File agent, chặn đổi khi gọi | PARTIALLY ENFORCED: biến môi trường của máy vẫn thắng |
| Model và effort của phiên chính | Mặc định trong `.claude/settings.json`; hook báo khi lệch | PARTIALLY ENFORCED: Owner đổi được bất cứ lúc nào |
| Chuyên gia chỉ sửa file trong vùng của mình | Hook với công cụ sửa file; lệnh shell thì theo hướng dẫn và diff cuối | PARTIALLY ENFORCED |
| Chuyên gia không commit, push hoặc xóa volume | Hook đọc lệnh | PARTIALLY ENFORCED |
| Không đổi schema qua MCP | Hook đọc SQL | PARTIALLY ENFORCED |
| Không đọc `.env` và credential | Quy tắc chặn với công cụ đọc file; lệnh shell thì theo hướng dẫn | PARTIALLY ENFORCED |
| Không agent nào, kể cả phiên chính, mở [dữ liệu người thật](data-privacy.md) | Quy tắc chặn theo tên thư mục, hook riêng `arty-privacy`, công cụ ARTY tự từ chối | PARTIALLY ENFORCED: [các khoảng hở](data-privacy.md#đường-còn-hở) |
| Không điều khiển trình duyệt hay màn hình của Owner (`claude-in-chrome`, `computer-use`) | Quy tắc chặn; kiểm giao diện bằng `playwright-cli` | ENFORCED |
| Một người ghi mỗi lúc; QA không sửa code sản phẩm qua shell; không deploy; không gửi dữ liệu ra ngoài | Hướng dẫn cho agent, Orchestrator kiểm tra | POLICY ONLY |

Hook [`arty-guard.mjs`](../../.claude/hooks/arty-guard.mjs) nhỏ, có test, chỉ cho qua hoặc từ chối kèm lý do. Nó chống nhầm lẫn, **không phải ranh giới bảo mật**: bước đối chiếu Git và diff của Orchestrator mới là chốt cuối.

### PostgreSQL dev: ai dùng được

| Phiên | PostgreSQL MCP |
|---|---|
| Backend trong đội | Có, tự chạy, không hỏi từng câu |
| Orchestrator và năm chuyên gia còn lại | Không; hỏi qua Backend |
| Phiên Owner tự mở ngoài đội (`claude --agent claude`) | Có. Đây là ngoại lệ có chủ đích |
| Agent con không rõ danh tính hoặc không thuộc đội | Không |

Đổi schema bị từ chối ở mọi phiên và đi qua Alembic. Test tích hợp chạy trên database riêng của `compose.test.yaml`, không chạy trên database dev.

### Model và effort: đã chốt khác với đang chạy

Thứ tự Claude Code dùng cho effort: biến `CLAUDE_CODE_EFFORT_LEVEL` → mức chọn trong phiên (`/effort`, `/model` hoặc điều khiển trên điện thoại) → `--effort` → `.claude/settings.json` → mặc định của model. Vì vậy phiên chính có thể chạy khác `xhigh` mà cấu hình trong Git vẫn đúng. Chuyên gia dùng mức trong file agent; biến môi trường của máy và skill có dòng `effort` riêng vẫn thay được mức đó.

| Trạng thái | Nghĩa |
|---|---|
| CONFIGURED | Giá trị trong Git đúng; test kiểm tra |
| VERIFIED AT RUNTIME | Hook hoặc bản ghi phiên cho thấy phiên đang chạy đúng mức |
| OVERRIDDEN | Đang chạy mức khác; hook báo cho Owner và Orchestrator, công việc không bị dừng |
| UNVERIFIED | Claude Code không gửi model hoặc effort cho hook |

Orchestrator xem mức thật ở lời gọi `guard/check` đầu việc (cần Claude Code 2.1.345 trở lên, bản cũ hơn luôn báo UNVERIFIED). Hook chỉ thấy mức của phiên chính; mức thật của chuyên gia nằm trong bản ghi phiên. Khi giao việc mà lệch, hook nhắc lại kèm lệnh đưa về đúng mức.

### Khi hook hỏng

Claude Code mặc định **cho thao tác đi tiếp** nếu hook thiếu file, thiếu Node, lỗi hoặc quá giờ. ARTY đặt `onFailure: "block"` (cần Claude Code 2.1.295 trở lên) ở nơi phải dừng:

| Ai | Khi hook hỏng |
|---|---|
| Gọi chuyên gia, PostgreSQL MCP, Graphify (mọi phiên) | Dừng |
| Shell và sửa file của chuyên gia | Dừng, nhờ hook khai báo trong file agent |
| Shell và sửa file của phiên chính `arty-orchestrator` hoặc phiên ngoài đội | Vẫn chạy, để còn sửa được hook |
| Khi hỏng là hook [`arty-privacy`](../../.claude/hooks/arty-privacy.mjs) | Shell, MCP và công cụ lạ của **mọi** phiên dừng; Read, Grep, Glob, Edit, Write vẫn chạy và vẫn bị quy tắc quyền chặn riêng |

- "Hỏng" ở đây là không khởi động được, thoát với mã khác 0 và 2, hoặc quá giờ. File `arty-guard.mjs` rỗng hoặc sai nội dung vẫn thoát mã 0 nên **mọi thứ đi qua**; chỉ `guard/check` phát hiện được.
- Sửa: nhờ phiên chính sửa hoặc khôi phục `.claude/hooks/`, rồi thử lại `guard/check`.
- Cần tắt hẳn hook cho một phiên, trong PowerShell 5.1: `claude --settings '{\"disableAllHooks\": true}'` (Bash và PowerShell 7 bỏ hai dấu `\`). Khi đó quy tắc database và đổi schema cũng tắt, nên không giao việc có sửa file.
- Hook trong file agent chỉ chạy khi Owner đã chấp nhận tin cậy thư mục này trong Claude Code, và chỉ có trong phiên mở **sau** khi file agent thay đổi. Trước đó chuyên gia chỉ có hook chung: quy tắc lỗi vẫn bị chặn, còn thiếu file hoặc thiếu Node thì không.

## Ngữ cảnh và quota

Nguồn sự thật vẫn là các file trong repo ([STATUS](../STATUS.md), SPEC, ADR, bằng chứng). Đội không có bộ nhớ, bảng việc hay tracker riêng.

Mỗi lượt gọi model gửi lại toàn bộ ngữ cảnh. Đo 14 lượt chuyên gia trong phiên chính của Prompt 14 (6,6 triệu token mới, 26/12/2026):

| Token mới đến từ | Triệu | Quy tắc từ 27/12/2026 |
|---|---:|---|
| Nội dung đọc và làm thêm | 3,33 | Một gói một mục tiêu; chỉ rõ `path:từ-đến`; tìm rồi đọc đoạn, không in nguyên file. Mỗi lượt đọc 95–550 nghìn ký tự trong 5 lượt gọi đầu, nên phần lớn vượt 100k token ở lượt gọi thứ 3–6 |
| Nạp lại vì cache 5 phút hết hạn khi chờ | 1,81 | Lệnh dự kiến trên khoảng 4 phút do Orchestrator chạy (cache 1 giờ); chuyên gia trả gói với `Needs run` |
| Nạp lại sau khi bị tóm tắt | 0,99 | Bàn giao quanh 100k token, phần còn lại là gói mới |
| Khởi động (32–36k mỗi lượt) | 0,46 | Không giao việc sửa câu chữ; prompt bàn giao ngắn, vì tin nhắn dài của Owner được chép vào mỗi chuyên gia |

- 100k token, 80 nghìn ký tự và 4 phút là mức tham khảo, không phải giới hạn: không bỏ test bắt buộc để giữ mức đó.
- **Gọi tiếp hay gọi mới.** Gọi tiếp chuyên gia vừa xong khi cùng phạm vi và ngữ cảnh còn nhỏ. Khác mục tiêu, hoặc đã bị tóm tắt, thì gói mới với vài dữ kiện cần thiết rẻ hơn.
- **QA** kiểm một lần cho mỗi nhóm thay đổi, trước khi push. Sửa chữ và thay đổi không đụng hành vi do Orchestrator kiểm.
- **Một việc nặng mỗi lúc.** Máy có 15 GB RAM: build APK, tắt Gradle, rồi mới bật emulator; build Docker chạy riêng.
- **Giữ cache 5 phút cho chuyên gia.** Claude Code cho đặt 1 giờ (`experimental.cacheTtl`). Ước tính trên chính 14 lượt đó theo hệ số giá API: phần token vào đắt hơn khoảng 16 %, chỉ lượt Android chờ nhiều lần mới lợi rõ (rẻ hơn khoảng 30 %). Bỏ việc chờ thì không cần đổi.
- Mỗi agent nạp sẵn tối đa hai skill. Mô tả của các skill khác được cắt ngắn bằng `skillListingMaxDescChars`.
- `maxTurns` là chốt chặn vòng lặp. Khi chuyên gia hết lượt, chỉ giao tiếp phần còn thiếu.

### Đo mức dùng

```powershell
uv run --no-project python scripts/agent_usage.py --since 2026-12-27T08:45
```

Lệnh đọc bản ghi phiên trên máy này và in token, ngữ cảnh lớn nhất, số lần tóm tắt, thời gian chờ của từng lượt; không in nội dung, không gửi đi đâu. Ý nghĩa từng cột ở đầu file. Chỉ so hai đợt có khối lượng việc tương đương. Token không cho biết quota còn lại.

### Nạp lại cấu hình

[Tài liệu Claude Code](https://code.claude.com/docs/en/sub-agents) nói file agent được theo dõi và lượt gọi sau dùng bản mới, không cần mở lại phiên. Đo trên máy này (27/12/2026, bản 2.1.358, phiên mở bằng `--resume`) thì chưa thấy: gọi chuyên gia 4, 20 và 41 giây sau khi sửa file, cả ba lần vẫn chạy lời dẫn cũ và không chạy hook vừa thêm. Khoảng một giờ sau, ở lượt kế tiếp của Owner trong cùng phiên, chuyên gia đã dùng lời dẫn mới. Thay đổi có vào phiên đang mở nhưng muộn; chưa rõ mốc chính xác.

Vì vậy sau khi đổi file agent, coi thay đổi là **chưa có hiệu lực** cho tới khi một gói chỉ đọc trích đúng dòng mới; không được thì mở phiên mới.

**`/clear` không nạp lại lời dẫn của phiên chính.** Phiên Prompt 16A mở từ trước 15A, sau `/clear` vẫn chạy lời dẫn `arty-orchestrator` cũ (28/12/2026). Hook và quy tắc quyền trong `settings.json` thì vào phiên đang mở sau vài phút. Đổi file agent xong thì thoát hẳn rồi mở lại `claude`.

## Cài trên máy mới

| Loại | Gồm | Có sẵn khi clone |
|---|---|---|
| Trong Git | `.claude/agents/`, `.claude/hooks/`, `.claude/settings.json`, test và trang này | Có |
| Cài trên từng máy | Claude Code, Node, `uv`, Flutter, `gh`, các plugin | Không |
| Xác thực cá nhân | Claude, Graphify, `gh`, credential PostgreSQL dev | Không |
| Riêng tư | `.claude/settings.local.json` | Không, Git bỏ qua |

1. Cài Claude Code, mở `claude` tại ARTY và chấp nhận tin cậy thư mục. Cấu hình đội chỉ có hiệu lực sau bước này.
2. Cài hai plugin mà `.claude/settings.json` đã khai báo, khóa đúng commit:

   ```powershell
   claude plugin marketplace add docker/skills@8afc2c6ef4e0ec2ea8e4ba024d0b884ea930b926 --scope project
   claude plugin marketplace add trailofbits/skills@c8b882174a4a67ef0ff56ea9eb1f02fd62e764e5 --scope project
   claude plugin install docker-skills@docker --scope project
   claude plugin install property-based-testing@trailofbits --scope project
   ```

3. Cài plugin cá nhân nếu chưa có: `mattpocock-skills`, `dart-and-flutter`, `context7`, `pyright-lsp`. Skill cá nhân: `fastapi`, `supabase-postgres-best-practices`, `security-audit`, `playwright-cli`.
4. Graphify: bật kết nối Graphify trong tài khoản claude.ai rồi kiểm tra bằng `/mcp`. PostgreSQL dev: đăng ký theo [developer-tooling](developer-tooling.md). Không gửi token vào chat và không ghi vào Git.
5. Tùy chọn: chặn các kết nối cá nhân không dùng cho ARTY bằng `permissions.deny` trong `.claude/settings.local.json`.
6. Chạy phần kiểm thử bên dưới.

**Thiếu plugin hoặc plugin lỗi:** agent vẫn chạy, chỉ bỏ qua skill không có. Kiểm tra bằng `claude plugin list` và làm theo SPEC như bình thường; ghi `LIMITED` nếu bước nghiệm thu cần skill đó.

## Kiểm thử lại

Chạy được ở mọi nơi, không cần tài khoản, CI cũng chạy:

```powershell
node --test tests/harness/claude_agents.test.mjs tests/harness/claude_privacy.test.mjs
uv run --no-project python -m unittest discover -s tests/harness -p "test_agent_usage.py"
```

Cần Claude Code trên máy:

```powershell
claude plugin validate .claude/agents
claude -p "Tên agent của em và danh sách chuyên gia em gọi được?" --permission-mode auto --output-format stream-json --verbose
```

Dòng `init` của lệnh sau liệt kê agent, plugin và máy chủ MCP. Model và effort thật nằm trong bản ghi phiên của Claude Code trên máy (trường `model` và `effort`), không lấy lời agent tự nhận. Test ở trên chạy tiến trình hook thật và mô phỏng cách Claude Code xử lý khi hook hỏng; hành vi của chính Claude Code được đo riêng. Lần kiểm thử đầy đủ: [báo cáo Prompt 13.5](../../tests/evidence/SPEC-001/tooling/prompt13-5-multi-agent.md) và [báo cáo Prompt 14](../../tests/evidence/SPEC-003/prompt14-report.md).

Chạy lại sau khi đổi agent, hook, plugin hoặc nâng cấp Claude Code. Phần dữ liệu người thật có [phép đo riêng](data-privacy.md#kiểm-thử-lại).

## Đổi, cập nhật và gỡ

- **Đổi vai trò hoặc vùng file:** sửa file agent và `arty-rules.mjs` cùng lúc; test báo lỗi khi hai nơi lệch nhau. Phần "Working protocol" và "Handoff" giống hệt nhau ở sáu chuyên gia, dòng `hooks` giống hệt nhau ở năm chuyên gia có quyền sửa file.
- **Cập nhật plugin của ARTY:** đọc thay đổi của commit mới, gỡ và thêm lại marketplace với commit đó bằng `--scope project`, cài lại, chạy kiểm thử. Dùng `--scope project` thì dự án khác không bị ảnh hưởng. Hai marketplace này không tự cập nhật.
- **Tạm tắt đội:** chạy `claude --agent claude`, hoặc đặt `"agent": "claude"` trong `.claude/settings.local.json`.
- **Gỡ hẳn:** `git revert` các commit `chore(agents)`, `test(agents)`, `docs(agents)`, rồi `claude plugin uninstall` hai plugin với `--scope project`. Code và dữ liệu của ARTY không phụ thuộc vào đội.

## Giới hạn của Claude Code

- Skill có dòng `effort` riêng sẽ đổi effort của agent khi gọi qua công cụ Skill. Vì vậy `property-based-testing` được nạp sẵn thay vì gọi.
- Tiếp tục một chuyên gia bằng `SendMessage` thì chuyên gia chạy nền; Orchestrator phải chờ thông báo xong.
- Chuyên gia không hỏi được Owner. Thiếu thông tin thì trả `BLOCKED` kèm câu hỏi.
- Các agent có sẵn (`Explore`, `Plan`, ...) bị chặn trong ARTY. Skill tự tạo agent (`code-review` và tương tự) bị chặn hoặc ẩn khỏi đội; QA và Security thay phần này. Owner vẫn thấy `/code-review` trong menu, nhưng nó cần agent có sẵn nên chưa chắc chạy trọn trong ARTY.
