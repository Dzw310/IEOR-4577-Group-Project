# Decorative symbol expansion

Focused Chromium checks on the actual local Docker application passed on 2026-12-02. The source pool contains 100 distinct codes.

| Capture | Ticker draws | Distinct tickers | Maximum occurrences |
| --- | ---: | ---: | ---: |
| [Desktop 1440×900](landing-desktop.png) | 182 | 100 | 2 |
| [Mobile 390×844](landing-mobile.png) | 76 | 76 | 1 |
| [Native login](native-login.png) | 158 | 100 | 2 |
| [Wide 1920×1080, browser seed42](landing-wide-seeded.png) | 262 | 100 | 3 |

Every complete100-symbol draw block and partial tail was unique. No equal ticker appeared within two rows and two columns of another. Dollar formatting/range remained $1,000–$999,999; labels stayed stable across successive frames. No writes, JavaScript exceptions or unexpected console errors occurred. Normal unauthenticated401 console messages were recorded separately.

Counts include the canvas's overscan cells; [observations.json](observations.json) also records visible-anchor counts. Measurements intercepted actual canvas drawing, not internal particle state. The wide capture used a browser-only random seed. The temporary runner remains under ignored `.local/qa/`; no permanent test or application code was added by QA.
