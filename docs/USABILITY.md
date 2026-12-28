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
| 1 | One-handed | Start and Stop at the top of the page; on a phone the thumb cannot reach them while the cards are read | [#11](../../issues/11) | Fixed bottom bar under 700 px with Start, Stop and the status line; Start is 52 px tall at y 780 of 844. In flow on wide screens |
| 2 | One-handed | Four cards in one column; Stress is 620 px down the page | #11 | Two columns on phones, four on wide screens; order Crying, Stress, Mood, Best guess |
| 3 | One-handed | Number inputs 72 x 40 px, checkboxes 20 x 20 px, under 44 px | #11 | Inputs 84 x 44 px; checkboxes 24 px inside a 44 px label row that is the tap target |
| 4 | Night | Muted text #6b7280 on #f6f3ee is 4.37:1 (subtitle, status, legend, footer) | [#12](../../issues/12) | Muted #5d6572: 5.31:1 on the page, 5.88:1 on cards |
| 5 | Night | Hints 13.6 px (0.85 rem) | #12 | Hints, legend and footer 0.9 rem (14.4 px); nothing under 14 px |
| 6 | Night | No dark mode; a white page in a dark room | #12 | Warm dark palette behind prefers-color-scheme: dark; every text pair 6.7:1 or better |
| 7 | Night | Focus ring #93c5fd on #f6f3ee is 1.63:1; disabled Stop at opacity 0.45 | #12 | Focus ring in the accent colour (5.25:1 light) and amber (10.75:1 dark); disabled buttons use the muted colour, no opacity |
| 8 | Night | Chart colours hard-coded in app.js, cannot follow a theme | #12 | drawChart reads --cry, --stress and --line from the theme |
| 9 | States | "Listening at 16000 Hz", "Connection closed.", "Microphone access was refused." with no next step; nothing for model loading, a quiet room, or a page without microphone access (plain http on a LAN address) | [#13](../../issues/13) | Plain sentences with a next step for off, asking, connecting, loading the model, listening, refused, no secure page, server unreachable, connection lost (table below) |
| 10 | States | Crying card says "Confidence 0%" in a quiet room | #13 | "Quiet, nothing to judge" under -50 dBFS, "Sound, but not a cry (12%)" otherwise, "82% likely a cry" when crying |
| 11 | Honesty | Card headed "Need" with a bare word ("Hungry"); confidence on a separate line; learning progress on a third | #13 | Card headed "Best guess"; value, "62% sure, from the sound and what you entered", what was entered, and "Still learning your baby: 3 of 10 confirmations" in one card |
| 12 | Honesty | Subtitle "tells you what the cry probably means" leads with the weakest output | #13 | Subtitle "Live cry detection, stress and mood from the microphone" |
| 13 | Screen reader | aria-live on the whole cards grid: four cards announced once a second | [#14](../../issues/14) | One visually hidden live region, written only when Crying flips: "Crying. Mood Distressed, stress 58." / "Not crying now." |
| 14 | Screen reader | Inputs tied to labels only by wrapping; feedback buttons have no group name | #14 | Explicit for/id on all six inputs; feedback buttons in a group named by the heading |
| 15 | Motion | Only the stress bar respects prefers-reduced-motion | #14 | prefers-reduced-motion stops every transition and animation |
| 16 | First run | Nothing above Start says what the app does and does not do, or that audio is not stored (footer only, below the fold) | #14 | Two sentences above Start, hidden after the first press; audio never stored, reason only a guess, not medical advice |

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

## Measurements after

| Viewport | Horizontal overflow | Text under 14 px | Targets under 44 px | Start button |
| --- | --- | --- | --- | --- |
| 390 x 844, light and dark | none | none | none (checkbox rows are 44 px labels) | 235 x 52 px, 64 px from the bottom edge |
| 1280 x 800, light and dark | none | none | none | in flow under the explanation |

| Pair | Light | Dark |
| --- | --- | --- |
| ink on page | 14.02 (#1f2430 on #f6f3ee) | 14.76 (#f1ece4 on #1c1a18) |
| muted on page | 5.31 (#5d6572) | 7.82 (#b5ada2) |
| muted on card | 5.88 | 6.97 (#b5ada2 on #27241f) |
| accent text on card | 5.81 (#2f6f6d) | 8.87 (#8fd0cb) |
| button text on accent | 5.81 (white) | 8.11 (#10302f on #8fd0cb) |
| cry on page / card | 4.68 / 5.18 (#c2410c) | 7.55 / 6.73 (#f29366) |
| stress on page / card | 5.15 / 5.70 (#7c3aed) | 8.36 / 7.45 (#c3a6f7) |
| focus ring on page | 5.25 (#2f6f6d) | 10.75 (#f3c56b) |

## State wording

| State | Text on screen |
| --- | --- |
| Microphone off | Microphone off. Press Start to begin. |
| No secure page | The microphone only works on a secure page. Open the app over https, or on this computer as localhost. |
| Asking | Asking for the microphone… |
| Refused | Microphone access was refused. Allow it in the browser's site settings, then press Start again. |
| Connecting | Connecting to the analysis server… |
| Model loading | Connected. Loading the model, the first result takes a moment… |
| Listening | Listening. Keep the phone within a few metres of your baby. |
| Quiet room | Crying card: No, "Quiet, nothing to judge" |
| Sound, not a cry | Crying card: No, "Sound, but not a cry (12%)" |
| Crying | Crying card: Yes, "82% likely a cry"; card border in the cry colour |
| Server unreachable | Cannot reach the analysis server. Check that it is running, then press Start again. |
| Connection lost | Connection lost. Press Start to listen again. |

Statuses were observed live through a MutationObserver on the status element;
the crying state in the screenshots is a synthetic result frame passed through
the client's own message handler, since the test microphone cannot cry.

## Palette

The warm palette stays (page #f6f3ee, teal accent #2f6f6d, rust for cry, violet
for stress). Only the muted grey moved, from #6b7280 to #5d6572, to pass 4.5:1
on the page background. The dark palette is the same hues lightened on a warm
near-black so the page reads in a dark room without a white screen. The two
outputs that work for every baby, Crying and Stress, sit on solid cards; Mood
and Best guess sit flat on the page so the four cards are not four identical
boxes. No gradients, no shadows, no icons.

## Screenshots

| File | Shows |
| --- | --- |
| [phone-dark-first-run.png](screenshots/phone-dark-first-run.png) | 390 px, dark, first run: explanation above Start, cards two by two, bottom bar |
| [phone-light-crying.png](screenshots/phone-light-crying.png) | 390 px, light, listening and crying: best guess with confidence and learning progress |
| [laptop-light-first-run.png](screenshots/laptop-light-first-run.png) | 1280 px, light, first run: controls in flow, four cards in a row |
| [laptop-dark-crying.png](screenshots/laptop-dark-crying.png) | 1280 px, dark, crying: feedback buttons, focusable 44 px targets |

## Left for the next round

- The checkbox glyph is 24 px; the 44 px tap target is the label row around it.
- The Stop button keeps the secondary style while listening; a parent who wants to stop looks for the big button first.
- The chart has no text alternative for its values beyond the cards; a screen reader gets the cards only.
- The quiet threshold (-50 dBFS) is a guess until checked on a real phone microphone.
