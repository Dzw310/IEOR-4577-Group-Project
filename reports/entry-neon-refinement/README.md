# Financial ASCII visibility refinement

2026-12-02, theme release `entry-20261202-3`.

Changed shared field color to neon green/cyan RGB(80,255,201), increased glyph
opacity, removed canvas-wide dimming and softened the left overlay. Grid spacing
changed from128×52 to112×44 CSS pixels, about35% higher nominal spatial density.
At1440×900 the actual field contains308 particles versus247 previously.

The web/Keycloak Docker builds passed and both containers were updated without
changing volumes or backend settings. Inspected desktop/mobile landing and
native login screenshots; no horizontal overflow or JavaScript errors. Reduced
motion remains static and existing button initialization is intact. Interaction,
authentication and questionnaire behavior are unchanged; the previous broader
checks are documented in `../entry-theme/README.md`. No model calls were made.

Evidence: `observations.json`, `evidence.json`, and the four PNG captures.
