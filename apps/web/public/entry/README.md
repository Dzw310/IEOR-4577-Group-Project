# Shared Risk Desk entry assets

These are the canonical theme assets for the React app and the native Keycloak
login/registration pages. `main.tsx` imports the CSS after workspace styles;
`index.html` loads the shared framework-independent scripts. The Keycloak Dockerfile
copies this directory unchanged into the theme's resources.

- `motion.js` initializes semantic controls, financial canvas fields, headline
  scrambles, and spotlight surfaces. It cleans up detached hosts, honors reduced
  motion and coarse input, and pauses animation while the document is hidden.
  Financial fields use 100 decorative symbols (85 stocks, 12 ETFs and 3 crypto
  symbols), shuffled without replacement per round. A two-row/two-column
  neighborhood excludes duplicate symbols; blocked leftovers stay in the deck
  while an amount fills the cell. The symbol pool does not define supported assets.
- `motion.css` defines shared tokens, locally hosted fonts, magnetic/press/focus
  feedback, and perimeter beams. Independent translate/scale preserve the
  workspace's drag transforms.
- `logo.js` adapts the React Bits Neon Logo heat-map renderer to the fixed
  dollar/split-lightning geometry as one true 3D relief: every stroke, including
  both lightning fragments, is extruded into a single height field, raymarched
  and lit, so the hover turn spins the whole mark in place about its vertical
  center axis with the original pointer glow. `logo.css` sizes the shared host
  and preserves a legible SVG fallback; `logo.svg` is the standalone vector
  artwork. See `licenses/react-bits.txt` for the upstream notice.
- `layout.css` owns the entry, authentication, onboarding, and preview layout.
- `preview.js` renders a public product illustration. It makes no requests and
  reads no account data. Its allocation numbers are illustrative composition,
  not current quotes or personalized advice; no live status or return is claimed.

Keycloak caches theme resources for 30 days. Bump the release query token in
`infra/keycloak/theme/riskdesk/login/theme.properties` whenever these assets or
the native theme CSS change, then rebuild both web and Keycloak images.

The five Latin WOFF2 font files are copied from the existing locked
`@fontsource/space-grotesk` and `@fontsource/ibm-plex-mono` 5.3 packages. Their
original licenses are included in `fonts/`. Update those copies and licenses
alongside any font package upgrade; no remote font service is used.

Entry hooks:

- `[data-neon-logo]` on the shared brand-mark host.
- `[data-finance-field]` on a decorative canvas.
- `[data-scramble-group]` around title spans with `[data-scramble-text]`.
- `[data-portfolio-preview]` on the preview host.
- `.rd-surface[data-spotlight]` and `.rd-beam` on highlighted panels.
- All buttons, submit inputs, `.button` anchors, and native auth navigation links
  receive shared motion. `[data-magnetic]` opts another action link in.
