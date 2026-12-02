# Native authentication theme inspection

2026-12-02. Verified versioned assets after the final coordinated web and Keycloak deployment, asset release `entry-20261202-2`. Native form rendering and screenshots below were inspected on release 1; release 2 changes only the landing headline glyph fit, so those form checks were retained. This focused check used unauthenticated browser contexts and made no account/profile changes or model calls.

- Login and registration use the shared entry layout, product preview, self-hosted fonts and motion assets. The inherited polygon background and blue header border are absent; primary controls are teal.
- Both pages render native Keycloak fields, autocomplete attributes, password visibility and session scripts. Shared and native assets returned HTTP 200, with no browser JavaScript errors.
- Desktop 1440×900 and mobile 390×844 had no horizontal overflow. The mobile registration form comes before the preview and scrolls naturally. Screenshots were inspected and refreshed after the release 1 build; form rendering is unchanged in release 2.
- Login and registration request all five shared/theme CSS and JavaScript files with `?v=entry-20261202-2`. Every versioned URL returns HTTP 200 and matches current source bytes, including the final glyph fit, hover lifecycle and background contrast updates. The release query gives the assets fresh browser cache keys despite Keycloak's 30-day cache headers.
- The login submit and email field both measure 358px wide after removing PatternFly's extra submit margin. Native password visibility, authentication session and registration password policy scripts still load successfully.

Evidence: `auth-final-deployment.json` contains the release 2 asset verification and identifies the retained release 1 checks. `auth-{login,register}-{1440,390}.png` are release 1 screenshots. `auth-theme-inspection.json` preserves the initial native field and asset inspection before cache versioning. Actual account creation, invalid form submissions, sign-in and onboarding are covered separately by the coordinated end-to-end checks in `../entry-theme/`.
