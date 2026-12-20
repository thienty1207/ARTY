# S002 Video Input — AFTER the redesign (measured 2026-12-18)

> **Historical (Prompt 05, 18/12/2026). Superseded in part by Prompt 06 (19/12/2026).** This file
> and the screenshots next to it are kept as they were. Since then the Review step shows its
> questions on the page instead of a bottom sheet (24 → 20 taps), Back goes one step back, the
> Confirm summary title no longer repeats "Your video", and the Home screen has a drawn pitch.
> Newer numbers and screenshots: [`../prompt-06/`](../prompt-06/) and the
> [Prompt 06 section of the report](../../README.md#prompt-06-19122026).
>
> Status words used in this folder: **Implemented** = in the code and run; **Verified** = a test or
> a real run shows it works; **Preview-only** = exists only in the debug gallery/toolbar;
> **Planned** = in DESIGN/SPECs, not built; **Pending Owner Review** = UI waiting for the Owner.
> The five-tab bottom navigation is **Planned**, not Implemented (see the table below).

Build: Flutter web **debug** (served on a local port) for the synthetic states, and the Android
**emulator** (API 37, debug build, real Kotlin probe, real `video_player`) for the `android-native-*`
screenshots. Nothing here is a mock-up: every PNG is a capture of the running app. The lime round
button at the top right of the web shots is the debug-only Device Preview toolbar (it does not
exist in release; `scripts/check_release_build.py` proves that).

How the shots were made: `after-<state>-<W>x<H>-<dark|light>-<en|vi>.png`. Wide viewports
(820×1180, 844×390) use the toolbar's "This screen" (no device frame), text size 200 % and
Vietnamese use the same toolbar chips. States come from the debug gallery (`/__preview/video-input/<scenario>`).

## Interactions to reach "ready" with two clips (before → after)

| Measure | BEFORE (one long form) | AFTER (3 steps) |
|---|---|---|
| Taps | 16 + 2 picker selections = 18 | 22 + 2 picker selections = **24** |
| Full-screen scrolls before the main action is reachable | ≥ 2 (button at y = 1 958 dp on an 844 dp screen) | **0** on Add and Review (Continue is pinned); **1** on Confirm to reach the consent switch |
| Controls visible at once on the first screen | foot (2), skill, 2 pick buttons, angle (3), consent | 2 pick buttons, 1 Continue (disabled) |
| Chips/choices on one screen (max) | 23 (foot 2, 18 answer chips, angle 3), all on one page | 5 chips + 1 switch (Confirm: foot 2, angle 3, consent); 9 in the questions sheet, one clip at a time (3 questions × 3) |

Taps go **up by 6** (two Continue taps, and for each clip "Answer questions" + "Done"): this is the
price of showing one decision at a time. We did not hide it: the sheet's "Done" and the two
"Continue" taps are the whole difference. What went down is what the Owner asked for: nothing is
below the fold on the first two steps, the primary action is always on screen, and no screen shows
more than one group of choices. Reducing taps further (for example auto-closing the sheet after the
third answer) is left to the Owner's review.

## Checks next to the shots (all real runs)

- `test/video_input/video_input_matrix_test.dart`: every one of the 16 gallery states lays out in EN/VI × light/dark;
  8 representative states (empty, both clips added, review, full-body warning, over-duration, missing consent,
  ready, rejected) have no overflow at 320×568, 390×844, 844×390, 768×1024 and 1024×768 with text 1× and 2×
  (Vietnamese), and pass Flutter's Android/iOS tap-target, labelled-target and contrast guidelines in both themes.
- 320×568 at text 200 %: the pinned action bar would cover the content, so it scrolls with the page there
  (`VideoInputView.shortHeight`); the button is then the last item and always reachable.

## Comparison with `ARTY-UI-reference.png`

| Reference trait | S002 AFTER |
|---|---|
| Dark background, lime primary button with dark text | Yes (`background` #080D13, `accent` #C1F83A, `onAccent` #0B1118: 15.1:1) |
| Secondary actions as outlined buttons, no fill | Yes (Back, Choose video, Answer questions, Replace video) |
| Selected skill with a lime outline | Skill is fixed to Basic shooting in S002 (ADR-023), shown as a label, not a chip row |
| "Recording tips" expander with a bulb icon | Yes, collapsed by default |
| Bottom pinned CTA | Yes (Continue / Prepare for analysis), SafeArea respected |
| Photography, charts, scores, progress rings | Not used: S002 has no results; no fake numbers, no player photos, no mock-up as background |
| Bottom tab bar (Home / Analyze / Training / Progress / Profile) | Defined in DESIGN.md §3; not built here (outside S002; no other tab has a real screen yet) |

## Known limits

- The light theme was reviewed in the same states; lime fill on white is only 1.25:1, so light buttons carry
  a 1.5 dp `#3F6212` edge (`accentOutline`).
- Screen-reader behaviour (TalkBack/VoiceOver) was **not** run on a device; semantics are covered by the
  widget guideline checks only.
- iOS was not run (no Mac).
