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

## Redesign

28 December 2026, branch round2/merge, issue #43. The owner found the page
plain: text, boxes and checkboxes. The page was rebuilt as a dashboard over
the same element ids, so app.js's protocol handling and features.js keep
working; measured live at 390 x 844 and 1280 x 800, light and dark, with the
CLAP detector and the test-sound samples driving the gauges.

### What changed

| Area | Before | After |
| --- | --- | --- |
| Header | Title, subtitle, Start and Stop in a row; the status as a sentence | Title with the app mark, a status pill (Off, Asking, Connecting, Listening, Reconnecting, Problem) with a dot whose shape changes with the state, Start and Stop beside it on wide screens and in the bottom bar on phones; the full sentence stays under the header |
| Listening | Nothing between the status and the cards | A level meter of the last 30 seconds (one bar per second, sliding in), the current dBFS as text, the quiet threshold as dashed lines and a sentence saying whether sound reaches the microphone |
| Crying | A word and a sentence | A ring that fills with the cry probability, the verdict and the percentage in its centre, the ring colour by state (teal for sound, green, amber or red by mood while crying) and a pulse around it only while a cry is being detected |
| Cry intensity | A number and a thin bar | A three-quarter arc from 0 to 100 with the number in the centre, the hint "Not a measure of pain" kept |
| Mood | A word | The word plus a three-segment scale (round, square and diamond marks under Calm, Fussy and Distressed) with a marker that slides to the segment |
| Best guess | A word, a sentence and the scores in the Details table | Six horizontal bars with percentages, the server's own guess in bold teal, the learning line and the expected accuracy under them; the Details table keeps the text scores |
| Last 30 seconds | Two thin lines | A filled area for cry probability and a dashed line for intensity (different styles, not only colours), gridlines at 25, 50 and 75 percent, a legend with the two styles and a sentence with the current and highest values |
| Today | A sentence and a list | Three tiles (cries, minutes, average intensity) that count up, the sentence, the episodes as a timeline with a dot per cry, the peak as a small bar next to its number, a tick before a confirmed answer, the CSV button |
| About your baby | Four number inputs and two checkboxes | Age as a stepper (minus, the number, plus) on the same input; the four moment tiles show "2.5 h ago", "awake 40 min" or "asleep now"; Asleep and Teething as switches; the three hour inputs under "Set the hours by hand" |
| Alerts, Phone | Checkboxes | Switches: the native checkbox is kept for the keyboard and screen readers, the drawn track is 48 x 28 px inside a 44 px label row, a tick appears on the track when on |
| Test sounds | None | "Try it without a baby": each sample with Play (through the speakers) and Send (through the frame path), its kind and its credit; a progress line and bar above the list while a sample is being sent, with a Stop button |
| Details | A table on the page | The same table inside a closed disclosure |
| Type | System font, hints at 14.4 px | Atkinson Hyperlegible, self-hosted; nothing under 16 px |
| Motion | A CSS transition on the intensity bar | GSAP: counting numbers, arcs over 400 ms, the marker over 350 ms, bars by scaleX, the confirmation panel fading in and rising, episode rows entering 40 ms apart; durations are 0 under prefers-reduced-motion (gsap.matchMedia), and the page behaves the same when the GSAP file does not load |

### Id and event contract

Every id in the old page is in the new one with the same input type: start,
stop, status, announce, explain, crying, cry-hint, card-cry, stress,
stress-bar (now the arc path; its stroke-dashoffset is the value), stress-hint,
mood, need, need-hint, context-known, learning, today, today-summary,
episodes, export, moments-status, the four `data-moment` buttons, age_months,
hours_since_feed, hours_awake, hours_since_diaper, asleep,
teething_or_vaccine, alerts, alert_enabled, alert_sound, alert-status, phone,
keep_awake, wake-status, token-line, forget-token, feedback, feedback-title,
feedback-episode, feedback-status, the `data-answer` buttons, chart, level,
pitch, dist, rate. The `bt:message` and `bt:stopped` events are unchanged.
features.js is unchanged: the peak bar and the row entrance are added by a
MutationObserver on the list it builds, and the confirmation panel's reveal by
an observer on its `hidden` attribute. New ids: status-pill, status-word,
level-meter, level-now, level-hint, cry-arc, cry-pct, mood-marker, need-bars,
chart-summary, stat-count, stat-minutes, stat-avg, samples, sample-list,
sample-run, sample-status, sample-progress, sample-stop, sample-note.

### Measurements

| Viewport | Horizontal overflow | Text under 16 px | Targets under 44 px | Start button |
| --- | --- | --- | --- | --- |
| 390 x 844, light and dark, idle and crying | none | none | none (the hidden checkboxes sit inside 44 px switch labels) | 233 x 52 px, 12 px above the bottom edge |
| 1280 x 800, light and dark | none | none | none | 172 x 45 px in the header; two columns, 660 and 472 px |

Contrast, computed from the CSS variables (page #ECFEFF, card #FFFFFF, tile
#E8F1F6 in light; page #0B1D24, card #122A33, tile #183641 in dark):

| Pair | Light: page / card / tile | Dark: page / card / tile |
| --- | --- | --- |
| Text (--fg) | 8.76 / 9.11 / 7.96 (#164E63) | 15.27 / 13.21 / 11.30 (#E3F4F8) |
| Secondary text (--fg-2) | 5.41 / 5.63 / 4.92 (#3B6E80) | 9.83 / 8.51 / 7.27 (#A7C9D4) |
| Primary text, links, buttons (--primary-text) | 5.15 / 5.36 / 4.68 (#0E7490) | 9.84 / 8.51 / 7.28 (#5CD3EA) |
| Calm text (--accent-text) | 5.27 / 5.48 / 4.79 (#047857) | 11.44 / 9.90 / 8.46 (#5EEAB4) |
| Fussy text (--amber-text) | 6.82 / 7.09 / 6.19 (#92400E) | 11.98 / 10.37 / 8.87 (#FCD34D) |
| Distressed text (--red-text) | 6.22 / 6.47 / 5.65 (#B91C1C) | 9.10 / 7.88 / 6.73 (#FCA5A5) |
| Button text on the Start fill | 5.36 (#FFFFFF on #0E7490) | 5.96 (#06303B on #22B8D6) |
| Ring and bar colour (--primary), non-text 3:1 | 3.54 / 3.68 / 3.22 (#0891B2) | 7.32 / 6.33 / 5.41 (#22B8D6) |
| Calm segment (--accent), non-text 3:1 | 3.62 / 3.77 / 3.29 (#059669) | 8.99 / 7.78 / 6.65 (#34D399) |
| Fussy segment (--amber), non-text 3:1 | 4.83 / 5.03 / 4.39 (#B45309) | 10.35 / 8.96 / 7.66 (#FBBF24) |
| Distressed ring (--red), non-text 3:1 | 4.64 / 4.83 / 4.22 (#DC2626) | 6.25 / 5.40 / 4.62 (#F87171) |
| Focus ring (--ring), non-text 3:1 | 3.54 / 3.68 / 3.22 (#0891B2) | 11.92 / 10.31 / 8.82 (#67E8F9) |

The design system's primary #0891B2 is 3.68:1 against white, so it is used
for rings, bars, dots and the focus ring (non-text, 3:1) and the darker
#0E7490 carries text and the Start fill; the given amber #D97706 was 2.78:1
next to the tile colour, so the light segment is #B45309. Status colours are
never the only cue: Calm, Fussy and Distressed are words with round, square
and diamond marks, the ring says Yes or No with the percentage, and the
confirmed row has a tick.

### Screen readers and motion

The only live region written while listening is the Crying verdict
(`#announce`, on change). The status line keeps `role="status"` because it
changes on connection events only, never per second. The chart has a sentence
under it with the current and highest values; the sound-level meter has a
sentence saying whether sound reaches the microphone. With
prefers-reduced-motion every tween has duration 0 and the pulse is a still
ring; the counting numbers, arcs and bars jump to their values.

### Checked live

The whole path without a microphone: "Send" on a cry sample opened the
connection (pill Connecting, then Listening with "Listening to the sample,
not the microphone"), the ring reached Yes at 90 percent with the pulse
running, intensity 52, mood Fussy with the marker at the middle segment, the
bars at their scores; after the quiet seconds the question "The cry at
09:43 AM, 8 s." appeared, the timeline row carried peak 57 as a bar, the
tiles read 1 cry, 0.1 min, 57; a non-cry sample (clock ticking) stayed on
No, and the run ended with the pill back to Off. The same run with the GSAP
file blocked, and under prefers-reduced-motion, gave the same values. While
a sample is being sent the microphone's frames are held back: with both
going out, each second carried a silent room frame as well, and the cry
probability stayed near 45 percent.

### Screenshots

| File | Shows |
| --- | --- |
| [phone-light-crying.png](screenshots/phone-light-crying.png) | 390 px, light, a cry sample being sent: pill Listening, level meter, ring at Yes with the pulse, intensity arc |
| [phone-dark-crying.png](screenshots/phone-dark-crying.png) | 390 px, dark, the same moment |
| [laptop-light-after-cry.png](screenshots/laptop-light-after-cry.png) | 1280 px, light, two columns after the cry ended: the level meter gone quiet, the ring back to No, the intensity arc at 45, the mood scale at Fussy, the stat tiles and the timeline with the peak bars; the question about the cry sits under the mood card, below the fold at 800 px |
| [laptop-dark-after-cry.png](screenshots/laptop-dark-after-cry.png) | 1280 px, dark, the same moment |

### Left for the next round

- Play through the speakers was not checked in emulation (headless Chromium has no sound output); the frame path was.
- The mood marker sits at the centre of its segment; a finer position would need an arousal value the server does not send.
- The old screenshots above this section show the previous page.

## Round 3, layout

28 December 2026, branch round3/layout, issue #44. The page became four
tabs (Live, Today, Baby, Settings) over the same element ids, following
[docs/design/SPEC.md](design/SPEC.md). This section covers the shell only:
the charts (round3/charts) and the tokens, icons, motion and Baby content
(round3/polish) are documented by their own branches.

### What changed

| Before | After |
| --- | --- |
| One long page: header, strip, four indicator cards, question, chart, then the side column with Today, samples, context, alerts, phone, details | Four panels; one visible at a time. `#live`, `#today`, `#baby` and `#settings` in the URL hash, the last tab in `localStorage` `bt.tab` |
| Start and Stop fixed at the bottom on phones, in the header on laptops | A dock (`#dock`) fixed above the tab bar on phones: Start 52 px on Live, a 44 px row with the status pill on the other tabs; in the sidebar under the pill on laptops |
| Four indicator cards in a grid | One hero card: ring and intensity arc side by side, the mood pill with the scale, the best guess with a "Why?" disclosure holding the six bars and the context line |
| Samples, context and settings in the side column | The samples in a sheet opened from "Test with a sample" (Live) and "Try it without a baby" (Settings); context on Baby; alerts, phone, privacy, details and about on Settings |
| The question panel in the page flow | The same `#feedback` panel inside a sheet; features.js keeps toggling its `hidden` attribute and nav.js opens or closes the sheet from a MutationObserver |

Files: `index.html` (every id of SPEC.md section 5 once, the chart
containers `chart-strip`, `chart-day`, `chart-reasons`, `chart-intensity`,
`chart-week` and `episode-detail` left empty, the `polish:baby` and
`polish:settings` markers), `nav.js`, `layout.css`, `sw.js` (the new shell
files; the ones other branches add are cached one by one so a missing file
does not fail the install). Nothing in app.js, dashboard.js, features.js,
samples.js or style.css changed.

### Shell contract

- `window.nav = { go(tab), current(), openSheet(id, {title, back}), closeSheet(), confirm({title, text, ok, danger}), sheet(), on(event, fn) }`.
- Events on `document`: `bt:tab` with `detail.tab` (and `detail.from`); `bt:sheet` with `detail.id` and `detail.open`.
- One dialog `#sheet` (`role="dialog"`, `aria-modal`, labelled by `#sheet-title`) holds four panes: `#sheet-episode` (body `#episode-detail`), `#sheet-samples` (holds `#samples`), `#sheet-feedback` (holds `#feedback`), `#sheet-confirm` (`#confirm-text`, `#confirm-ok`, `#confirm-cancel`). Bottom sheet under 960 px (24 px corners, handle, swipe down), right drawer 420 px from 960 px. Escape, the Close button and the scrim close it; focus moves to Close on open and back to the opener on close; Tab stays inside.
- `data-go="today"` on any element switches tab; `data-sheet="sheet-samples"` opens a sheet; `data-scroll="chart-day"` on the stat tiles scrolls to a chart.
- `#today-mirror` on Live is kept equal to `#today-summary` by a MutationObserver.
- The status pill and the status sentence are single elements that nav.js moves between slots: pill in the header on Live (phones), in the dock on the other tabs, in the sidebar on laptops; sentence under the explanation on Live (phones) or in the sidebar.

### Measurements

Checked live on 28 December with the CLAP detector and a cry sample sent from the samples sheet.

| Check | Result |
| --- | --- |
| Horizontal overflow at 375, 390, 412, 760, 960 and 1280 px, four tabs, light and dark | None after two fixes: the CSV button is full width in the narrow right column, and the episode rows keep their stacked layout at every width (style.css's three-column row needs 330 px) |
| Targets under 44 px | None among visible buttons, tabs, rows, links and summaries at 390 and 1280 px (the switch inputs are 1 px by design; their labels are 44 px) |
| Text under 16 px | None in HTML text. The "0" and "100" labels inside the intensity arc are SVG text at 11 viewBox units (about 14 px rendered); they belong to style.css and are listed for the polish branch |
| Tab switching | Click, hash change, back button, arrow keys, Home and End; `bt:tab` fires once per change; the canvases redraw when Live returns |
| Sample from Settings | "Try it without a baby" opens the sheet; "Send" drives the pill to Listening, the status to "Listening to the sample, not the microphone." and the ring to Yes; when the cry ends the question sheet replaces the samples sheet, the row appears on Today and the Live mirror reads "Today: 1 cry, 0.1 min in all, peak intensity 57 on average." |
| Sheet from Today | `nav.openSheet("sheet-episode", {title, back})` shows the drawer at 420 px on laptops with the back arrow; the row handler itself belongs to charts.js |
| Laptop 1280 x 800 | Sidebar 232 px; on Live the hero, strip and 30 s chart fill the left column, quick actions and the Today mirror the right; the 30 s chart ends at 1153 px, so it is below the fold (the spec allows only the quick actions' second row there; the hero is 500 px tall with the four hints, to be tightened by the polish branch) |

### Screenshots

| File | Shows |
| --- | --- |
| [r3-live-390.png](screenshots/r3-live-390.png) | 390 px, light, Live: header with the pill, explanation, hero, dock with Start 52 px, tab bar |
| [r3-today-1280.png](screenshots/r3-today-1280.png) | 1280 px, light, Today: sidebar, stat tiles, the five empty chart containers and the cry list after one sample |

### Left for the next round

- The hero on laptops is taller than the sketch; the four hints and the "Why?" row push the 30 s chart below 800 px.
- The samples sheet covers the gauges while a sample runs on phones; the sample keeps running after the sheet is closed, and the status line says so.
- Focus moves into the sheet after the slide-in, not before; under reduced motion it moves at once.

## Round 3 review

28 December 2026, branch round3/merge, issue #44. The three round-3
branches (layout, charts, polish) merged and reviewed as a whole against
the owner's standard ("modern, graph and charts and pie and best ui and
interactive", "user-friendly", like the leading baby apps) and the
acceptance checklist in [docs/design/SPEC.md](design/SPEC.md) section 10.
Checked with Playwright against the 8790 check server and the CLAP
detector: every tab at 390 × 844, 375 × 667, 760 × 1024 and 1280 × 800,
light and dark, reduced motion on and off; first run, Start, a cry sample
sent from Settings, the question sheet answered, every chart hovered and
tapped, the episode sheet from a row, the four quick tiles, the age
stepper, the switches, delete my data with its confirmation, and one full
flow on the keyboard only.

### Scores, 1 to 5

Columns: readable at a glance, interactive and alive, looks like a top baby
app, honest wording, one-handed on a phone.

| Tab | Before | After | What moved the score |
| --- | --- | --- | --- |
| Live | 4 / 4 / 3 / 5 / 4 | 5 / 4 / 4 / 5 / 4 | The intensity hint ran to four lines under a 150 px arc so the two dials never lined up; on laptops the hero was 500 px tall and the 30 s chart sat below the 800 px fold. Now the hint is one sentence, the arc's 11 px end labels are gone, and on laptops the mood row and the best guess share one row under the dials, the rings are 128 px and the strip and 30 s chart are shorter, so the chart ends at 781 px while listening |
| Today | 4 / 3 / 4 / 5 / 4 | 5 / 5 / 4 / 5 / 4 | A short cry was a 3 px block on the day strip and only an exact hit opened it (the "to come" and "track" bars took the tap); now any tap on the strip opens the nearest cry, blocks are at least 6 px and the past and future are drawn by the plugin. The donut legend read "0 confirmed, 0 guessed" six times and wrapped; it now says "none yet". On phones the cards stacked column by column (week before reasons); they now read day, hours, reasons, intensity, week, list |
| Baby | 4 / 4 / 4 / 5 / 5 | 5 / 4 / 4 / 5 / 5 | "0 of 20" at 1.5 rem touched the 120 px ring's track (two competing rules, layout.css and style.css); one rule at 1.25 rem now |
| Settings | 4 / 4 / 3 / 5 / 5 | 5 / 4 / 4 / 5 / 5 | The Details card showed one bare word and looked empty; it is a row with an icon, a chevron and a sentence. Cancel takes focus in the delete confirmation. The sheet's focus trap counted `<use href>` icons and the hidden panes as focusable, so Tab left the sheet after Close; only shown HTML controls count now |

### Checked after the fixes

| Check | Result |
| --- | --- |
| Console and network | No console errors or warnings on 8790; every request 200 (the 404s in the session log belong to older check servers on 8786 to 8788) |
| Text under 16 px, targets under 44 px, text under 4.5:1, horizontal overflow | None on any tab at 375, 390, 760 and 1280 px, light and dark (32 runs); the only finding before the fixes was the arc's two 11 px SVG labels |
| Laptop 1280 × 800, Live, listening | Hero 112 to 486 px, strip to 654, the 30 s chart canvas ends at 781 px; opening "Why?" or the first-run paragraph pushes it below the fold, as expected |
| Day strip | A tap 20 px beside a 6 px block opens that cry's sheet; the tooltip reads "10:35, 8 s, fussy, peak 22" |
| Hour bars, donut, intensity points, week bars, list rows | Tooltips and taps as in the spec: the hour and the reason open a list, a point or a row opens the cry, a week day changes the caption |
| Keyboard | Arrow keys move between tabs; Tab reaches the stat tiles, the rows and the CSV link; Enter on a row opens the sheet with focus on Close; Tab stays inside the sheet; Escape returns focus to the row |
| Delete my data | Confirmation sheet with Cancel focused; Delete (6.47:1 light, 6.25:1 dark) removes the confirmations, the ring returns to 0 of 20 and the toast says Deleted |
| Reduced motion | `motion.reduced` true, every Chart.js `animation` false, the pulse still, tab switch and sheets instant |
| Duplicated rules | `.pill.mood`, `.context-row`, `.ring.learning`, `button.danger`, `.confirm-actions .primary.danger`, `.fields input.name` and the hero component rules now live in style.css only; layout.css keeps placement |
| Tests | `pytest tests -q`: 151 passed |
| Shell cache | `bt-shell-v4` |

### Screenshots

| File | Shows |
| --- | --- |
| [r3-final-live-phone.png](screenshots/r3-final-live-phone.png) | 390 px, light, a cry sample being heard: "Is Mina crying?" Yes 79 %, the pulse, intensity 2, mood Calm, best guess "Not sure yet" |
| [r3-final-today-phone.png](screenshots/r3-final-today-phone.png) | 390 px, light, Today after three answered cries: tiles, the day strip, cries by hour |
| [r3-final-live-laptop.png](screenshots/r3-final-live-laptop.png) | 1280 px, light, a cry being heard with "Why?" open: the six reason bars, the context line, "Learning: 0 of 20" |
| [r3-final-today-laptop.png](screenshots/r3-final-today-laptop.png) | 1280 px, light, Today: the strip, cries by hour, the reasons donut with a confirmed solid and a hatched segment, the legend |

### Left for the next round

- On laptops the mood labels share a half column with the pill ("Fussy" and "Distressed" sit close); a wider hero column would help.
- Cries by hour counts minutes, so a few short cries make a bar a fraction of a minute tall; the caption carries the count.
- The age stepper's first "+" from an empty field gives 0, not 0.5 (dashboard.js, unchanged since round 2).
- The samples sheet still covers the gauges while a sample runs on phones.
- Play through the speakers was not checked in emulation.
