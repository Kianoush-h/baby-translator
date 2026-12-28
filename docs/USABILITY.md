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
| [phone-light-crying.png](screenshots/phone-light-crying.png) | 390 px, light, crying: Cry intensity card with its hint, best guess with confidence and learning progress |
| [laptop-light-first-run.png](screenshots/laptop-light-first-run.png) | 1280 px, light, first run: controls in flow, four cards, Today, one-tap moments, alerts |
| [laptop-dark-crying.png](screenshots/laptop-dark-crying.png) | 1280 px, dark, crying: Today summary and episode rows while a cry is in progress |

Taken on the merged app (second pass, below); the episode rows and the open
cry are synthetic frames through the client's own handlers.

## Left for the next round

- The checkbox glyph is 24 px; the 44 px tap target is the label row around it.
- The Stop button keeps the secondary style while listening; a parent who wants to stop looks for the big button first.
- The chart has no text alternative for its values beyond the cards; a screen reader gets the cards only.
- The quiet threshold (-50 dBFS) is a guess until checked on a real phone microphone.

## Second pass on the merged app

28 December 2026, branch round1/usability-2 from round1/merge (usability,
features, robustness, accuracy). Same method: measured live at 390 x 844 and
1280 x 800, light and dark.

| # | Area | Before | After |
| --- | --- | --- | --- |
| 17 | Honesty | Card headed "Stress", no hint; docs/STRESS.md measures pain vs no-pain at AUC 0.61, so the number is a cry-intensity meter, not a pain or stress measure | Card headed "Cry intensity" with the hint "How loud, high, rough and constant the cry has been over 30 s. Not a measure of pain." Subtitle, first-run text, chart legend, chart label, screen-reader announcement, Today summary and rows all say intensity. The protocol field, ids and docs/STRESS.md are unchanged |
| 18 | Honesty | Mood hint "Over the last 30 seconds" | "How worked up the cry sounds, over the last 30 seconds" (the mood follows the arousal) |
| 19 | Today | Summary "Crying now, 20 s · No cries yet today." while a cry is in progress; "Crying now" stayed after Stop | "Crying now, 20 s. The first cry today." or "Crying now, 20 s. Earlier today: 3 cries, 3 min in all, peak intensity 62 on average."; idle "Today: 3 cries, …"; Stop clears the open cry (app.js sends bt:stopped, features.js listens) |
| 20 | Today | Rows wrapped into four lines at 390 px: "11:31 PM / 21 s / Need unclear / stress peak / 69" | Under 600 px: time, length and "peak 69" on one line, the guess on the line under; four columns on wide screens. "Need unclear" is "No clear guess", "Hungry? 62%" is "Guess: Hungry, 62% sure", "Tired (you confirmed)" is "Tired, you confirmed" |
| 21 | Night | CSV link focus ring hard-coded #93c5fd (1.63:1 on the light page, invisible in dark) | var(--focus): 5.25:1 light, 10.75:1 dark |
| 22 | Screen reader | Alert checkboxes labelled only by wrapping | Explicit for/id on both |
| 23 | Look | Today and Alerts sections at 12 px radius, the other sections at 8 px | All sections 8 px; only the four cards keep 12 px |

Checked and left as they are: one-tap moment buttons (44 px, plain words,
accent on card 5.81:1 light, 8.87:1 dark), the confirmation panel naming the
cry ("The cry at 12:06 AM, 21 s."), the CSV button (44 px, accent text), the
alert status sentences, the confirmed-row green (#15803d on white 5.02:1,
#8bd6a0 on the dark card 9.00:1), the peak number in the intensity violet
(5.70:1 light, 7.45:1 dark).

| Viewport | Horizontal overflow | Text under 14 px | Targets under 44 px | Inputs without a label |
| --- | --- | --- | --- | --- |
| 390 x 844, light and dark, idle and crying | none | none | none (four 24 px checkboxes inside 44 px label rows) | none |
| 1280 x 800, light and dark, idle and crying | none | none | none | none |

## Round 2, phone

Phone section (Keep the screen on, Forget the access token) and the Sending
line in Details, measured at 390 x 844 and 412 x 915, light and dark: no
horizontal overflow, the checkbox row is a 44 px label, the link button is
44 px tall, hints at 0.9 rem. New states, same rules as the table above:

| State | Text on screen |
| --- | --- |
| Microphone busy | The microphone is busy or unavailable; another app may be using it. Close that app, then press Start again. |
| Refused, with where to fix it | Microphone access was refused. Allow it in the browser's site settings (iPhone: Settings, Safari, Microphone; Android: the lock icon by the address, Permissions), then press Start again. |
| Phone took the microphone | The phone took the microphone away (screen lock, a call or another app). Press Start to listen again. |
| Audio paused | Audio paused by the phone (interrupted). Tap anywhere to resume. |
| Wake lock off | Off. The phone locks its screen after its usual time; listening stops when it does. |
| Wake lock on | On. The screen stays on while listening; it uses more battery, so keep the phone plugged in overnight. |
| Wake lock refused or missing | On, but the phone refused it (low power mode?). The screen may still lock. / Not available in this browser… |
| Token forgotten | Access token forgotten. Open the page again with the link that contains #token=… to connect. |
