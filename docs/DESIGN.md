# ARTY — Design & Experience Specification

**V1.0 · Mobile-first · Proposed design baseline**<br>
Product scope: [PRD](PRD.md). Design tokens and performance thresholds are initial proposals; validate on real devices.

## 1. Design intent
Sports performance tool, not a generic AI chat or dashboard full of statistics. Feel fast, precise, practical. One primary action per screen. Video is the focal point; evidence, explanation and next drill are next in priority. No decorative KPI with fabricated values. Use Inter, clear typography, accessible touch controls, consistent iOS/Android behavior. English-first international UI, Vietnamese localization supported; no hard-coded UI copy in widgets.

## 2. Visual system
| Token | Dark (default proposal) | Light |
|---|---|---|
| Background | #101820 | #F7F9FA |
| Surface | #1C2733 | #FFFFFF |
| Primary text | #F4F7FA | #101820 |
| Secondary text | #B7C4D0 | #485767 |
| Brand accent | #22C55E | #15803D |
| On accent | #101820 | #FFFFFF |
| Warning | #F59E0B | #92400E |
| Error | #EF4444 | #B91C1C |
| Border | #344454 | #D9E1E6 |

Use 4/8/12/16/24/32 dp spacing, 12–16 dp radius, 16 dp screen padding, typography headline 24–28, section 18–20, body 14–16, caption 12–13 sp. Support system scaling; avoid text clipping. Minimum touch 48×48 logical px; verify WCAG 2.2 AA contrast and non-color-only indicators, screen reader semantics, reduced motion, focus order. Colors are proposed; test actual combinations (especially warning/error text). No gradients, glow or unnecessary animations. Brand wordmark ARTY; ART + TY story, no licensed footballer images in branding.

## 3. Information architecture
| Area | Purpose | Phase |
|---|---|---:|
| Home | Resume latest task, new analysis, next drill | 1/2 |
| Analyze | Select skill, input/record clip, quality, job, report | 1/2 |
| Compare | Reference selection, synchronized playback, differences | 1/3 |
| Progress | History, comparable trend, Player DNA and reports | 2/3 |
| Coach | Plan, weekly goals, chat, live | 4/5 |
| Profile/settings | Account, privacy, quota, billing, language, support | 2 |

Phase 1 only accessible prototype Analyze/Compare/Review, no empty tabs. Phase 2 bottom nav proposal Home, Analyze, Compare, Progress, Profile. Coach entry appears only when released; no more than five primary tabs. Library opens from Compare. Live and challenges from Home/Coach in phase 5. All gated screens hidden or explicitly unavailable, no dead buttons.

## 4. Main screen flows
### 4.1 First run / onboarding (S007)
Start with a short explanation and email sign-in or registration. New users open the verification link and set their password, then sign in. Offer password recovery from sign-in. Provide a neutral confirmation after a recovery request, a way to request a fresh link when one expires and a return to sign-in after reset. Users can skip nonessential profile data such as skill or handedness. Ask camera/storage only when used, explain why. Consent is separate from payment and not silently implied by upload. Show age policy once approved. No permission wall at splash.

### 4.2 Analyze / video input (S002, S008, S010)
Primary action `New analysis`. Select supported skill (PoC dứt điểm cơ bản only); show sample silhouette/hướng dẫn góc quay, whole body, lighting, short clip. Two input cards labeled `Your video` and `Reference video`; source badges Local/Cloud and rights/consent status. Preview, replace, retake, remove. Quality validation lists actionable reasons: missing feet, low light, incompatible angle, unsupported codec, duration/size. No arbitrary percent confidence shown to user. If partial analysis possible, explain limitations and ask user to continue. Reference rights acknowledgement before import; no third-party download link input.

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

### 4.6 Coach and growth (S021–S025)
Plan cards with drill, reason, time/reps only from reviewed guidance, goal and completion; user approves plan changes. Chat answer cards link evidence; don't imitate a licensed athlete or claim certainty. Live camera UI has start/stop, tracking status and short cues, avoid attention-demanding interaction during movement; no always-on recording. Challenges show clear completion criteria; share preview + private default, revoke where supported.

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
