# Design tokens and their contrast

28 December 2026, round 3, polish. The tokens live in `app/frontend/tokens.css`
(the `:root` blocks moved there from `style.css`); this file records the
numbers behind them. Ratios are WCAG 2.x relative-luminance contrast, computed
from the hex values on the three surfaces each token can sit on: the page,
the card and the tile. Text needs 4.5:1; rings, bars, chart fills, segments
and the focus ring (non-text) need 3:1.

Surfaces: light page `#ECFEFF`, card `#FFFFFF`, tile `#E8F1F6`, nav and
sheet `#FFFFFF`, scrim `rgba(11,29,36,0.45)`; dark page `#0B1D24`, card
`#122A33`, tile `#183641`, nav and sheet `#0F252E`, scrim `rgba(0,0,0,0.55)`.

## Colour

| Token | Light | page / card / tile | Dark | page / card / tile | Needs | Use |
| --- | --- | --- | --- | --- | --- | --- |
| `--fg` | `#164E63` | 8.76 / 9.11 / 7.96 | `#E3F4F8` | 15.27 / 13.21 / 11.30 | 4.5 | Text |
| `--fg-2` | `#3B6E80` | 5.41 / 5.63 / 4.92 | `#A7C9D4` | 9.83 / 8.51 / 7.27 | 4.5 | Secondary text, captions, hints |
| `--primary-text` | `#0E7490` | 5.15 / 5.36 / **4.68** | `#5CD3EA` | 9.84 / 8.51 / 7.28 | 4.5 | Links, button text, active tab |
| `--calm-text` | `#047857` | 5.27 / 5.48 / 4.79 | `#5EEAB4` | 11.44 / 9.90 / 8.46 | 4.5 | Calm word, confirmed tick |
| `--fussy-text` | `#92400E` | 6.82 / 7.09 / 6.19 | `#FCD34D` | 11.98 / 10.37 / 8.87 | 4.5 | Fussy word, connecting |
| `--distressed-text` | `#B91C1C` | 6.22 / 6.47 / 5.65 | `#FCA5A5` | 9.10 / 7.88 / **6.73** | 4.5 | Distressed word, problem, delete |
| `--on-primary` on `--primary-fill` | `#FFFFFF` on `#0E7490` | 5.36 | `#06303B` on `#22B8D6` | 5.96 | 4.5 | Start button text |
| `--on-distressed` on the delete fill | `#FFFFFF` on `#B91C1C` | 6.47 | `#0B1D24` on `#F87171` | 6.25 | 4.5 | "Delete" in the confirm sheet |
| Switch knob on its track | `#FFFFFF` on `#3B6E80` / `#0E7490` | 5.63 / 5.36 | `#0B1D24` on `#A7C9D4` / `#22B8D6` | 9.83 / 7.32 | 3 | Off / on |
| `--primary` | `#0891B2` | 3.54 / 3.68 / 3.22 | `#22B8D6` | 7.32 / 6.33 / 5.41 | 3 | Rings, bars, dots |
| `--calm` | `#059669` | 3.62 / 3.77 / 3.29 | `#34D399` | 8.99 / 7.78 / 6.65 | 3 | Calm segment, ring |
| `--fussy` | `#B45309` | 4.83 / 5.02 / 4.39 | `#FBBF24` | 10.35 / 8.96 / 7.66 | 3 | Fussy segment, ring |
| `--distressed` | `#DC2626` | 4.64 / 4.83 / 4.22 | `#F87171` | 6.25 / 5.40 / 4.62 | 3 | Distressed segment, ring, pulse |
| `--ring` | `#0891B2` | 3.54 / 3.68 / 3.22 | `#67E8F9` | 11.92 / 10.31 / 8.82 | 3 | Focus outline, 3 px |
| `--chart-hungry` | `#0E7490` | 5.15 / 5.36 / 4.68 | `#22B8D6` | 7.32 / 6.33 / 5.41 | 3 | Solid, circle |
| `--chart-tired` | `#6D28D9` | 6.83 / 7.10 / 6.21 | `#C4B5FD` | 9.36 / 8.10 / 6.92 | 3 | Diagonal stripes, triangle |
| `--chart-discomfort` | `#B45309` | 4.83 / 5.02 / 4.39 | `#FBBF24` | 10.35 / 8.96 / 7.66 | 3 | Dots, rect |
| `--chart-pain` | `#BE123C` | 6.04 / 6.29 / 5.49 | `#FB7185` | 6.42 / 5.55 / 4.75 | 3 | Crosshatch, rectRot |
| `--chart-burping` | `#475569` | 7.28 / 7.58 / 6.62 | `#CBD5E1` | 11.64 / 10.07 / 8.61 | 3 | Horizontal lines, cross |
| `--chart-lonely` | `#166534` | 6.85 / 7.13 / 6.23 | `#4ADE80` | 9.92 / 8.58 / 7.34 | 3 | Vertical lines, star |
| `--border` | `#A5F3FC` | 1.20 on the page | `#1F4A58` | 1.79 on the page | none | Borders (decorative) |
| `--line` | `#CDEFF6` | | `#1A3D49` | | none | Gridlines, dividers |

Lowest text pair, light: `--primary-text` on the tile, **4.68:1**. Lowest
text pair, dark: `--distressed-text` on the tile, **6.73:1**. Lowest
non-text pair, light: `--primary` and `--ring` on the tile, 3.22:1; dark:
`--distressed` on the tile, 4.62:1. Every pair is above its threshold.

Adjacent chart hues are close in luminance (light: 1.33, 1.41, 1.25, 1.21,
1.06 between neighbours), so each reason also carries a canvas pattern and a
point shape; colour is never the only cue.

Aliases kept for older rules: `--accent`, `--accent-text` (calm), `--amber`,
`--amber-text` (fussy), `--red`, `--red-text` (distressed), `--shadow`
(elevation 1).

## Type

| Token | Value | Use |
| --- | --- | --- |
| `--font` | Atkinson Hyperlegible, self-hosted, 400 and 700 | Everything |
| `--text-display` | 2.5 rem, 700, line height 1.2 | Ring verdict, hero name |
| `--text-number` | 2 rem, 700, tabular numerals | Big numbers (intensity, tiles, learning count) |
| `--text-h1` | 1.5 rem, 700 | Page title, baby name field |
| `--text-h2` | 1.125 rem, 700 | Card titles |
| `--text-body` | 1 rem, line height 1.5 | Body |
| `--text-caption` | 1 rem in `--fg-2` | Hints, captions |

Nothing under 1 rem (16 px).

## Spacing, radius, elevation

| Token | Value |
| --- | --- |
| `--space-1` to `--space-6` | 4, 8, 12, 16, 24, 32 px |
| `--card-pad` | 16 px |
| `--gap` | 12 px on phones, 16 on laptops |
| `--tabbar-h` | 56 px plus `env(safe-area-inset-bottom)` |
| `--radius-sm` | 8 px: inputs, small buttons |
| `--radius-tile` | 12 px: tiles |
| `--radius` | 16 px: cards |
| `--radius-sheet` | 24 px: sheet top corners |
| `--radius-pill` | 999 px |
| `--shadow-1` | `0 1px 2px rgba(22,78,99,.08)`: cards |
| `--shadow-2` | `0 -8px 24px rgba(22,78,99,.18)`: sheets |
| `--shadow-3` | `0 -1px 0 var(--border)`: tab bar and dock |

Dark mode has no shadows (`none`); borders carry the edges.

## Focus

`--focus: 3px solid var(--ring)` with `--focus-offset: 2px`, applied by
`:focus-visible` on buttons, inputs, links, summaries, tabs and the drawn
switch track.

## Motion

Mirrored in `motion.js` (`window.motion.D`): values 400 ms `power2.out`,
counters, markers and bars 350 ms; tab out 120 ms, in 200 ms with an 8 px
rise, icon scale 1 to 1.12 to 1 over 200 ms; sheet in 320 ms `power3.out`,
scrim 200 ms, out 220 ms `power2.in`; chart first draw 400 ms `easeOutQuart`,
updates 250 ms; pulse 1.4 s; press 150 ms to 0.97 and back; tick 200 ms;
rows 40 ms apart, 12 at most. All 0 under `prefers-reduced-motion`.

## Measured on the page

28 December 2026, Playwright against the merged skeleton, Baby and Settings
tabs at 390 × 844 and 1280 × 800, light and dark, reduced motion on and off
(16 runs). Every visible text node in each panel was checked against the
first opaque background behind it: no pair under 4.5:1, nothing under 16 px,
no target under 44 × 44 px, no horizontal overflow. Lowest measured text
pair, light: the active tab on the sidebar tile, 4.68:1 (`#0E7490` on
`#E8F1F6`); dark: the same, 7.28:1 (`#5CD3EA` on `#183641`). "Delete" in the
confirm sheet: 6.47:1 light, 6.25:1 dark. `window.motion.reduced` is true
under `prefers-reduced-motion`, the press tween is not created and the
learning arc jumps to its value. Screenshots: `docs/screenshots/r3-baby-phone-dark.png`
and `docs/screenshots/r3-settings-laptop-light.png`.
