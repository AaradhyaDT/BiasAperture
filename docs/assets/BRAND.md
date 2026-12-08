# BiasAperture brand notes

## Mark: offset iris
A six-blade aperture whose opening sits off-centre. The dot marks the true
centre. Bias is the drift of the opening away from it, and BiasAperture
measures that gap. Tagline: **Measure the gap.**

| File | Use |
| --- | --- |
| `logo_emblem.svg` / `.png` | Full mark, light backgrounds |
| `logo_emblem_dark.svg` / `.png` | Full mark, dark backgrounds |
| `logo_favicon.svg` / `logo_favicon_dark.svg` | 32 px and below: wider blade gaps, larger dot |

The SVGs use real cut-out gaps between blades, so they stay correct on
transparent or photographic backgrounds. Across both light/Paper and dark/Night
grounds, the mark sits inside a padded `#0f172a` (Night) rounded-square lens
tile (`rx="22"`, blades at `0.76x`, `0.78x` on favicon) with `#e2e8f0` (Mist)
blades and `#38bdf8` (Sky) center dot; on dark/Night grounds, the tile carries
a subtle `#334155` rim so its silhouette stays identical across themes. Do not
recolour the dot to match the blades: it is the only accent in the mark.

## Colour
| Role | Light | Dark |
| --- | --- | --- |
| Housing | `#0f172a` (Night squircle, `rx="22"`) | `#0f172a` (Night squircle, `rx="22"`, `#334155` rim) |
| Blades | `#e2e8f0` (Mist) | `#e2e8f0` (Mist) |
| Dot | `#38bdf8` (Sky) | `#38bdf8` (Sky) |
| Ground | `#f8fafc` (Paper) | `#0f172a` (Night) |
| Wordmark / text | `#0c234d` (Ink) | `#e2e8f0` (Mist) |

## Type
- Wordmark and headings: Space Grotesk. "Bias" in regular weight, "Aperture" in semibold, written as one word.
- Body, reports and UI: Inter.

## Clear space and size
- Keep clear space of at least half the mark's width on every side.
- Below 32 px always use the favicon cut. Do not scale the full mark down.

## Brand board
[`brand_board.html`](brand_board.html) is the full board the mark was designed on: hero lockup, the lens / drift / reference story, lockups, size test, colour, type and in-use mocks. It is a standalone page. Fonts load from Google Fonts when online and fall back to system fonts offline.
