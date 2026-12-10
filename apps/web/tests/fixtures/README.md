`hopper.png` is the Pillow project's public PNG test image, downloaded on 2026-12-02 from:

https://raw.githubusercontent.com/python-pillow/Pillow/main/Tests/images/hopper.png

The upstream repository's license is at https://github.com/python-pillow/Pillow/blob/main/LICENSE.

The browser fixture intercepts requests to this exact public URL and serves the local PNG. This makes the frontend reference-shape test deterministic; it does not claim a provider fetched the remote URL. Owned-image fixtures also serve PNG bytes. The production application never uses this file.

`risk-card.png` is the risk-contribution chart card captured from the running workbench during the 2026-12-07 independent-chart-cards validation (its displayed values were checked against runtime evidence at that time). It is the upload fixture for the live image-analysis case, which asserts the chart's displayed risk-contribution numbers. The production application never uses this file.
