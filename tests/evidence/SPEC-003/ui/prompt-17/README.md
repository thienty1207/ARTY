# P17-MOB-1: proposed person-selection screens

UI status: **PENDING OWNER REVIEW**. 30-31/12/2026, base `21f505c` plus uncommitted work, Flutter 3.50.3.
These screens exist only in the debug preview. No engine, model, camera, file or network is behind them,
no app route leads to them, and the pictures are drawn figures.

## Open them

From `frontend/`: `flutter run -d web-server --web-hostname localhost --web-port 8123`, open
`http://localhost:8123/#/__preview` and pick the section "Person selection (proposed)". One scenario directly:
`/#/__preview/person/<name>`, with `chooseNone`, `chooseOne`, `chooseMissed`, `chooseSingle`, `chooseReference`,
`contact`, `contactCantTell`, `measuring`, `lostAlike`, `lostHidden`, `lostReference`, `unreadableHdr`, `unreadable`.

## Screenshots

Real renders of the debug web preview (playwright-cli), 390x844, light, Vietnamese unless the name
says otherwise: 01-03 choosing (nobody, one, tap on nobody), 04 contact after "I can't tell", 05 measuring,
06 lost track, 07 lost track in the reference video, 08 HDR, 09 reference video, 10 dark English, 11 320x568 at 200 % (scrolls), 12 tablet
landscape, dark. The round button at the top right is the preview toolbar, not part of the screen.

## To look at

- All words are those of the proposal page.
- Around the chosen person the picture gets 0.4 of the `scrim` token's opacity, in both themes, so that the
  others can still be told apart.
- The screen-reader "list" is one ordered node per person, placed on the person.

## Checks

- `flutter analyze`: no issues. `flutter test`: all passed (1877, 1 skipped).
- Layout matrix: 320x568, 568x320, 390x844, 1024x768; text 100 % and 200 %; both languages; light and dark.
- Release: `flutter build web --release` then `scripts/check_release_build.py --release frontend/build/web`
  passed; `main.dart.js` has none of `/__preview/`, "Tap yourself in the video", "ARTY lost track".
- Not run: a real phone, a real screen reader, Android or iOS builds.
