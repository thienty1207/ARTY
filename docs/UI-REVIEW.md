# ARTY — UI Preview and Owner Review

This document defines the shared preview and approval workflow for every SPEC that changes a screen or other user-visible interface. SPEC-001 establishes the toolchain. This preview is a development aid, not a product feature or a substitute for native-device testing.

## Development preview

S001 must verify this candidate command from `frontend/` with the selected SDK. Once recorded, use the verified command in the [root README](../README.md). The fixed port and LAN binding allow phone review.

```powershell
flutter run -d web-server --web-hostname 0.0.0.0 --web-port 8080
```

Open the printed localhost URL in Brave on the development computer. Open `http://<LAN-IP-of-development-computer>:8080` on an iPhone connected to the same Wi-Fi, or scan the preview helper's QR code. The Windows firewall may need to allow the development server on the Private network. Stop the server after review. Never expose this development port to the public Internet.

The exact Flutter version and command must be confirmed in SPEC-001 and recorded in the root README. Web Hot Reload requires Flutter 3.35 or newer. Flutter's web-server mode has limited debugging support, so S001 must verify Hot Reload on Brave. If it fails on the chosen stable SDK, record the limitation and resolve the toolchain before accepting the preview requirement.

`device_preview` supplies device presets and simulated screen metrics. A development-only in-app toolbar must expose iPhone, Android and tablet presets, orientation, Light/Dark, English/Vietnamese, text scale and the screen gallery. The gallery uses synthetic scenarios for loading, empty, error and success. It also displays the LAN URL and QR code. Use fake API/provider adapters. Do not add production credentials or private video to preview data.

Device Preview covers layout-related properties such as screen size, density, safe areas, orientation, brightness, locale, text scale and target platform. It does not certify camera access, native plugins, video decoder behavior, device performance, thermal limits or native iOS/Android rendering. The iPhone LAN view is Flutter Web in the phone's browser. Test those native properties on real devices when their SPEC requires them.

Preview toolbar, gallery, mock routes and simulated device mode are debug-only. Call Device Preview with `enabled: kDebugMode` or an equivalent compile-time guard. Production release must explicitly disable Device Preview and must not register preview routes or controls. S001 records release smoke evidence showing these controls are unavailable.

<a name="test-environment"></a>
## Testing environment for the current phase (Owner, 23/12/2026)

Testing in this phase runs on: the Android Studio Emulator (native debug build and release APK), Flutter Web on localhost, Chromium or Brave on the development computer, Playwright against localhost, widget and integration tests, and GitHub Actions on Linux.

Deferred by the Owner and recorded as `DEFERRED BY OWNER / NOT RUN`, never as a pass: physical Android and iPhone devices, iOS native build and Xcode, Safari on iPhone, TalkBack and VoiceOver on physical devices, and thermal, battery and performance measurements on real phones. No review or test over the LAN is asked for in this phase; preview servers stay on localhost. The LAN preview feature itself stays.

These items are still required before a release. This section does not approve any UI and does not approve a release.

## Per-SPEC screenshot and approval gate

For each SPEC that changes UI, start with the [evidence template](../tests/EVIDENCE-TEMPLATE.md) and record the following in `tests/evidence/SPEC-NNN/README.md`.

- The exact preview command, Flutter version and Brave URL.
- LAN URL/QR instructions when a phone review is useful. For S001 an actual iPhone LAN review is required by S001-T04. Record how to reproduce it without publishing private network details.
- A screenshot for each changed main screen and changed state, taken from the running app with synthetic data.
- The preset or real device, orientation, theme, locale and state used for each screenshot.
- Owner review status and approval date/evidence.

Store screenshots under `tests/evidence/SPEC-NNN/ui/` using a descriptive name such as `analysis-iphone16-portrait-dark-vi-empty.png`. Capture the actual running UI. Do not substitute a design mock or generated image.

When implementation and evidence are ready, set the SPEC to `IN_REVIEW` and set UI review to `PENDING OWNER REVIEW` in STATUS. Keep it there while the owner reviews the screenshot and preview. Record approval and date in the SPEC evidence README and STATUS, then mark UI `APPROVED`. A SPEC with a UI change may become `DONE` only after owner UI approval and all other acceptance criteria pass. Use `N/A` only for a SPEC that has no UI change.

During review, fix visual feedback in the active SPEC and refresh the screenshots. Preserve other uncommitted work. If requested UI feedback changes product scope, record the scope change through the project's decision process.

## Redesign of an existing screen

When a SPEC that is already `IN_REVIEW` or `DONE` gets a visual redesign (for example S002 after the Owner's reference screens, [ADR-024](DECISIONS.md#adr-024)):

- Capture the **before** screenshots from the running app first, then the **after** screenshots. Keep the old evidence, mark it superseded in the evidence README and never delete it.
- Record taps and scrolls needed for the main task before and after, and a short comparison with the Owner's reference. Do not copy the reference image into the app.
- Every screenshot must show a different real state. Two files with identical bytes under different names are not evidence of two states (check with a hash before committing).
- The redesign never approves itself: UI stays `PENDING OWNER REVIEW` until the Owner says otherwise.
