# Neon logo verification

Verified on **2026-12-05** against the real local Docker application at **http://localhost:8080**. All **69 focused browser checks passed**, with no JavaScript exceptions and no attempted API writes or model calls.

Rendering reference: [React Bits NeonLogo source](https://github.com/DavidHDev/react-bits/tree/main/src/content/Animations/NeonLogo). The product uses its own split-lightning and dollar geometry with the adapted neon renderer.

The mark is one sphere-traced 3D solid, so this pass measures what the renderer actually does: it reads the real `uAngle` and `uHand` uniforms and samples the rendered framebuffer through `readPixels`, instead of inferring motion from CSS or page screenshots.

## Results

| Behavior | Observed result |
| --- | --- |
| Shared identity | Identical bolt and dollar paths across landing, login, registration and their mobile layouts |
| Fallback fidelity | Vector stroke widths equal the tube radii served in `logo.js` (parsed at runtime: bolts 4.80, dollar 3.60) |
| In-place turn | The real WebGL `uAngle` reached 6.2831 radians and returned to exactly 0; the ink bounding-box centre stayed within 2.2% of the host centre throughout |
| No clipping | Ink bounds remained inside the host box at every sampled angle (widest frame 12.3%–87.5% of width) |
| No fade | Edge-on angles project less area legitimately, so brightness is judged relatively: minimum coverage 5.2% and per-pixel brightness never below 0.815 of its peak (peak 1.099) |
| Settle | The final painted frame returns to a face-on mark at 12.7% ink coverage, matching the revolution's peak |
| Pointer light | `uHand.z` ramps to 1 on hover and decays back to 0 on leave; framebuffer energy rises from 0.1341 at rest to 0.1407 under the halo |
| Re-entry | A second pointer entry during an active turn neither restarted nor stacked a revolution; the sampled final orientation stayed at 0 |
| Retina | The 44 CSS-pixel desktop mark rendered into an 88-pixel canvas backing at device scale 2; mobile 38/28px marks likewise |
| Reduced motion | Static, visible vector logo; hover rotation suppressed with zero angle samples |
| Touch pointer | Emulated coarse pointer (`pointer: coarse`, `hover: none`) suppresses the turn; the mark stays visible and fits the mobile layout |
| WebGL unavailable | Visible SVG with the same geometry and stroke widths |
| Context loss | Actual `WEBGL_lose_context` immediately exposed the vector fallback |
| Layout | No page-width overflow or non-English characters in the tested 1440×900 and 390×844 CSS viewports |
| Hygiene | No JavaScript errors; every non-GET `/api/**` request would have been blocked, and none was attempted |

The animation is configured for a 900 ms turn. This focused harness measured its angular progression and settled state rather than claiming an exact millisecond duration measurement. Raw details are in [observations.json](observations.json).

## Visual evidence

| View | Evidence |
| --- | --- |
| WebGL inspection | [Enlarged rest](logo-webgl-enlarged-rest.png) · [Mid-turn](logo-webgl-enlarged-turn.png) · [Hover](logo-webgl-enlarged-hover.png) |
| Vector fallback inspection | [Enlarged rest](logo-svg-fallback-enlarged-rest.png) · [Mid-turn](logo-svg-fallback-enlarged-turn.png) · [Hover](logo-svg-fallback-enlarged-hover.png) |
| Landing | [Desktop](landing-desktop.png) · [Mobile](landing-mobile.png) |
| Login | [Desktop](login-desktop.png) · [Mobile](login-mobile.png) |
| Registration | [Desktop](register-desktop.png) · [Mobile](register-mobile.png) |
| Accessibility/fallback | [Reduced motion](landing-reduced.png) · [Touch](landing-touch.png) · [No WebGL](landing-no-webgl.png) |

The enlarged captures and the normal page captures were visually inspected: both lightning fragments and the dollar read as thick glass tubes, the teal contour and bright core stay distinct, and nothing clips at the host edge. Enlarged captures temporarily set the existing logo host to 220–240 CSS pixels only inside the isolated test browser; production sizing is unchanged. Public screenshots use a device scale of 2, so their PNG dimensions are twice their CSS viewport dimensions.

## Boundaries and reproduction

The browser used Chromium WebGL 2 through **SwiftShader**. This validates the actual shader pipeline through a software GPU backend; hardware drivers, Safari and Firefox were not tested. Forced WebGL unavailability uses an isolated `getContext` interception, while context loss was separately exercised using the real WebGL extension.

This pass inspected public and authentication pages only. The authenticated workspace surface is skipped and recorded in `observations.json` when the ignored `.local/qa/` fixtures are absent; no account was created, no profile or holding was modified, and no model run was initiated. Captures of that retired dollar-only design were removed from this directory because they documented a renderer that no longer exists.

```bash
docker compose --env-file .env.local build web keycloak
docker compose --env-file .env.local up -d web keycloak
uv run --no-project --with playwright python apps/web/tests/neon_logo_browser.py
```

Both images must be rebuilt: `apps/web/Dockerfile` and `infra/keycloak/Dockerfile` copy `apps/web/public/entry` into the image at build time, and the Keycloak theme caches shared assets for 30 days behind a release token in `theme.properties`. The harness reuses private QA session/credentials under ignored `.local/qa/` when present and blocks all browser API mutations. Those private files are not included in the evidence artifacts.
