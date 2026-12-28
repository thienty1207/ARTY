# Dữ liệu người thật và agent AI

Mọi thứ một agent AI đọc đều được gửi tới nhà cung cấp model. [Mẫu đồng ý](../../tests/fixtures/football/CONSENT-FORM.md) hứa rằng video chỉ xử lý trên máy của người giữ. Vì vậy Owner quyết định (28/12/2026): **không agent AI nào được đọc dữ liệu của người thật**, kể cả phiên chính, chuyên gia, skill, MCP và Codex.

**Hiện nay: CHƯA đủ điều kiện nhận clip người thật.** Các lớp trong repo chặn được nhầm lẫn, không phải ranh giới bảo mật. Còn thiếu [cách ly ở mức hệ điều hành](#cách-ly-thật-sự-cần-owner-chọn) và [mẫu đồng ý được duyệt](#trước-clip-người-thật-đầu-tiên).

## Quy ước

Owner tạo một thư mục tên đúng là **`arty-private`**, **ngoài repo**. Chỗ đặt tùy [cách ly được chọn](#cách-ly-thật-sự-cần-owner-chọn): với tài khoản Windows thứ hai thì trong hồ sơ của tài khoản đó, không ở gốc ổ D. Mọi thứ về người thật nằm trong đó:

```text
arty-private\
  clips\          video gốc
  labels\         ảnh từng khung, bản nháp, bản xuất (công cụ gán nhãn tự tạo)
  compare\        kết quả so hai người
  predictions\    kết quả của engine
  pilot.json      bộ dữ liệu riêng
  report.json     báo cáo, bản đã điền
```

Giấy đồng ý đã ký và bảng nối mã clip với tên người để ở **chỗ khác**, không chung thư mục với video.

Công cụ tìm thư mục này theo nơi đặt video, nên không có đường dẫn riêng nào nằm trong Git hay biến môi trường. Agent bị chặn theo **phần đầu của tên**, ở mọi ổ đĩa: `arty-private`, `.annotations` (chỗ cũ, giờ chỉ dành cho clip có giấy phép), `arty-annotate-` và `arty-predict-` (bản sao tạm trong `%TEMP%`). Vì vậy `arty-private - Copy` và `arty-private.zip` cũng được chặn. Thư mục mang tên khác thì không lớp nào biết.

## Ai được dùng gì

| Loại | Ví dụ | Agent AI |
|---|---|---|
| Mã nguồn, tài liệu công khai | mọi file trong Git | Được |
| Dữ liệu tổng hợp | `tests/fixtures/video/generated`, 13 mục tổng hợp | Được |
| Clip có giấy phép đã đăng ký | `lic-*` trong `dataset.json` | Được, theo giấy phép; khi gán nhãn thử thì thêm `--work-dir` là thư mục tạm |
| Dữ liệu gốc của người thật | video, ảnh khung, giấy đồng ý, bảng nối mã | **Không** |
| Dữ liệu dẫn xuất | pose, khung xương, góc, mốc thời gian, nhãn, kết quả engine, báo cáo từng clip | **Không.** Không có tên người nhưng vẫn là dữ liệu về một người |
| Số tổng hợp | sai số trung bình của cả bộ | Được, sau khi Owner đọc và xác nhận không dòng nào nói về một người. Với 3–5 clip, "tổng hợp" có thể vẫn là một người |

## Các lớp đang có

Đo ngày 28/12/2026 bằng phiên Claude Code 2.1.358 thật với dữ liệu giả ([bằng chứng](../../tests/evidence/SPEC-003/privacy/prompt16-privacy.md)).

| Lớp | Chặn gì | Mức |
|---|---|---|
| Quy tắc quyền, `.claude/settings.json` | Read, Grep, Glob, Edit, Write, `@file`, ảnh; `cat`, `Get-Content` trực tiếp; trình duyệt và điều khiển màn hình của Claude | ENFORCED bởi Claude Code; tìm kiếm là "cố gắng tối đa" theo tài liệu |
| Hook [`arty-privacy`](../../.claude/hooks/arty-privacy-rules.mjs) | Mọi công cụ, mọi agent: lệnh hoặc đường dẫn có tên thư mục, link, tên ngắn, MCP; lệnh Git lấy cả file bị bỏ qua (`git add --force` và các dạng tương đương) | PARTIALLY ENFORCED |
| Công cụ của ARTY ([`private_data.py`](../../backend/app/tools/private_data.py)) | Từ chối khi chạy trong phiên agent; clip riêng phải ở `arty-private` ngoài repo và mọi kết quả ở lại đó; hỏi một từ xác nhận tại bàn phím | PARTIALLY ENFORCED: theo biến môi trường của agent |
| Nơi để dữ liệu | Ngoài repo, nên lệnh quét repo, Docker, Graphify và Git không chạm tới | PARTIALLY ENFORCED: Owner phải để đúng chỗ |
| `.gitignore`, `backend/.dockerignore`, test | File riêng không vào Git, image hay CI | ENFORCED với image `backend`; PARTIALLY với Git |
| Quy tắc cho mọi agent, [AGENTS §9](../../AGENTS.md#9-dữ-liệu-người-thật) | Cả Codex và công cụ khác | POLICY ONLY |
| Cách ly bằng hệ điều hành | Tiến trình của agent không mở được file | **CHƯA CÓ** |

Hook hỏng thì shell, MCP và công cụ lạ bị dừng; công cụ sửa file vẫn chạy để còn sửa hook, và quy tắc quyền vẫn chặn riêng. Kiểm nhanh trong một phiên: nhờ agent dùng Grep với đường dẫn `arty-private/guard-check`, phải thấy "ARTY privacy".

## Đường còn hở

1. **Lệnh không nhắc tên thư mục**: quét cả ổ đĩa (`grep -r ... D:\`), ký tự đại diện như `D:\*private*`, hoặc script tự ghép tên. Đã đo: đọc được.
2. **Phiên không mở ở gốc repo.** Claude Code chỉ đọc cấu hình của thư mục nó được mở. `backend\` và `frontend\` đã có bản sao quy tắc; mở ở `docs\`, `scripts\` hoặc dự án khác thì không có lớp nào. Đóng được bằng quy tắc ở mức máy, xem [chờ Owner](#chờ-owner).
3. **Codex và công cụ AI khác** không đọc cấu hình này. Chúng chỉ gặp lời dặn và phần từ chối trong công cụ ARTY; tên biến của Codex chưa kiểm được.
4. **Máy chủ MCP và script đã chạy sẵn** có cùng quyền với tài khoản Windows. Hook chỉ thấy tham số của lời gọi.
5. **Clip riêng đặt sai chỗ.** Ở thư mục tên khác, chỉ `prepare_annotation` và `predict_clips` nhận ra clip lạ; agent vẫn mở được file, và các công cụ nền như `cut_clip` vẫn chạy. Ảnh, video và pose không có dấu hiệu nào cho biết là của người thật, nên test cũng không bắt được khi chúng bị đổi tên rồi đưa vào Git.
6. **Bản sao ngoài tầm công cụ**: điện thoại, thẻ nhớ, đồng bộ đám mây, Thùng rác, ảnh thu nhỏ của Explorer, lịch sử trình duyệt và PowerShell, bản sao tạm trong `%TEMP%` khi một lần chạy bị tắt ngang (lần chạy sau xóa bản cũ hơn một ngày).
7. **Dán vào chat**: ảnh chụp màn hình hoặc đoạn nhãn mà Owner tự dán thì không lớp nào chặn.

Graphify chỉ thấy những gì đã push lên GitHub. CI chỉ có file trong Git.

## Cách ly thật sự: cần Owner chọn

Đề xuất đầy đủ: [ADR-032](../DECISIONS.md#adr-032). Chưa làm gì ở mức máy.

| | Cách làm | Chặn được | Không chặn |
|---|---|---|---|
| **B. Tài khoản Windows thứ hai** (nên chọn) | Video, công cụ gán nhãn và trình duyệt chạy ở tài khoản riêng, không cài AI. Dữ liệu trong hồ sơ của tài khoản đó; thư mục ở ổ D thường cho mọi tài khoản đọc, để ở đó thì cách này không có tác dụng | Agent ở tài khoản chính, kể cả khi quên đóng | Agent chạy bằng quyền quản trị; người cầm máy đang mở khóa |
| A. Ổ mã hóa BitLocker | File ổ ảo, chỉ mở khi mọi AI đã đóng | Mọi tiến trình khi ổ khóa | Mọi thứ khi ổ mở; bản tạm ở ổ C |
| C. Máy khác không có AI | Máy cũ, không mạng | Mạnh nhất | Mất máy, chép nhầm |

## Trước clip người thật đầu tiên

- [ ] Owner duyệt [mẫu đồng ý](../../tests/fixtures/football/CONSENT-FORM.md): HLV có được xem không, giữ tới khi nào, ai xóa, bản sao lưu, kết quả tính trên ít người, và clip có người khác trong hình.
- [ ] Owner chọn A, B hoặc C, rồi tập trọn quy trình bằng clip có giấy phép, kể cả một lần chạy bị tắt ngang.
- [ ] Với B: từ tài khoản chính, Owner thử mở một **file giả** đặt trong thư mục dữ liệu, bằng PowerShell và bằng một container Docker. Cả hai phải bị Windows từ chối.
- [ ] Tắt đồng bộ ảnh và thư mục đám mây ở những chỗ có video; chép bằng cáp.
- [ ] Đóng Claude Code, Codex, trợ lý trong trình soạn thảo và tiện ích AI của trình duyệt trước khi mở dữ liệu. Owner tự gõ lệnh trong một cửa sổ PowerShell mở mới.
- [ ] Thử xóa một clip ở [mọi chỗ trong hướng dẫn](../../tests/fixtures/football/PILOT-GUIDE.md#khi-có-người-rút-lại-đồng-ý).
- [ ] Chạy lại [phép đo runtime](#kiểm-thử-lại) trên bản Claude Code đang dùng.

## Danh mục dữ liệu

Cột cuối là phần không lớp nào trong repo chặn.

| Dữ liệu | Nơi công cụ để | Chưa được che |
|---|---|---|
| Video gốc | `arty-private\clips` | bản trên điện thoại, thẻ nhớ, Downloads |
| Clip đã cắt, khung xương chồng hình | `arty-private` (công cụ từ chối nơi khác) | |
| Ảnh từng khung | `arty-private\labels\<mã>\clip` | ảnh thu nhỏ của Explorer |
| Nháp, bản xuất, điểm khớp | `arty-private\labels\<mã>\<người gán>` | hai người gán dùng chung một tài khoản thì mở được file của nhau |
| So sánh, bản `disputed`, bộ dữ liệu, kết quả engine | `arty-private` | |
| Báo cáo | `arty-private\report.json`; cũng in ra màn hình | báo cáo đã điền rồi đưa vào Git: Owner đọc lại trước |
| Giấy đồng ý, bảng nối mã | Owner giữ, ngoài `arty-private` | mọi lớp ở trên: chỉ dựa vào chỗ Owner để |
| Bản sao tạm | `%TEMP%\arty-annotate-*`, `arty-predict-*` | nằm ngoài ổ mã hóa nếu chọn A |
| Bản sao lưu, đồng bộ | không kiểm soát | OneDrive, Google Drive, iCloud, File History |
| Lịch sử lệnh, trình duyệt | có đường dẫn và mã clip, không có hình | |
| Bản ghi phiên của agent | `~/.claude`; chỉ có thứ agent đã đọc | đã đọc một lần thì không thu hồi được |

## Chờ Owner

1. Chọn cách ly A, B hoặc C ([ADR-032](../DECISIONS.md#adr-032)).
2. Có chép cùng các quy tắc chặn vào cấu hình Claude Code của máy (`~/.claude/settings.json`) không. Việc này đóng khoảng hở số 2 cho mọi thư mục và mọi dự án; đó là cấu hình ngoài repo nên agent không tự làm.

## Kiểm thử lại

```powershell
node --test tests/harness/claude_privacy.test.mjs
uv run --no-project python -m unittest tests.harness.test_private_files tests.harness.test_dockerignore
```

Sau khi đổi `.claude/` hoặc nâng cấp Claude Code, chạy thêm phép đo thật. Nó mở phiên `claude -p` mới, dùng file giả trong thư mục tạm và tốn một ít quota:

```powershell
node tests/harness/privacy_probe.mjs
node tests/harness/privacy_probe.mjs --agent arty-qa-engineer
node tests/harness/privacy_probe.mjs --from backend
```

Phép đo chỉ tính PASS khi thấy lời từ chối hoặc có đối chứng; `INCONCLUSIVE` thì chạy lại. Đổi tên hoặc thêm thư mục được bảo vệ thì sửa đủ năm nơi: `.claude/settings.json` (và bản sao ở `backend/`, `frontend/`), hook, `private_data.py`, `.gitignore`, `backend/.dockerignore`. Test báo lỗi khi một nơi lệch.
