# Unified entry and authentication design

Approved in the design discussion and subsequent annotations; execution explicitly authorized on 2026-12-02.

Use a roughly 40/60 desktop split: brand/headline/actions or authentication form on the left, portfolio preview on the right. Use the same near-black/teal palette, Space Grotesk / IBM Plex Mono, logo, surface borders, lighting and controls across landing, Keycloak login/registration and initial investment questionnaire. The preview has no Demo badge, fake live status or simulated agent execution. It is a public illustrative product composition, not an account read.

Finance ASCII mixes stock/crypto symbols with stable randomly generated dollar amounts from $1,000 through $999,999 inclusive, formatted with thousands separators. No isolated dollar glyphs or single numeric glyphs. Float slowly, repel from the pointer with spring return, pause hidden pages and use a static reduced-motion rendering.

Initial headline scrambling lasts 2,000 ms (revised from 5,000 ms at the user's request) with readable final text at completion. Afterwards, hovering the headline scrambles it again while hovered; leaving restores all text within 1,000 ms. Repeated pointer changes retarget one animation. Calls to action remain immediately usable. Accessible text and reduced-motion output stay readable.

Sign in and Create account explicitly use the same magnetic, hover, press, focus and disabled rules as other buttons. Audit all button families: primary/secondary, icons, segmented navigation, choices, dialogs, password reveal, login/register submit and form navigation. Motion is bounded, excludes disabled controls, and is suppressed for coarse pointers/reduced motion. Add spotlight and perimeter beams to major preview/form surfaces.

English-only UI; short labels and functional errors only. Help stays behind ?. Keep native Keycloak submission, validation, password managers, OIDC/PKCE and existing API/profile behavior. On small screens show the action/form first, preview below; allow natural vertical scrolling and no page-width overflow.

Chosen approach: shared public style/effect/preview assets consumed by React and copied into the Keycloak theme image. This prevents the old independently maintained palettes and effects from drifting. The alternative centered form with large ambient artwork was considered; the user selected the split product-preview layout.

Acceptance: rendered landing/login/register/questionnaire at 1440x900, 1280x720, 390x844 and narrow/zoom checks; actual sign-in and new isolated-account registration/onboarding; invalid-form feedback; five-second/hover timing; dollar range/format; button family hover/reset/press/focus/disabled and reduced motion; no model requests or changes to existing accounts.

## Approved visibility refinement

2026-12-02: User requested brighter fluorescent green/blue and slightly denser
financial ASCII. Implemented neon green/cyan, a lighter overlay and112×44px
spacing. Interactions, amount range and foreground composition remain unchanged.
Evidence is in `reports/entry-neon-refinement/`.
