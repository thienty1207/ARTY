# ARTY — Design & Experience Specification

**V1.2 (23/12/2026) · Mobile-first · Proposed design baseline, updated to the Owner's reference screens (dark-first, lime accent, five tabs) and the Prompt 09 navigation ([ADR-026](DECISIONS.md#adr-026))**<br>
Product scope: [PRD](PRD.md). Design tokens and performance thresholds are initial proposals; validate on real devices.

## 1. Design intent
Sports performance tool, not a generic AI chat or dashboard full of statistics. Feel fast, precise, practical. One primary action per screen. Video is the focal point; evidence, explanation and next drill are next in priority. No decorative KPI with fabricated values. Use Inter, clear typography, accessible touch controls, consistent iOS/Android behavior. English-first international UI, Vietnamese localization supported; no hard-coded UI copy in widgets.

## 2. Visual system
**Direction (Owner reference screens, 18/12/2026; supersedes the green accent of the S001 baseline).** A modern, minimal, premium sports app focused on video and personal performance. **Dark is the primary presentation** (deep blue-black, low-contrast surface hierarchy) with a bright **lime accent**; a complete Light theme is required. Inter or the system font. Large, real video thumbnails; one dominant call to action per screen; consistent icons; short, natural motion. Football photography only with clear usage rights; no famous-player images in branding and the mockup is never used as a background. The tokens below are the starting proposal, taken from the reference images and checked for contrast; adjust against real screens and devices.

**Semantic tokens.** Code and screens use these names; no colour literal outside the theme file. Values in dark / light:

| Semantic token | Dark | Light | Use |
|---|---|---|---|
| `background` | #080D13 | #F4F6F8 | Screen |
| `surface` | #101820 | #FFFFFF | Cards, sheets, app bars |
| `surfaceElevated` | #16212C | #EBEFF3 | Raised or selected surface |
| `border` | #26313B | #D5DCE3 | Dividers (decorative, not an input edge) |
| `borderStrong` | #66788A | #7A8794 | Input, drop zone and control edges |
| `textPrimary` | #F5F7FA | #0E151C | Body and titles |
| `textSecondary` | #A5AFBA | #4A5662 | Supporting text |
| `accent` | #C1F83A | #C1F83A | Primary button and key highlight fill |
| `onAccent` | #0B1118 | #0B1118 | Text and icons on `accent` (dark on lime in both themes) |
| `accentText` | #C1F83A | #3F6212 | Accent used as text, link or icon on `background`/`surface` |
| `accentOutline` | transparent | #3F6212 | Edge of an `accent` fill on a light surface |
| `success` | #91DB43 | #3F7A12 | Positive state text/icon |
| `warning` | #F5B942 | #8A5A00 | Warning text/icon |
| `error` | #FF646B | #C62833 | Error text/icon |
| `scrim` | 60% #000000 | 40% #0E151C | Behind sheets and dialogs |

Measured WCAG contrast (calculated 18/12/2026 from the values above, not from screenshots): dark `textPrimary` on `surface` 16.7:1, `textSecondary` on `surface` 8.0:1, `accent` on `background` 15.6:1, `error` on `surface` 6.2:1, `warning` on `surface` 10.1:1; light `textPrimary` on `surface` 18.4:1, `textSecondary` on `surface` 7.5:1, `accentText` on `surface` 7.1:1, `success` 5.2:1, `warning` 5.9:1, `error` 5.6:1; `onAccent` on `accent` 15.1:1; `borderStrong` against `surface` 3.9:1 (dark) and 3.7:1 (light) so control edges pass 3:1. The lime fill on a white surface is only 1.25:1, so on Light a lime button also carries `accentOutline` (7.1:1) and a label that never relies on colour alone. Re-measure on the running app when components change.

Use 4/8/12/16/24/32 dp spacing, 12–16 dp radius, 16 dp screen padding, typography headline 24–28, section 18–20, body 14–16, caption 12–13 sp. Support system scaling; avoid text clipping. Minimum touch 48×48 logical px; verify WCAG 2.2 AA contrast and non-color-only indicators, screen reader semantics, reduced motion, focus order. Brand wordmark ARTY with a sporty character; ART + TY story.

**Prefer:** one primary action per screen; clear visual hierarchy; important content in the thumb zone (one-handed use); progressive disclosure; short natural copy.

**Avoid:** long forms that fill several screens; many checkboxes or choice chips at once; cards inside cards; thick borders; heavy shadows; decorative gradients, glassmorphism or neon glow; dashboards with invented numbers; long explanatory paragraphs; an admin-panel look; placeholders that lower quality; emoji in place of icons; the old green or stray gradients in the new theme.

## 3. Information architecture
The five destinations live in one persistent shell since Prompt 09 (Owner request of 22/12/2026, [ADR-026](DECISIONS.md#adr-026)). Training, Progress and Profile are foundation screens: they show their real state (empty or guest) and, in debug builds only, synthetic samples. The features behind them belong to [S027](specs/SPEC-027-TRAINING-SESSION.md), [S012](specs/SPEC-012-HISTORY-PROGRESS.md) and [S007](specs/SPEC-007-AUTH-PROFILE.md). These entry points do not change the release plan.

| Tab | Contents | Owner SPEC / phase |
|---|---|---|
| **Home** | Logo, notifications and avatar, Analyze technique, Skill score and four-week trend, optional promotions, two latest analyses with access to history | S002 entry (1), S007/S012/S027 (2) |
| **Analyze** | Modes **Compare with Idol**, **Analyze My Technique** (after the PoC, behind its gate), **Compare with Myself**; skill selection; Record / Upload; quality check; analysis results; video comparison; technical feedback | S002–S006 (1), S010 (2), S012 |
| **Training** | Recommended sessions; active session; drill list; exercise demonstration; submit attempt; assessment; retry; Final Challenge; session summary | S027, S028 (2); S021 later |
| **Progress** | Skill history; session history; personal improvement; charts; before/after comparison; skill breakdown; Player DNA and achievements in their own phases | S012 (2), S019 (3), S024 (5) |
| **Profile** | Account; player profile; physical information; preferred position; dominant foot; favourite player; goals; language; appearance; privacy; subscription and quota when implemented; support; delete account | S007, S013, S014 (2) |

Compare lives inside Analyze, not as a tab. AI Coach opens from Training and from analysis results as the roadmap releases it ([S022](specs/SPEC-022-AI-COACH-CHAT.md)); there is no sixth tab. The reference library opens from Analyze. Live coaching and challenges are Phase 5 entries from Home or Training. All gated screens are hidden or explicitly unavailable.

### 3.1 Navigation (Prompt 09)
Two levels, no third navigation pattern.

| Level | Screens | Bottom bar | Back |
|---|---|---|---|
| 1 · tab roots | `/` Home, `/analyze`, `/training`, `/progress`, `/profile` | Always visible, same place and design | No arrow; Android Back from a tab other than Home goes Home, at Home the system leaves the app |
| 2 · feature screens | `/analysis/new` (video input); later detail screens | Hidden | App-bar arrow, system Back and browser Back return to the screen that opened it, with its state |

* **Bottom bar:** Home's design, dark in both themes: icon above label, lime for the active tab, grey for the others, five equal widths, thin top divider, safe area below, no centre button. Labels Home / Analyze / Training / Progress / Profile (Trang chủ / Phân tích / Tập luyện / Tiến độ / Hồ sơ); at large text sizes all labels shrink by the same factor until the longest word fits, never mid-word. Each item tells a screen reader its name and whether it is selected.
* **Tab state:** every tab keeps its own screen and scroll position while another is shown. Tapping the active tab scrolls it to the top (without animation when reduce motion is on). Hidden tabs are not focusable, not read aloud and do not animate; under a sheet or a feature screen the Home carousel waits.
* **Addresses:** typing an address or reloading opens that screen. A feature screen opened by its address alone leads back to Analyze. Browser Forward never revives a closed video session and a reload restores no personal video or draft.
* **Home buttons:** `Analyze technique` opens the Analyze tab, the avatar opens Profile, `See all` opens Progress; a recent result opens its summary sheet (release builds show only real results, which do not exist yet).

### 3.2 First-time user journey (target)
Welcome → Register / Sign in → Player Profile → Home → Analyze → Select Skill → Upload Personal Video → Select Reference → Quality Check → Consent → Analyze → Technique Review → Strengths & Improvements → View Evidence → Start Training Session → Perform Drill → Upload Attempt → Assessment → Retry / Complete → Final Challenge → Progress → Next Session.

Onboarding is short and lets the user skip non-essential information. Permissions are requested at the moment they are needed, never all at app start. A new account never shows a score or session that does not exist. This is the target journey; each step appears only when its SPEC is delivered.

## 4. Main screen flows
### Home (Owner reference 5, 20/12/2026)
Home uses a local dark palette (#050A10, #CCFF33, #FFFFFF and #A0A8B4), 16 dp gutters, safe insets and a fixed bottom bar. Keep the score and sparkline directly on the background. Place the 2.2:1 carousel between the score and recent results. Support swiping, automatic paging, pause via the indicators, sponsored disclosure and an internal detail sheet. Hide the carousel when empty. A debug build may show synthetic results, profile photography and promotions. A release build waits for real data and shows empty history. No order, paid placement, analytics beacon or backend write occurs. To open the development toolbar from Home, long-press the wordmark. Keep the gallery shortcut off Home.

### Main tab screens (Prompt 09)
Analyze, Training, Progress and Profile share one frame: a 26 sp page title (no logo, no back arrow), one centred column of at most 510 dp with 16 dp gutters, the Home palette in Dark and the semantic tokens of section 2 in Light. Status and navigation bar icons follow what is really behind them (Home is dark in both themes, so its icons are always light).

* **Analyze:** subtitle `Choose your analysis mode`; the `Compare with Idol` card (licensed football picture, the dark gradient sits behind the words at every text size, the whole card opens the flow, never taller than half a short screen); `Analyze My Technique` and `Compare with Myself` as quieter cards marked `Coming soon` that only explain; recent analyses (at most two, `See all` → Progress) only when there is data. Opening this tab creates no video session, player or file.
* **Training:** without data `Your training starts here` and `Analyze technique` → Analyze. Debug sample: current session, recommended drills, recent sessions; `Continue training` says it is a preview.
* **Progress:** without data `No progress yet` and the same button; never a score, not even 0. Debug sample: Skill score, four-week trend with a spoken summary, breakdown by skill and session history (colour is never the only cue).
* **Profile:** a guest header (`Accounts are not available yet.`) or the debug sample; groups Player, Preferences, Account and Support; anything not built says `Coming soon`; no fake account, subscription, sign-out or delete.

### 4.1 First run / onboarding (S007)
Start with a short explanation and email sign-in or registration. New users open the verification link and set their password, then sign in. Offer password recovery from sign-in. Provide a neutral confirmation after a recovery request, a way to request a fresh link when one expires and a return to sign-in after reset. Users can skip nonessential profile data such as skill or handedness. Ask camera/storage only when used, explain why. Consent is separate from payment and not silently implied by upload. Show age policy once approved. No permission wall at splash.

### 4.2 Analyze / video input (S002, S008, S010)
The Home action `Analyze technique` opens the Analyze tab, whose `Compare with Idol` card opens `New analysis` directly, without the bottom bar. S002 is the two-clip proof of concept (Compare with Idol); it is built as three short steps with one dominant action each, and the Owner reviews it at [UI-REVIEW](UI-REVIEW.md).
1. **Add videos** (compact app bar, skill `Basic Shooting`): two large zones, `Your video` and `Reference video`, each showing its source, a real thumbnail once chosen and the limits briefly (60 s, 100 MB; 10–30 s recommended). Expandable `Recording tips` (side view, whole body, steady, enough light, one person). Bottom button `Continue`, enabled when both clips are valid. The rights acknowledgement still appears before a picker opens; third-party URLs are never accepted.
2. **Review**: preview with play/pause, `Replace` and `Remove`, minimal metadata, and the three quality questions **on the page**, one clip at a time (changed in Prompt 06; it was a bottom sheet with a `Done` button). The first clip with unanswered questions has them open; each tap is saved at once; when it is complete it folds into a one-line summary (`Edit answers` reopens it) and the next clip's questions open by themselves. Every group is titled with the clip it is about, and a quality warning sits directly under the answer that caused it; when a clip is folded its warnings are listed under `Edit answers` with 12 dp above the first one and 8 dp between them, so a warning never touches a button. Nothing is pre-selected and `Not sure` is never turned into `Yes` or `No`. **One group of questions is open at a time**: the first unanswered clip by default; opening another folds it, neither is locked, and a finished clip opened to change answers stays open while editing.
3. **Confirm**: summary titled `Selected videos` (not a repeat of a clip name), dominant foot, camera angle, quality status, processing consent and clear list of anything missing, with a way back to edit. Quality warnings keep the video they are about: a statement both clips share (same code, severity and source) appears once titled `Both videos`; otherwise each one is titled `Your video` or `Reference video`; a statement about the pair (camera angles) is titled `The two videos compared`. A measured statement is never merged with one the user reported. The result of `Prepare for analysis` (`Videos ready`, or the list of what is missing) is brought into view when the button is pressed, because it is drawn above or below the part of a long page the user may be looking at; the page never scrolls by itself while someone is editing.

**A replacement that fails** keeps the previous video and says so on that video: the cause, `The previous video is still selected.`, `Try again` and `Keep current video`. The step cannot be left until one is chosen. Cancelling the picker changes nothing. **A change of videos clears the processing consent**; the consent text says it covers these two videos. A pick Android recovered asks `Which video is it?` with one button per role, each opening the rights box.

**Video status** uses words and an icon, never colour alone: `Ready`, `Ready with suggestions` (advice only, e.g. a clip under 10 s), `Action required` (something blocks), `Processing`, `Needs your answers`, `Can't be used`. None of them claims the video was analysed. A statement that covers both videos is written in the plural. The list of what is missing ends the page and stops about 16 dp above the action bar; a longer list starts at the top of the page area. Each new step starts at its top. Buttons that repeat per video carry the video's name for a screen reader, and every target is at least 48 x 48 dp, including the carousel's pause control on Home (the dots stay small inside it).

On the web the thumbnail is one frame cut by the browser from the chosen file; when that fails the neutral stand-in is shown.

On a wide screen the step header (progress bar and label), the page and the action bar share one centred column of at most 960 dp, so their left and right edges line up; the app bar and the bar's background stay full width.

**Back** (system button, app-bar arrow, browser back) goes one step back (Confirm → Review → Add) and keeps both videos and every answer; only from `Add videos` does it leave the screen, which ends the session and deletes ARTY's temporary copies. The screen always has a way back: to the screen that opened it, or to Analyze when its address was opened directly. Nothing is kept as a draft and nothing goes to a server.

**Add videos with a refused clip.** A refused clip is explained on its own zone, under that zone's title and above its button (which video, what is wrong, a `Replace video` button); a file over the size limit is refused before any decoder opens it, can be dismissed, and a good file replaces it; a one-line banner above names which video needs fixing. When both clips are known and one is refused the pair is refused as a pair (a `rejected` manifest exists, see [SPEC-002](specs/SPEC-002-VIDEO-INPUT.md#2-input--output-và-hợp-đồng)); `Continue` stays off and the user is never taken to `Confirm`.
States: empty, picking, validating, one clip, two clips, preview, invalid file, unsupported codec, duration or size exceeded, permission denied, full-body warning, low-light warning, missing consent, ready, rejected, cancelled, retry. Every error names its cause, the fix and a button, and never shows a path or exception text. A rejected pair is shown as rejected, never as ready. Quality validation lists actionable reasons: missing feet, low light, incompatible angle, unsupported codec, duration/size. No arbitrary percent confidence is shown. If partial analysis is possible, explain limitations and ask the user to continue.

### 4.3 Upload and job progress (S008/S009)
Upload progress is real bytes sent; processing shows stages (Queued → Checking → Analyzing → Preparing report), no fake percentage or guaranteed ETA. Cancel, retry, pause/resume where supported; job ID persisted after app restart, notification only with opt-in. User can navigate elsewhere; show small active job indicator. Offline and quota errors retain draft. Duplicate tap disabled visually but server idempotency remains mandatory. Show clear entitlement consumption before submission, outcome/refund status after job.

### 4.4 Review and comparison (S004/S005/S006/S011/S017)
```text
┌────────────────────────────────┐
│ Analysis · Shooting       ⋯    │
│ [Your video] [Reference video]  │
│ video + optional pose overlay   │
│ play/pause · 0.5x · frame step   │
│ ── phase timeline / markers ──   │
│ Evidence 01     00:03.200       │
│ Observation + uncertainty       │
│ Difference by comparable metric │
│ Suggested drill         [Save]  │
└────────────────────────────────┘
```
Portrait phone: stack video panels or side-by-side only where readable; fullscreen landscape option. Synchronized mode anchors same phase; independent mode explicit. Controls: seek, speed, frame step if supported, overlay toggle, evidence chips that seek video, accessible text alternatives. Timeline highlights actual evidence range. Compare panel shows metric value/unit, phase, source, difference, caveat; `Not comparable` where angle/visibility mismatch. No score until rubric gate; never render null as zero. Separate sections Observed / Possible explanation / Try next. Feedback action `Report incorrect analysis`. Avoid implying endorsement by reference athlete.

### 4.5 History / progress (S012/S019)
List with thumbnail, date, skill, status, report link; filters and pagination. Progress chart shows compatible measurements only, gaps, date range, unit/rubric. Empty state suggests first analysis. Player DNA appears only after enough observations; report shows denominator and evidence. Export explicit action and rights/privacy check.

### 4.6 Training and coach (S027, S028, S021–S025)
**Training tab (S027/S028).** Since Prompt 09 the tab exists only as a foundation (empty state, debug sample); what follows is not built. A session card lists its drills in order, each with the reason (linked to evidence), the demonstration and the criteria shown before the user starts. Submit an attempt by recording or choosing a clip; the result shows the target, the previous result, a compatible difference, what improved, what to fix, video evidence and three actions: `Try Again`, `Continue`, `Save for Later`. When data or an approved rubric is missing the card says so plainly (no score, no zero). The Final Challenge compares the first and last clip per criterion and never invents progress. Rest, postpone and extra guidance are always available; pain or dizziness shows a stop-and-see-a-professional notice, never a diagnosis.

**Coach and growth (S021–S025).** Long-term plan cards with drill, reason, time/reps only from reviewed guidance, goal and completion; the user approves plan changes. Chat answer cards link evidence; do not imitate a licensed athlete or claim certainty. Live camera UI has start/stop, tracking status and short cues, avoids attention-demanding interaction during movement; no always-on recording. Challenges show clear completion criteria; share preview + private default, revoke where supported.

### 4.7 Account, privacy, billing (S007/S013/S014)
Settings include profile, sign out, language, local/cloud media, consent, quota, manage purchases/restore/cancel via store, delete video/account and feedback. Return to sign-in after logout or session revocation and hide the previous account's private data. Show current price/renewal from store, no dark patterns. Confirm destructive actions and provide a progress/status receipt. Accessibility and privacy are available to all users.

## 5. Common states and microcopy
| State | Example copy / behavior |
|---|---|
| Empty | Add a short clip to begin. / Chọn clip ngắn để bắt đầu. |
| Unsupported | This angle does not show your full movement. Try recording from the side. |
| Insufficient data | Không đủ dữ liệu để đánh giá chỉ số này. |
| Queued | Đã nhận yêu cầu. Bạn có thể rời màn hình. |
| Partial | Phân tích một phần; chưa xác định được các mục được liệt kê. |
| Failed | Không thể hoàn thành. Thử lại / xem chi tiết; không đổ lỗi user. |
| Offline | Đã lưu nháp trên thiết bị; tiếp tục khi có mạng. |
| Quota | Hiển thị hạn mức còn lại, thời điểm reset nếu có, không ép mua. |
| Deleted/revoked | Không còn quyền truy cập. |

## 6. Mobile performance rules
Lazy thumbnail/model loading, release video controllers, hardware playback, native buffers bounded, no raw frames through Dart channels, isolate CPU calculations, pause polling offscreen, respect thermal/battery, virtualized lists. Use meaningful motion 120–240ms, reduced-motion option. App must not freeze while uploading or analyzing; support interrupt/rotation/low storage and Android back navigation. Performance targets defined in ARCHITECTURE, not guaranteed.

## 7. Design QA / release evidence
For every affected screen verify normal/loading/error/empty/offline/permission/insufficient data, small phone and large text, TalkBack/VoiceOver, keyboard, safe area, dark/light, localization, 60fps target in profile/release build. Capture actual screenshots with synthetic data and test record, not invented designs presented as built. Design changes affecting product scope need ADR/owner approval.

## 8. Development preview and owner review
SPEC-001 provides a debug-only Flutter Web preview opened in Brave. The preview toolbar supports named iPhone, Android and tablet presets, portrait/landscape, Light/Dark, English/Vietnamese, text scale and a screen gallery with synthetic loading/empty/error/success states. A LAN URL and QR let the owner open the web preview on an iPhone on the same network. This is a browser-based layout review, not a native iOS run or hardware validation.

For every SPEC that changes UI, provide the exact run command, Brave URL, LAN/QR instructions, SDK version and screenshot evidence in `tests/evidence/SPEC-NNN/ui/`. Name images with screen, device, orientation, theme, locale and state. Include at least the main flow plus changed edge states. Do not use personal video or production data. Mark UI `PENDING OWNER REVIEW` while waiting for approval and record the owner's approval in the evidence and STATUS handoff before marking that SPEC DONE. See [UI-REVIEW](UI-REVIEW.md).
