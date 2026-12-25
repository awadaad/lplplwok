# Mixed-source model contact-sheet geometry

Previously `editor_ai.grid_jpeg` resized every source image to the first tile's width and height, stretching portrait, landscape or square subjects when footage had mixed display aspect. This affects model observations, not the final render. A circle can appear three times wider or taller, distorting visible bodies, geometry or object states.

The correction fits the **whole** image into the existing tile, centered on neutral dark padding. No crop, no change to cell count, grid dimensions, JPEG quality, numbering, order, or empty trailing cells. All tiles with the first source's exact aspect use the legacy resize and preserve the original JPEG bytes for same-aspect batches. The padding can reduce mixed-aspect subject resolution; no claim that every reference becomes adequately observable. Uncertain perception must still abstain. Actual individually submitted factual observation images have their own separate byte hashes and are not interchangeable with contact sheets.

## Actual decoded visual-only paired controls

Authored 160×90 landscape, 90×160 portrait and 120×120 square frames contain centered circles and separately colored edge markers. Encode real production JPEG before/after, decode and measure circle bounding-box width/height (ideal 1). Same input pixels, order, tile width 320, output raster and quality:

| First tile | Grid (W×H) | Other tile 1 old→new | Other tile 2 old→new |
|---|---:|---:|---:|
| Landscape | 960×180 | 3.1800 → 1.0204 | 1.7802 → 1.0000 |
| Portrait | 960×568 | 0.3169 → 1.0000 | 0.5625 → 1.0000 |
| Square | 960×320 | 1.7667 → 1.0000 | 0.5660 → 1.0000 |

Both colored opposite-edge markers survive in all nine decoded tiles; the same-aspect first-cell interior is pixel identical. JPEG chroma reconstruction may bleed at adjoining changed edges (maximum channel difference 7 confined to the final eight interior-edge columns in these controls); empty trailing cell is zero beyond 16px boundary margin. Same-aspect multi-resolution, annotated/unannotated and partial-row controls have exact identical JPEG bytes (6 cases). Mixed annotation mask overlap with original label >97%.

`tests/test_grid_aspect.py`: 3 test methods / 3 aspect-order paired controls, six byte controls, mixed-label and empty-cell control. No media or model download, audio generation/playback, model inference, owner PC or human-preference claim. Raster area remains exact; model token usage is unmeasured, not guaranteed by pixel area. No effects, timing, ranking or source selection logic changed.
