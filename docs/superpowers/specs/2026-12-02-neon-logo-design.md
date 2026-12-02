# Neon dollar / split-lightning logo

The user requests a new brand mark based on their sketch, not a literal tracing:
a central dollar symbol, a detached upper-left lightning fragment and a detached
lower-right fragment. Use the existing teal financial palette and the neon heat
map treatment in https://reactbits.dev/animations/neon-logo. Only the central
dollar rotates on hover. This is an authorized implementation request.

Use a balanced 64×64 vector mark, 44px header host (38px mobile) and24px preview
host. Keep the Risk Desk wordmark. Two diagonal angular fragments stay fixed;
the dollar makes one smooth360-degree turn on hover/re-entry. Use a bright rim,
teal/blue inner bands and dark core with a pointer-local heat response, adapting
the official native WebGL2 approach. Retain full upstreamlicense attribution.
A static SVG remains legible without WebGL and under reducedmotion. No new
runtime packages, account changes or model requests are needed.

The simpler alternative of a plain SVG drop shadow would not carry the requested
heat-map treatment. A full generic Reactcomponent on the authentication pages
would add unnecessary runtime coupling. A fixed-geometry shared DOM renderer
fits both React and native Keycloak, with independent bolt/dollar fields.

Update the public entry, initialquestionnaire, authenticatedworkspace, product
preview, native login/registration and favicon together. Existing2-second title
scramble, fluorescent ASCIIfield and buttonbehavior are unchanged. All user-facing
text stays English. Check desktop/mobile composition, brand-sized legibility,
central-onlyrotation, rapidre-entry, reduced/touch and WebGLfailure fallback.
