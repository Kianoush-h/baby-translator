# Usability audit

28 December 2026, improvement round, usability reviewer. The page was measured
live at 390 x 844 (phone) and 1280 x 800 (laptop) with the server on the
heuristic detector; contrast ratios are computed from the CSS variables.

The person using this page is often a parent holding a crying baby at night,
one-handed, on a phone held at arm's length. The honest value of the app is
cry detection, stress and mood, history and context; the reason guess is weak
until the personal model has learnt, and the screen must say so.

## Findings

| # | Area | Before | Issue | After |
| --- | --- | --- | --- | --- |
| 1 | One-handed | Start and Stop at the top of the page; on a phone the thumb cannot reach them while the cards are read | [#11](../../issues/11) | |
| 2 | One-handed | Four cards in one column; Stress is 620 px down the page | #11 | |
| 3 | One-handed | Number inputs 72 x 40 px, checkboxes 20 x 20 px, under 44 px | #11 | |
| 4 | Night | Muted text #6b7280 on #f6f3ee is 4.37:1 (subtitle, status, legend, footer) | [#12](../../issues/12) | |
| 5 | Night | Hints 13.6 px (0.85 rem) | #12 | |
| 6 | Night | No dark mode; a white page in a dark room | #12 | |
| 7 | Night | Focus ring #93c5fd on #f6f3ee is 1.63:1; disabled Stop at opacity 0.45 | #12 | |
| 8 | Night | Chart colours hard-coded in app.js, cannot follow a theme | #12 | |
| 9 | States | "Listening at 16000 Hz", "Connection closed.", "Microphone access was refused." with no next step; nothing for model loading, a quiet room, or a page without microphone access (plain http on a LAN address) | [#13](../../issues/13) | |
| 10 | States | Crying card says "Confidence 0%" in a quiet room | #13 | |
| 11 | Honesty | Card headed "Need" with a bare word ("Hungry"); confidence on a separate line; learning progress on a third | #13 | |
| 12 | Honesty | Subtitle "tells you what the cry probably means" leads with the weakest output | #13 | |
| 13 | Screen reader | aria-live on the whole cards grid: four cards announced once a second | [#14](../../issues/14) | |
| 14 | Screen reader | Inputs tied to labels only by wrapping; feedback buttons have no group name | #14 | |
| 15 | Motion | Only the stress bar respects prefers-reduced-motion | #14 | |
| 16 | First run | Nothing above Start says what the app does and does not do, or that audio is not stored (footer only, below the fold) | #14 | |

## Measurements before

| Viewport | Horizontal overflow | Text under 14 px | Targets under 44 px |
| --- | --- | --- | --- |
| 390 x 844 | none | 6 hints at 13.6 px | 4 inputs (40 px), 2 checkboxes (20 px) |
| 1280 x 800 | none | same | same |

| Pair | Ratio |
| --- | --- |
| muted #6b7280 on page #f6f3ee | 4.37 |
| muted #6b7280 on card #ffffff | 4.83 |
| ink #1f2430 on page | 14.02 |
| white on accent #2f6f6d | 5.81 |
| cry #c2410c on card | 5.18 |
| stress #7c3aed on card | 5.70 |
| focus #93c5fd on page | 1.63 |
