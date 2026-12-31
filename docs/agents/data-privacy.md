# Dữ liệu người thật và agent AI

Mọi thứ một agent AI đọc đều được gửi tới nhà cung cấp model. [Mẫu đồng ý](../../tests/fixtures/football/CONSENT-FORM.md) hứa rằng video chỉ xử lý trên máy của người giữ. Vì vậy Owner quyết định (28/12/2026): **không agent AI nào được đọc dữ liệu của người thật**, kể cả phiên chính, chuyên gia, skill, MCP và Codex.

**Hiện nay: CHƯA đủ điều kiện nhận clip người thật.** Các lớp trong repo chặn được nhầm lẫn, không phải ranh giới bảo mật. Còn thiếu [cách ly ở mức hệ điều hành](#cách-ly-ở-mức-hệ-điều-hành) (đã chọn cách, chưa làm) và [mẫu đồng ý được duyệt](#trước-clip-người-thật-đầu-tiên). Owner đã hoãn pilot với người thật (28/12/2026).

## Quy ước

Owner tạo một thư mục tên đúng là **`arty-private`**, **ngoài repo**. Khi pilot bắt đầu, nó nằm trong hồ sơ của [tài khoản Windows riêng](#cách-ly-ở-mức-hệ-điều-hành), không ở gốc ổ D. Mọi thứ về người thật nằm trong đó:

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
| Bộ dữ liệu nghiên cứu công khai đủ điều kiện | vị trí điểm gắn có đồng ý bằng văn bản | [Có giới hạn](#bộ-dữ-liệu-nghiên-cứu-công-khai) |
| Clip có giấy phép đã đăng ký | `lic-*` trong `dataset.json` | Được, theo giấy phép; khi gán nhãn thử thì thêm `--work-dir` là thư mục tạm |
| Dữ liệu gốc của người thật | video, ảnh khung, giấy đồng ý, bảng nối mã | **Không** |
| Dữ liệu dẫn xuất | pose, khung xương, góc, mốc thời gian, nhãn, kết quả engine, báo cáo từng clip | **Không.** Không có tên người nhưng vẫn là dữ liệu về một người |
| Số tổng hợp | sai số trung bình của cả bộ | Được, sau khi Owner đọc và xác nhận không dòng nào nói về một người. Với 3–5 clip, "tổng hợp" có thể vẫn là một người |

## Bộ dữ liệu nghiên cứu công khai

Owner cho phép ngày 31/12/2026 (Prompt 18, mục 8.1): agent được tự chọn, tải và xử lý bộ dữ liệu nghiên cứu công khai đủ điều kiện. Đây là ngoại lệ có giới hạn, không áp dụng cho clip riêng hay các thư mục `arty-*`.

1. **Trước khi tải:** ghi nguồn, phiên bản, checksum, giấy phép, phê duyệt đạo đức và sự đồng ý của người tham gia vào một file nguồn trong `tests/evidence/`. Thiếu bằng chứng về giấy phép **hoặc** về người tham gia thì không tải. Chỉ người lớn, không người nổi tiếng, không bộ cần tài khoản hay đơn xin.
2. **Agent chỉ chạy công cụ và đọc số của cả nhóm.** Không mở ảnh, video, thông tin cá nhân, hay pose, nhãn, dòng số của một người; không nhận dạng, không so người này với người kia, không huấn luyện model.
3. **Nơi để:** ngoài repo và ngoài thư mục đồng bộ, không dùng tên `arty-private`. Xong việc thì xóa bản tải về, pose và file trung gian, rồi ghi lại.
4. **Được rời máy:** số tính trên ít nhất 5 người. Giá trị cao nhất hay thấp nhất là của một người nên không ghi. Không file gốc hay file theo từng người nào vào Git, CI, báo cáo hay nhà cung cấp.
5. **Nghi ngờ về sự đồng ý:** dừng, đưa bộ đó khỏi bằng chứng nghiệm thu, ghi lý do. COMFI bị loại theo cách này.

Mức giữ: POLICY ONLY, cộng phần công cụ tự từ chối.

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
2. **Phiên không mở ở gốc repo.** Claude Code chỉ đọc cấu hình của thư mục nó được mở. `backend\` và `frontend\` đã có bản sao quy tắc; mở ở `docs\`, `scripts\` hoặc dự án khác thì không có lớp nào. Quy tắc ở mức máy sẽ đóng được, nhưng Owner quyết định không đổi cấu hình của máy (28/12/2026), nên khoảng hở này còn nguyên: luôn mở phiên ở gốc repo, `backend\` hoặc `frontend\`.
3. **Codex và công cụ AI khác** không đọc cấu hình này. Chúng chỉ gặp lời dặn và phần từ chối trong công cụ ARTY; tên biến của Codex chưa kiểm được.
4. **Máy chủ MCP và script đã chạy sẵn** có cùng quyền với tài khoản Windows. Hook chỉ thấy tham số của lời gọi.
5. **Clip riêng đặt sai chỗ.** Ở thư mục tên khác, chỉ `prepare_annotation` và `predict_clips` nhận ra clip lạ; agent vẫn mở được file, và các công cụ nền như `cut_clip` vẫn chạy. Ảnh, video và pose không có dấu hiệu nào cho biết là của người thật, nên test cũng không bắt được khi chúng bị đổi tên rồi đưa vào Git.
6. **Bản sao ngoài tầm công cụ**: điện thoại, thẻ nhớ, đồng bộ đám mây, Thùng rác, ảnh thu nhỏ của Explorer, lịch sử trình duyệt và PowerShell, bản sao tạm trong `%TEMP%` khi một lần chạy bị tắt ngang (lần chạy sau xóa bản cũ hơn một ngày).
7. **Dán vào chat**: ảnh chụp màn hình hoặc đoạn nhãn mà Owner tự dán thì không lớp nào chặn.

Graphify chỉ thấy những gì đã push lên GitHub. CI chỉ có file trong Git.

## Cách ly ở mức hệ điều hành

**Owner chọn B ngày 28/12/2026 ([ADR-032](../DECISIONS.md#adr-032)). Chưa triển khai, chưa kiểm chứng:** chưa có tài khoản nào được tạo, chưa đổi quyền Windows. Cho tới khi làm và thử xong, coi như lớp này chưa có.

| | Cách làm | Chặn được | Không chặn |
|---|---|---|---|
| **B. Tài khoản Windows thứ hai** (đã chọn, chưa làm) | Video, công cụ gán nhãn và trình duyệt chạy ở tài khoản riêng, không cài AI. Dữ liệu trong hồ sơ của tài khoản đó; thư mục ở ổ D thường cho mọi tài khoản đọc, để ở đó thì cách này không có tác dụng | Agent ở tài khoản chính, kể cả khi quên đóng | Agent chạy bằng quyền quản trị; người cầm máy đang mở khóa |
| A. Ổ mã hóa BitLocker | File ổ ảo, chỉ mở khi mọi AI đã đóng | Mọi tiến trình khi ổ khóa | Mọi thứ khi ổ mở; bản tạm ở ổ C |
| C. Máy khác không có AI | Máy cũ, không mạng | Mạnh nhất | Mất máy, chép nhầm |

## Trước clip người thật đầu tiên

- [x] Owner chốt định hướng của [mẫu đồng ý](../../tests/fixtures/football/CONSENT-FORM.md) (28/12/2026): giữ tối đa 6 tháng, Owner xóa, không sao lưu, không công bố kết quả cá nhân, HLV chỉ được xem khi người tham gia chọn.
- [ ] Owner duyệt chính mẫu đó, sau khi người có chuyên môn pháp lý xem. Hiện vẫn là bản nháp, chưa được dùng.
- [x] Owner chọn cách ly: B (28/12/2026).
- [ ] Owner tạo tài khoản riêng, rồi tập trọn quy trình ở đó bằng clip có giấy phép, gồm cả Docker và một lần chạy bị tắt ngang.
- [ ] Từ tài khoản chính, Owner thử mở một **file giả** đặt trong thư mục dữ liệu, bằng PowerShell và bằng một container Docker. Cả hai phải bị Windows từ chối.
- [ ] Tắt đồng bộ ảnh và thư mục đám mây ở những chỗ có video; chép bằng cáp.
- [ ] Đóng Claude Code, Codex, trợ lý trong trình soạn thảo và tiện ích AI của trình duyệt trước khi mở dữ liệu. Owner tự gõ lệnh trong một cửa sổ PowerShell mở mới.
- [ ] Thử xóa một clip ở [mọi chỗ trong hướng dẫn](../../tests/fixtures/football/PILOT-GUIDE.md#khi-có-người-rút-lại-đồng-ý).
- [ ] Chạy lại [phép đo runtime](#kiểm-thử-lại) trên bản Claude Code đang dùng.

## Điện thoại dùng bản thử của SPEC-003

Bản thử xử lý video ngay trên điện thoại và không gửi gì đi, nhưng bản debug mở nhiều cửa hơn bản phát hành. Security soát ngày 31/12/2026: được dùng với các điều kiện này.

- Chỉ dùng video **của chính Owner**, trên điện thoại của Owner. Người khác, kể cả đồng đội trong hình, phải theo [danh sách ở trên](#trước-clip-người-thật-đầu-tiên).
- Điện thoại chạy **Android 13 trở lên**. Bản cũ hơn vẫn hiện hình video ở danh sách ứng dụng gần đây.
- Cài xong thì **tắt gỡ lỗi USB và gỡ lỗi qua Wi-Fi, rồi rút cáp, trước khi mở video thật đầu tiên**. Khi còn bật, mọi công cụ trên máy tính đọc được dữ liệu của bản debug.
- Không agent nào chạy `adb` hay bài kiểm tích hợp trên điện thoại đó. Công cụ kiểm của repo chỉ nhận emulator.
- App chép video vào vùng riêng của nó và xóa khi rời phần video. Nếu app bị tắt ngang, bản chép còn lại: mở lại phần video **sau ít nhất 10 phút** (bản mới hơn được giữ), hoặc xóa dữ liệu của app.
- Xong đợt thử thì gỡ app.

**Trước một bản phát hành có phần này:** tắt sao lưu của Android (`allowBackup`), xóa bản chép sót ngay khi mở app, soát thông báo bản quyền của các thư viện nằm trong MediaPipe.

## Danh mục dữ liệu

Cột cuối là phần không lớp nào trong repo chặn.

| Dữ liệu | Nơi công cụ để | Chưa được che |
|---|---|---|
| Video gốc | `arty-private\clips` | bản trên điện thoại, thẻ nhớ, Downloads |
| Bản chép video trong bản thử trên điện thoại | vùng riêng của app, xóa khi rời phần video | còn lại khi app bị tắt ngang; bản debug đọc được qua USB; bản sao lưu của Android |
| Clip đã cắt, khung xương chồng hình | `arty-private` (công cụ từ chối nơi khác) | |
| Ảnh từng khung | `arty-private\labels\<mã>\clip` | ảnh thu nhỏ của Explorer |
| Nháp, bản xuất, điểm khớp | `arty-private\labels\<mã>\<người gán>` | hai người gán dùng chung một tài khoản thì mở được file của nhau |
| So sánh, bản `disputed`, bộ dữ liệu, kết quả engine | `arty-private` | |
| Báo cáo | `arty-private\report.json`; cũng in ra màn hình | báo cáo đã điền rồi đưa vào Git: Owner đọc lại trước |
| Giấy đồng ý, bảng nối mã | `arty-private-consent`, ngoài repo: quy tắc và hook che theo phần đầu của tên, công cụ không nhận làm nơi ghi kết quả | bản để ở thư mục tên khác, bản giấy |
| Bản sao tạm | `%TEMP%\arty-annotate-*`, `arty-predict-*`, trong hồ sơ của tài khoản chạy công cụ | |
| Bản sao lưu, đồng bộ | không được có trong pilot (Owner, 28/12/2026) | công cụ không kiểm được: OneDrive, Google Drive, iCloud, File History |
| Lịch sử lệnh, trình duyệt | có đường dẫn và mã clip, không có hình | |
| Bản ghi phiên của agent | `~/.claude`; chỉ có thứ agent đã đọc | đã đọc một lần thì không thu hồi được |
| Người được chọn và đường bám theo người đó ([thử nghiệm 16C](../../tests/evidence/SPEC-003/subject/prompt16c-selection.md)) | chưa có: thử nghiệm chỉ chạy trên clip do repo dựng từ cảnh có giấy phép. Công cụ kiểm bằng danh sách checksum (`backend/tests/support/select_work.py`); danh sách này chặn nhầm lẫn, không chặn người cố tình sửa nó | muốn dùng với người thật thì phải có lớp ngoài như `scripts/predict_clips.py` trước, rồi soát bảo mật lại |

**So màu áo không phải nhận dạng người, trong đúng giới hạn này.** Thử nghiệm 16C so mảng màu ở phần thân với khung hình gần nhất đã xác nhận, cách không quá 500 ms, chỉ trong bộ nhớ và trong một clip. Nhớ lâu hơn, lưu mảng màu lại hay so giữa hai clip là nhận dạng lại một người: cần Owner quyết trước. Mảng màu bị xóa khi mất dấu và khi đóng clip. Đây là cách hiểu của dự án, không phải ý kiến pháp lý: người duyệt mẫu đồng ý cần xác nhận.

## Owner đã quyết

Ngày 28/12/2026, sau báo cáo 16A:

1. Cách ly: phương án B, làm khi bắt đầu pilot. Agent không tự tạo tài khoản hay đổi quyền.
2. Không đổi cấu hình Claude Code của máy (`~/.claude/settings.json`); các biện pháp ở trong phạm vi dự án.
3. Hoãn pilot với người thật, và mọi việc cần Owner chuẩn bị dữ liệu.

Còn lại trước clip đầu tiên: [các mục chưa đánh dấu ở trên](#trước-clip-người-thật-đầu-tiên).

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
