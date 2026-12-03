# Unified entry and authentication verification

Verified on 2026-12-02 against the real local Docker stack at **http://localhost:8080**, using headless Chromium. The final shared assets passed **130 browser assertions** across landing, authenticated refresh and reduced/touch phases. An earlier native-flow pass covered **80 assertions**, including real isolated-account registration. No browser JavaScript errors or model-start/transcription requests were observed.

## Observed behavior

| Check | Result |
| --- | --- |
| Initial headline scramble | 4,989 ms observed; calls to action remain available |
| Hover scramble | Restores within 895 ms after leave; repeated entry, blur and visibility restoration clear stale hover |
| Financial ASCII | Tickers plus formatted dollar amounts in $1,000–$999,999; no standalone dollar or numeric glyphs |
| Particle interaction | 25.69 px measured horizontal repulsion; returned within 2.91 px of its earlier drifting position |
| Buttons | All 205 rendered control instances in the final inventory use the shared motion engine; all six families exercised |
| Reduced motion | Immediately readable heading, static financial canvas, no perimeter animation or magnetic translation |
| Touch pointer | Magnetic motion suppressed for both entry calls to action |
| Authentication | Native invalid-login feedback, password reveal/hide and registration mismatch rejection; actual registration and later credential login succeed |
| Questionnaire | Required-answer gate, all four sections, numeric/boolean/single/multi choices, exact persisted answers and Settings access succeed |
| Layout | Landing, login, registration and questionnaire have no page-width overflow at 1440×900, 1280×720, 390×844, 320×740 and 720×450 CSS pixels |

The button inventory includes primary and secondary actions, icon/password-reveal buttons, choices, tab/navigation controls, other action controls and native authentication links. Hover translation, press response, return to rest and keyboard focus were measured on representatives of every family. Disabled controls remained stable. Both entry calls to action show the same perimeter animation.

## Visual evidence

| Surface | Desktop | Mobile |
| --- | --- | --- |
| Landing | [1440×900](landing-1440x900.png) · [1280×720](landing-1280x720.png) | [390×844](landing-390x844.png) |
| Login | [1440×900](login-1440x900.png) | [390×844](login-390x844.png) |
| Registration | [1440×900](register-1440x900.png) | [390×844](register-390x844.png) |
| Questionnaire | [1440×900](onboarding-1440x900.png) · [1280×720](onboarding-1280x720.png) | [390×844](onboarding-390x844.png) |
| Settings | [Preferences](settings-preferences.png) | — |

Screenshots use the stock-oriented public preview, teal theme and financial amounts. The [final intro capture](landing-intro-scramble.png) was visually inspected after the glyph-fit correction; scrambled characters are complete rather than clipped into their narrow final-letter cells. The public preview has no Demo badge or live-data claim. Native errors and required-field feedback remain functional.

## Evidence boundaries

The last release-2 change only fits scrambled glyphs into their existing character cells. The 35-check landing phase and landing screenshots were rerun afterward. The 76-check auth/questionnaire refresh and 19-check reduced/touch phases remain from release-1; their controls, layout and data behavior did not change. This report contains the latest result for each phase, not a claim that every phase was repeated after every cosmetic edit.

- [Combined observations and control inventory](observations.json) preserve the separate [initial native-flow](observations-auth-initial.json), [final landing](observations-landing.json), [final auth/questionnaire refresh](observations-refresh.json) and [reduced/touch](observations-reduced.json) evidence.
- Native registration, mismatch rejection and password toggles were exercised on the first unified-theme build. The final build changed shared presentation and hover cleanup; credential login, all questionnaire sections, control behavior and all viewport captures were checked again afterward.
- One isolated QA identity was created. The final refresh temporarily reopened only that identity's questionnaire through the versioned API, then restored its exact choices. Existing/demo users, portfolios, preferences and layouts were not changed. Credentials and cookie state remain only in ignored `.local/qa/` files with private permissions.
- Headless Chromium reports all tabs visible even after tab switching/minimization. The hidden/restore and window-blur checks therefore use explicit synthetic browser signals against the real listeners. Canvas draw counts stopped and resumed correctly; this is not claimed as a native operating-system background-tab test.
- The 720×450 layout test represents the CSS viewport available to a 1440×900 browser at 200% zoom. It verifies responsive reflow, not the operating system's zoom control.
- Every rendered control in the tested surfaces was inventoried. Representative interaction checks cover all six families; they do not claim exhaustive coverage of every possible later dashboard state.

## Reproduce

From the repository root, with the local stack already running:

```bash
uv run --no-project --with playwright python apps/web/tests/entry_theme_browser.py --phase landing
uv run --no-project --with playwright python apps/web/tests/entry_theme_browser.py --phase reduced
uv run --no-project --with playwright python apps/web/tests/entry_theme_browser.py --phase refresh
```

`refresh` requires the private isolated QA identity produced by the `auth` or `all` phase. `auth` / `all` create an isolated identity through the actual registration form. The test contexts block model-start and transcription requests and fail if either is attempted.
