# S002 Video Input — BEFORE the redesign (measured 2026-12-18, HEAD 6792cb3 + working tree, debug web build)

Captured from the running app (Edge via Playwright CLI, viewport 390×844 dark/EN unless the name says otherwise,
synthetic scenarios from the debug gallery). These are the pre-redesign screens; they stay as evidence and are
marked **superseded** by `../after/`.

| Measure | Value | How |
|---|---|---|
| Screen structure | One long scrolling form: intro text, skill, dominant foot, two clip cards with 3 questions each, angle question, consent, button | Screenshots here |
| Taps to reach "ready" with two clips | 16 taps + 2 system-picker selections = 18 interactions | Counted from the flow: foot 1; per clip: Choose video, rights checkbox, Continue (3) + 3 answers (3) = 6, twice = 12; angle 1; consent 1; Prepare 1 |
| Position of the final button with two clips | y = 1 958 dp on an 844 dp screen (content ≈ 2 000 dp) → at least 2 full-screen scrolls before the main action is reachable | `boundingBox()` of "Prepare for analysis" in the `ready` scenario, semantics enabled |
| Controls visible on the empty screen | Dominant foot (2 chips), skill, 2 pick buttons, angle (3 chips), consent switch | Screenshot `before-empty-390x844-dark-en-top.png` |

Known weaknesses seen in these shots (Owner's brief: long forms, many chips at once, cards inside cards):
- A form that needs ~3 screens; the primary action is below the fold.
- Many chips and checkboxes on one screen (foot, 3 questions × 2 clips, angle, consent).
- Green accent from the old theme, not the lime direction; no real hierarchy between the two clips.
- The `missingConsent` and `ready` scenarios rendered byte-identical top and scrolled screenshots (the only difference sits below the fold of the single long page), so the `missingConsent` copies were removed instead of kept as fake evidence. This is the duplicate-screenshot finding A7 and one more reason for the step-based flow.
