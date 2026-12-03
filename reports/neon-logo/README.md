# Neon logo verification

Verified on **2026-12-02** against the real local Docker application at **http://localhost:8080**. All **68 focused browser checks passed**, with no JavaScript exceptions and no attempted API writes or model calls.

Rendering reference: [React Bits NeonLogo source](https://github.com/DavidHDev/react-bits/tree/main/src/content/Animations/NeonLogo). The product uses its own split-lightning and dollar geometry with the adapted neon renderer.

## Results

| Behavior | Observed result |
| --- | --- |
| Shared identity | Identical two lightning paths and two dollar paths across landing, login, registration, existing QA workspace and their mobile layouts |
| Dollar-only rotation | The dollar reached 359.999° and returned to its starting orientation; the actual WebGL `uDollarAngle` reached 6.283166 radians |
| Fixed lightning | Both bolt paths retained the same actual SVG CTM throughout hover and re-entry; the renderer applies its rotation uniform only to the dollar field |
| Re-entry | A second pointer entry during the active turn did not restart or stack another turn; the sampled final orientation remained stable |
| Retina | The 44 CSS-pixel desktop mark rendered into an 88-pixel canvas backing at device scale 2 |
| Reduced motion | Static, visible vector logo; dollar hover rotation suppressed |
| Touch pointer | Dollar hover rotation suppressed; logo remains visible and fits the mobile layout |
| WebGL unavailable | Visible SVG with the same geometry and working dollar-only hover rotation |
| Context loss | Actual `WEBGL_lose_context` immediately exposed the vector fallback |
| Layout | No page-width overflow or Chinese characters in the tested 1440×900 and 390×844 CSS viewports |
| State | Existing QA profile version and answers remained exactly unchanged |

The animation is configured for a 900 ms turn. This focused harness measured its angular progression and settled state, rather than claiming an exact millisecond duration measurement. Raw details and control matrices are in [observations.json](observations.json).

## Visual evidence

| View | Evidence |
| --- | --- |
| WebGL inspection | [Enlarged rest](logo-webgl-enlarged-rest.png) · [Enlarged hover](logo-webgl-enlarged-hover.png) |
| Vector fallback inspection | [Enlarged rest](logo-svg-fallback-enlarged-rest.png) · [Enlarged hover](logo-svg-fallback-enlarged-hover.png) |
| Landing | [Desktop](landing-desktop.png) · [Mobile](landing-mobile.png) |
| Login | [Desktop](login-desktop.png) · [Mobile](login-mobile.png) |
| Registration | [Desktop](register-desktop.png) · [Mobile](register-mobile.png) |
| Workspace | [Desktop](workspace-desktop.png) · [Mobile](workspace-mobile.png) |
| Accessibility/fallback | [Reduced motion](landing-reduced.png) · [Touch](landing-touch.png) · [No WebGL](landing-no-webgl.png) |

Both enlarged WebGL captures and the normal page captures were visually inspected. The split bolts remain intact, the dollar moves independently, and the teal contour and dark core remain visible. Enlarged captures temporarily set the existing logo host to 220 CSS pixels only inside the isolated test browser; normal production sizing is unchanged. Public screenshots use a device scale of 2, so their PNG dimensions are twice their CSS viewport dimensions.

## Boundaries and reproduction

The browser used Chromium WebGL 2 through **SwiftShader**. This validates the actual shader pipeline through a software GPU backend; hardware drivers, Safari and Firefox were not tested. Forced WebGL unavailability uses an isolated `getContext` interception, while context loss was separately exercised using the real WebGL extension.

This pass inspected existing public/authentication pages and an existing isolated QA workspace. It did not create accounts, edit profiles, modify holdings/layouts or initiate model runs. The previously adjusted **2-second intro** and financial ASCII behavior were outside this narrow change and were not broadly revalidated.

```bash
uv run --no-project --with playwright python apps/web/tests/neon_logo_browser.py
```

The harness reuses private QA session/credentials under ignored `.local/qa/` and blocks all browser API mutations. These private files are not included in the evidence artifacts.
