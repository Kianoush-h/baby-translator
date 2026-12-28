# Design specification, round 3

28 December 2026. Target design for the Baby Translator page, built from
[RESEARCH.md](RESEARCH.md) and the current page (docs/USABILITY.md,
Redesign; app/frontend). Three build agents implement it in parallel; their
files and container ids are fixed in section 9 so they never edit the same
line.

Ground rules that do not change: the server still sends one JSON a second
(docs/ARCHITECTURE.md); app.js, features.js, dashboard.js and samples.js keep
working over the same element ids (section 5); nothing under 16 px; every
target 44 px; text 4.5:1, rings and bars 3:1; no CDN, everything vendored;
no account, no tracking; audio never stored.

## 1. Information architecture

| Breakpoint | Shell | Where Start and Stop live |
| --- | --- | --- |
| Phone, under 760 px | Four-tab bar fixed at the bottom (56 px + safe area): Live, Today, Baby, Settings. One panel visible at a time | A dock fixed above the tab bar. On Live: Start 52 px wide and Stop beside it (as now). On the other tabs the same two buttons shrink to one 44 px row with the status pill, so a parent can stop from anywhere |
| Tablet, 760 to 959 px | Same tab bar; panels use two columns where section 2 to 4 say so | Dock as on phones |
| Laptop, 960 px and up | Left sidebar 232 px: brand, status pill, Start and Stop, the four items, footer line. Content column max 1040 px, two columns inside each panel | In the sidebar, under the status pill |

| Tab | Icon | Holds | Opens as a sheet |
| --- | --- | --- | --- |
| Live | `i-ear` | Hero (crying ring, intensity arc, mood pill, best guess), level strip, last 30 s chart, quick actions, "Test" button | Confirmation sheet when a cry ends; test-sounds sheet from "Test" |
| Today | `i-clock` | Stat tiles, summary sentence, day strip, cries by hour, reasons donut, intensity over the day, weekly card, the cry list, CSV | Episode sheet from any bar, block, point or row |
| Baby | `i-baby` | Profile (name, age), learning ring, context moments with "ago", hours by hand, asleep and teething switches | none |
| Settings | `i-settings` | Alerts, Phone, Privacy (delete my data), Test sounds row, Details table, About | Test-sounds sheet; delete confirmation sheet |

Sheets: on phones a bottom sheet (rounded 24 px top, drag handle, scrim,
swipe down or the Close button to dismiss, 90 vh max); on laptops a right
drawer 420 px wide. One sheet at a time. `Escape` closes; focus moves into
the sheet on open and back to the opener on close. The URL hash carries the
tab (`#live`, `#today`, `#baby`, `#settings`) so reload and back work; the
last tab is remembered in `localStorage` (`bt.tab`).

## 2. Live tab

| Block | Content | Ids (keep) | Ids (new) |
| --- | --- | --- | --- |
| Hero card `#hero` | Left: the crying ring (probability arc, verdict and percent in the centre, pulse while crying, colour by mood). Right: the intensity arc 0 to 100 with the number. Under both, one row: the mood pill (word plus shape, colour by mood) and the three-segment scale. Under that the best guess: the guessed reason as a 1.5 rem word, "62% sure, from the sound and what you entered" and the "Why?" disclosure holding the six reason bars, the context line and the learning line | `card-cry`, `cry-arc`, `crying`, `cry-pct`, `cry-hint`, `card-stress`, `stress-bar`, `stress`, `stress-hint`, `card-mood`, `mood`, `mood-marker`, `card-need`, `need`, `need-hint`, `need-bars`, `context-known`, `learning` | `hero`, `mood-pill`, `need-why` (the `<details>`) |
| Level strip | As now: 30 one-second bars, the dBFS number, the quiet threshold as dashed lines, the sentence | `level-meter`, `level-now`, `level-hint` | `strip` |
| Last 30 s | As now: filled cry-probability area and dashed intensity line, legend, sentence | `chart`, `chart-summary` | `history` |
| Quick actions | Four tiles in one row (two by two under 400 px): Fed, Slept, Woke, Diaper. Icon, verb, and the "ago" line ("2.5 h ago", "asleep now", "awake 40 min"); the tile ticks when it is the current state | `.moments` container, `button[data-moment]`, `.ago[data-ago]`, `moments-status` | `quick` |
| Test button | A secondary button "Test with a sample" at the end of the panel; opens the test-sounds sheet | | `open-samples` |
| First run | The explanation paragraph stays above the hero until the first Start, then hides (app.js) | `explain` | |
| Status | The status sentence sits under the hero on phones, in the sidebar on laptops | `status`, `status-pill`, `status-word`, `announce` | |

The ring, arc, scale and bars keep their SVG and their animation in
dashboard.js; the hero only re-arranges them. On laptops the hero is the
full width of the left column; the level strip and the 30 s chart sit under
it; the quick actions sit at the top of the right column with the Today
summary tile under them (a mirror of `#today-summary`, see section 9).

## 3. Today tab

Data comes from two new endpoints (section 7). Every chart has a title, a
one-line caption with the numbers in words (screen readers and the
no-canvas case), a tooltip on hover or touch, and a tap action.

| Block | Chart | Interaction | Empty state | Container (CHARTS renders inside) |
| --- | --- | --- | --- | --- |
| Stat tiles | Three tiles: cries, minutes, average intensity (count up as now) | tap a tile scrolls to its chart | zeros | `stat-count`, `stat-minutes`, `stat-avg` (keep) |
| Summary | The sentence features.js writes | | "No cries yet today." | `today-summary` (keep) |
| Day strip | One row, 0 to 24 h on the x axis, a floating bar per cry from start to end (minimum 3 px), colour and pattern by mood; the part of the day still to come in the muted tile colour; a thin "now" tick | tap a block: episode sheet; the tooltip says "09:46, 8 s, fussy, peak 57" | A grey strip with "The day's cries will appear here as blocks." | `chart-strip` |
| Cries by hour | 24 vertical bars, minutes crying per hour, bar colour by the hour's strongest mood, the current hour outlined | tap a bar: the episode sheet lists that hour's cries; tooltip "14:00 to 15:00, 2 cries, 1.5 min" | Bars at zero with "Nothing yet. Each bar is one hour." | `chart-day` |
| Reasons | Donut of today's confirmed answers, one segment per reason (colour plus pattern); when an episode has no answer its guessed reason adds a lighter, hatched segment of the same hue so the guess share is visible but second-class; centre text "4 confirmed" or "0 confirmed" | tap a segment: the sheet lists those cries; tooltip "Hungry, 3 confirmed, 1 guessed" | A full ring in the tile colour, centre "No answers yet", caption "Answer the question after a cry and this fills in." | `chart-reasons` |
| Intensity over the day | Line with points, x time of day, y peak intensity 0 to 100 per cry; point shape by mood (circle, square, diamond); a dashed guide at 50 | tap a point: episode sheet; tooltip "09:46, peak 57, fussy" | A flat line at 0 with "Each cry becomes a point." | `chart-intensity` |
| This week | Seven bars, cries per day, with minutes as a line on a second axis; today outlined; day labels Mon to Sun ending today | tap a day: the caption changes to that day's numbers (no sheet) | "Since the server started on 28 Dec. Days fill in as they pass." | `chart-week` |
| All cries | The list features.js builds, newest first, with the peak bar | tap a row: episode sheet (CHARTS adds the handler by delegation on `#episodes`) | "No cries yet today." | `episodes` (keep) |
| Export | "Download today as CSV" | | | `export` (keep) |

Episode sheet (`#sheet-episode`, body `#episode-detail`): time and length,
mood with shape, peak and mean intensity as a small arc, the guess with its
percent or the confirmed answer with a tick, the context at the time ("fed
2.1 h before, awake 1.3 h, diaper 0.5 h"), and a "What did your baby want?"
row of answer buttons when the cry has no answer yet (sends `feedback
<reason> <id>` through `window.btFeed` as samples.js does, or shows "Start
listening to answer" when the socket is closed). When the sheet opens from
an hour bar or a donut segment it starts with a list of those cries; tapping
one shows the detail; a back arrow returns to the list.

## 4. Baby and Settings tabs

| Tab | Card | Content | Ids (keep) | Ids (new, POLISH) |
| --- | --- | --- | --- | --- |
| Baby | Profile | Name (optional text, 1.5 rem, placeholder "Your baby"), kept in `localStorage` `bt.baby.name`; shown in the Live hero as "Is Mina crying?" when set and "Crying" otherwise. Age stepper as now | `age_months`, `.stepper .step` | `baby_name` |
| Baby | Learning | A ring (same SVG as the crying ring, 120 px) filling with confirmations toward `needed` (20); centre "7 of 20"; under it the expected-accuracy sentence that app.js writes into `#learning` (moved here from the Live card; the Live "Why?" disclosure shows a one-line copy `#learning-short`: "Learning: 7 of 20") | `learning` | `learning-ring`, `learning-arc`, `learning-count`, `learning-short` |
| Baby | Context | Four rows with icon, label and "ago": Fed, Asleep or Awake, Diaper, and "Teething or vaccination today" as a switch; "Asleep now" switch; the "Set the hours by hand" disclosure with the three inputs. A link "Log a moment" switches to Live (`nav.go("live")`) | `moments-status`, `asleep`, `teething_or_vaccine`, `hours_since_feed`, `hours_awake`, `hours_since_diaper` | `context-list` |
| Settings | Alerts | Switches as now, status line | `alerts`, `alert_enabled`, `alert_sound`, `alert-status` | |
| Settings | Phone | Keep-screen-on switch, token line, forget-token | `phone`, `keep_awake`, `wake-status`, `token-line`, `forget-token` | |
| Settings | Privacy | Two sentences (audio never stored, confirmations are the only saved audio) and "Delete my data" (secondary, red text) which opens the confirm sheet; on confirm `DELETE /api/feedback` then "Deleted. The model starts again." | | `delete-data`, `privacy-status` |
| Settings | Test sounds | A row "Try it without a baby ›" that opens the samples sheet | | `open-samples-2` |
| Settings | Details | The table as now inside a disclosure | `level`, `pitch`, `dist`, `rate` | |
| Settings | About | Version from `/api/health`, "early research build, not medical advice", link to the certificate when https | | `about` |

The test-sounds sheet (`#sheet-samples`) is the single home of `#samples`
(`sample-list`, `sample-run`, `sample-status`, `sample-progress`,
`sample-stop`, `sample-note`); both "Test" buttons open it. The confirmation
panel `#feedback` lives inside `#sheet-feedback`; features.js keeps toggling
`#feedback`'s `hidden` attribute, and nav.js opens or closes the sheet when
that attribute changes (a MutationObserver, as dashboard.js already has).

## 5. Element and event contract

Ids each script reads at load; if one is missing the script throws and the
page is dead. Every one of these stays, with the same element type.

| Script | Ids and selectors it needs |
| --- | --- |
| app.js | `start`, `stop`, `status`, `crying`, `cry-hint`, `card-cry`, `need`, `need-hint`, `mood`, `stress`, `level`, `pitch`, `dist`, `rate`, `context-known`, `feedback` (with its `button[data-answer]`), `feedback-status`, `learning`, `announce`, `explain`, `keep_awake`, `wake-status`, `token-line`, `forget-token`, `age_months`, `hours_since_feed`, `hours_awake`, `hours_since_diaper`, `asleep`, `teething_or_vaccine` |
| features.js | `episodes`, `today-summary`, `age_months`, `hours_since_feed`, `hours_awake`, `hours_since_diaper`, `asleep`, `teething_or_vaccine`, `moments-status`, `.moments button[data-moment]` (fed, slept, woke, diaper), `alert_enabled`, `alert_sound`, `alert-status`, `feedback`, `feedback-episode`, `feedback-status`, `learning`, `export` |
| dashboard.js | `status-pill`, `status-word`, `#card-cry .ring` with `.ring-pulse`, `cry-arc`, `cry-pct`, `stress-bar`, `stress`, `#card-mood .scale`, `mood-marker`, `mood`, `#need-bars li[data-key]` with `.fill` and `.v`, `level-meter`, `chart`, `level-now`, `level-hint`, `chart-summary`, `stat-count`, `stat-minutes`, `stat-avg`, `episodes`, `feedback`, `age_months`, `.stepper .step[data-step]`, `.ago[data-ago]`, `.moments button` |
| samples.js | `sample-list`, `sample-note`, `sample-run`, `sample-status`, `sample-progress` (with `.progress-fill`), `sample-stop`, `start` |

Events: `bt:message` (every server message, `detail` is the JSON) and
`bt:stopped` are unchanged. New, from nav.js: `bt:tab` (`detail.tab`) when
the tab changes, `bt:sheet` (`detail.id`, `detail.open`). Globals that stay:
`window.dash`, `window.btFeed`, `AUTH_HEADERS`, `label()`, `learningText()`,
`readContext()`, `sendContext()`. New globals: `window.nav` (LAYOUT),
`window.charts` (CHARTS), `window.motion` (POLISH).

| New id | Owner | Purpose |
| --- | --- | --- |
| `tabbar`, `nav-live`, `nav-today`, `nav-baby`, `nav-settings`, `tab-live`, `tab-today`, `tab-baby`, `tab-settings`, `sidebar`, `dock` | LAYOUT | Shell |
| `sheet-episode`, `sheet-samples`, `sheet-feedback`, `sheet-confirm`, `sheet-title`, `sheet-close`, `scrim` | LAYOUT | Sheets; each sheet has a `.sheet-body` |
| `hero`, `strip`, `history`, `quick`, `open-samples`, `today-mirror` | LAYOUT | Live tab blocks |
| `chart-strip`, `chart-day`, `chart-reasons`, `chart-intensity`, `chart-week`, `episode-detail` | CHARTS (LAYOUT places the empty `<div>`s) | Chart containers; CHARTS creates the canvas, caption and legend inside |
| `mood-pill`, `need-why`, `learning-short`, `baby_name`, `learning-ring`, `learning-arc`, `learning-count`, `context-list`, `delete-data`, `privacy-status`, `open-samples-2`, `about` | POLISH | Hero pill, Baby and Settings content |

## 6. Visual language

### Colour tokens (tokens.css, POLISH)

Light surfaces: page `#ECFEFF`, card `#FFFFFF`, tile `#E8F1F6`, nav and
sheet `#FFFFFF`, scrim `rgba(11,29,36,0.45)`. Dark surfaces: page `#0B1D24`,
card `#122A33`, tile `#183641`, nav and sheet `#0F252E`, scrim
`rgba(0,0,0,0.55)`. Ratios computed on 28 December 2026 (page / card /
tile); every text token clears 4.5:1 and every chart token 3:1 on all three.

| Token | Light | Ratio | Dark | Ratio | Use |
| --- | --- | --- | --- | --- | --- |
| `--fg` | `#164E63` | 8.76 / 9.11 / 7.96 | `#E3F4F8` | 15.27 / 13.21 / 11.30 | Text |
| `--fg-2` | `#3B6E80` | 5.41 / 5.63 / 4.92 | `#A7C9D4` | 9.83 / 8.51 / 7.27 | Secondary text, captions |
| `--primary-text` | `#0E7490` | 5.15 / 5.36 / 4.68 | `#5CD3EA` | 9.84 / 8.51 / 7.28 | Links, button text, active tab |
| `--primary` | `#0891B2` | 3.54 / 3.68 / 3.22 | `#22B8D6` | 7.32 / 6.33 / 5.41 | Rings, bars, focus (non-text) |
| `--primary-fill` / `--on-primary` | `#0E7490` / `#FFFFFF` | 5.36 | `#22B8D6` / `#06303B` | 5.96 | Start button |
| `--calm` / `--calm-text` | `#059669` / `#047857` | 3.62 / 5.27 | `#34D399` / `#5EEAB4` | 8.99 / 11.44 | Mood calm, confirmed tick |
| `--fussy` / `--fussy-text` | `#B45309` / `#92400E` | 4.83 / 6.82 | `#FBBF24` / `#FCD34D` | 10.35 / 11.98 | Mood fussy, connecting |
| `--distressed` / `--distressed-text` | `#DC2626` / `#B91C1C` | 4.64 / 6.22 | `#F87171` / `#FCA5A5` | 6.25 / 9.10 | Mood distressed, problem, delete |
| `--border`, `--line` | `#A5F3FC`, `#CDEFF6` | | `#1F4A58`, `#1A3D49` | | Borders, gridlines |
| `--ring` | `#0891B2` | 3.54 | `#67E8F9` | 11.92 | Focus outline |

`--accent`, `--amber`, `--red` and their `-text` pairs stay as aliases of
calm, fussy and distressed so style.css keeps working.

### Chart palette (colour plus pattern plus point shape)

Adjacent hues are close in luminance (1.1 to 1.8:1 between neighbours), so
colour is never the only cue: each reason has a canvas pattern for fills and
a point style for lines; the legend shows all three.

| Reason | Light | Dark | Pattern (fill) | Point style |
| --- | --- | --- | --- | --- |
| Hungry | `#0E7490` | `#22B8D6` | solid | circle |
| Tired | `#6D28D9` | `#C4B5FD` | diagonal stripes 45° | triangle |
| Discomfort | `#B45309` | `#FBBF24` | dots | rect |
| Pain | `#BE123C` | `#FB7185` | crosshatch | rectRot |
| Burping | `#475569` | `#CBD5E1` | horizontal lines | cross |
| Wants company | `#166534` | `#4ADE80` | vertical lines | star |
| Guessed, not confirmed | same hue at 45 % alpha | same | the reason's pattern over the lighter fill | hollow |
| Mood calm / fussy / distressed | `--calm` / `--fussy` / `--distressed` | | solid | circle / rect / rectRot |
| Intensity line | `--fg` dashed | | | |
| Future time, no data | `--muted` tile colour | | | |

Light ratios on card: 5.36, 7.10, 5.02, 6.29, 7.58, 6.2; dark on card:
6.33, 8.10, 8.96, 5.55, 10.07, 8.58. The patterns are built once per theme
by `charts.js` (`CanvasPattern` 8 px tiles) and exposed as
`window.charts.pattern(reason)` for the Baby tab legend.

### Type, spacing, radius, elevation, icons

| Scale | Values |
| --- | --- |
| Type (Atkinson Hyperlegible, self-hosted) | display 2.5 rem 700 (ring verdict, hero name); number 2 rem 700 tabular; h1 1.5 rem; h2 1.125 rem; body 1 rem; caption 1 rem `--fg-2`. Nothing under 1 rem. Line height 1.5, headings 1.2 |
| Spacing | 4, 8, 12, 16, 24, 32 px; card padding 16; grid gap 12 on phones, 16 on laptops; tab bar 56 px plus `env(safe-area-inset-bottom)` |
| Radius | 8 inputs and small buttons; 12 tiles; 16 cards (`--radius`); 24 sheet top corners; 999 pills |
| Elevation | 0 flat sections (Baby, Settings cards on the page colour); 1 cards `0 1px 2px rgba(22,78,99,.08)`; 2 sheet `0 -8px 24px rgba(22,78,99,.18)`; 3 tab bar and dock `0 -1px 0 var(--border)`. Dark: no shadows, borders only |
| Icons | `icons.svg` (POLISH), Lucide-style, 24 viewBox, stroke 1.75, round caps and joins, `currentColor`. Names: `i-ear`, `i-clock`, `i-baby`, `i-settings`, `i-mic`, `i-stop`, `i-play`, `i-send`, `i-plus`, `i-minus`, `i-download`, `i-bell`, `i-phone`, `i-sound`, `i-check`, `i-bottle` (fed), `i-moon` (slept), `i-sun` (woke), `i-diaper`, `i-trash`, `i-chevron`, `i-back`, `i-x`, `i-info`, `i-shield`. Used as `<svg class="icon"><use href="icons.svg#i-bell"/></svg>`; the service worker caches `icons.svg` with the shell |

### Motion (GSAP vendored; motion.js, POLISH)

| Motion | Duration and ease | Reduced motion |
| --- | --- | --- |
| Values (counters, arcs, bars) | 350 to 400 ms `power2.out` (as now) | 0, jump |
| Tab switch | Outgoing panel 120 ms fade, incoming 200 ms fade and 8 px rise; the tab icon scales 1 to 1.12 to 1 over 200 ms | Instant swap |
| Sheet | In 320 ms `power3.out` from 100 % translateY, scrim 200 ms; out 220 ms `power2.in` | Instant show and hide |
| Chart draw | Chart.js animation 400 ms `easeOutQuart` on first draw; updates 250 ms; `animation: false` under reduced motion | Off |
| Cry pulse | 1.4 s loop, the only repeating animation | A still ring at 50 % |
| Quick-action tap | Tile scales to 0.97 and back over 150 ms; the tick fades in 200 ms | Tick only |
| Stagger | Episode rows and list items 40 ms apart, 12 at most | None |

`window.motion = { reduced, tween(target, vars, seconds), stagger(nodes) }`
wraps GSAP and falls back to setting end values, like dashboard.js's
`tween`; nav.js and charts.js call it so the whole page follows one rule.

### Empty states and first-run wording

| Where | Text |
| --- | --- |
| Live, before the first Start | The explanation paragraph (as now), then under the hero: "Press Start and keep the phone within a few metres of your baby." |
| Live hero, quiet | Ring "No", "Quiet, nothing to judge"; intensity "0"; mood "Calm"; best guess "Shown while a cry is heard" |
| Today, no cries | Tiles at 0; "No cries yet today."; every chart draws its axes with the empty caption from section 3 |
| Today, server restarted | Weekly card caption "Since the server started at 09:40 today. Days fill in as they pass." |
| Baby, no confirmations | Ring empty, "0 of 20", "Answer the question after a cry; from 20 answers the guess is learnt from your baby. Expect about 40 percent right then (33 by chance)." |
| Baby, no moments | Each row "not logged"; "Tap Fed, Slept, Woke or Diaper on Live when it happens." |
| Settings, no samples | "No sample sounds on this server." |
| Episode sheet, no answer | "What did your baby want?" with the seven buttons; when the socket is closed: "Start listening to answer." |

### Honesty rules

| Rule | Where it shows |
| --- | --- |
| The reason is a best guess, with a percent, until 20 confirmations; after that "about 40 percent right, 33 by chance" | Hero best guess, Baby learning ring, episode sheet |
| Intensity is how the cry sounds, not pain | Intensity arc hint, intensity chart caption, episode sheet |
| Guessed reasons in the donut are hatched and lighter, confirmed are solid; the centre counts only confirmed | Today reasons |
| History is this server process only; the weekly card says since when | Today weekly card |
| Audio is never stored; a confirmation stores the last seconds of that cry only | Settings privacy, confirmation sheet |
| Not medical advice | About, footer, first-run paragraph |

## 7. Charts: library and per-chart options

Decision: Chart.js 4.6.4 (MIT), vendored at
`app/frontend/vendor/chart.umd.js` (225 KB, one file, no build, no CDN), for
the five Today charts. The level meter and the 30 s chart stay plain canvas
in dashboard.js: they redraw once a second with a custom slide and need no
tooltip; Chart.js would redraw the whole scale each second for nothing.
The crying ring, intensity arc and learning ring stay SVG: they are one
value each and GSAP already animates them. Chart.js earns its place where
the parent hovers or taps: tooltips, hit-testing on touch, legends, patterns
and a second axis come free, and the file is smaller than writing and
testing those by hand.

Global defaults set once in charts.js: `Chart.defaults.font.family` the
page font, `font.size` 16, `color` `--fg-2`, `borderColor` `--line`;
`responsive: true`, `maintainAspectRatio: false` (each container has a fixed
height: strip 56 px, day 180 px, reasons 220 px, intensity 180 px, week
180 px); `events` include `touchstart`; `interaction.mode` as below;
`plugins.legend` off (the caption and the HTML legend replace it);
`plugins.tooltip` styled with the tokens (card background, `--fg` text,
`--border` border, 12 px radius, 16 px font); `animation` 400 ms
`easeOutQuart`, `false` under reduced motion; the theme is re-read on
`prefers-color-scheme` change and every chart is updated.

| Container | `type` | Data and options | Tap |
| --- | --- | --- | --- |
| `chart-strip` | `bar`, `indexAxis: 'y'`, one category "Today" | Floating bars: one dataset per mood, `data: [[startHour, endHour], …]` with `minBarLength: 3`, `barPercentage: 1`, `categoryPercentage: 1`, `backgroundColor` pattern by mood; x scale `linear` 0 to 24 with ticks every 6 h; a background dataset `[[now, 24]]` in `--muted` for the time to come; `interaction.mode: 'nearest'`, `intersect: true` | `onClick` → `nav.openSheet('sheet-episode')` with that episode |
| `chart-day` | `bar` | Labels 0 to 23, `data` cries per hour from `/api/today.hours` (the minutes go in the tooltip and the caption), `backgroundColor` by the hour's strongest mood, `borderColor` `--primary` 2 px on the current hour; y `beginAtZero`, integer ticks, title "cries"; `interaction.mode: 'index'`, `intersect: false` so a tap anywhere in the column hits | `onClick` → sheet with the hour's list |
| `chart-reasons` | `doughnut`, `cutout: '68%'` | Labels the six reasons; one dataset with 12 values: confirmed per reason then guessed per reason, `backgroundColor` the solid pattern for the first six and the hatched for the last six; zero values hidden; centre text drawn by a small plugin (`afterDraw`) "4 confirmed"; `interaction.mode: 'point'` | `onClick` → sheet with the cries of that reason |
| `chart-intensity` | `line`, `showLine: true` | `parsing: false`, points `{x: hourDecimal, y: peak_stress}` with `pointStyle` by mood, `pointRadius` 6 (hit radius 14), `borderColor` `--fg`, `borderDash [6,4]`, `tension 0`; x `linear` 0 to 24; y 0 to 100 with a 50 guide via a `annotation`-free second dataset of two points `[0,50],[24,50]` in `--line`; `interaction.mode: 'nearest'` | `onClick` → sheet with that cry |
| `chart-week` | `bar` with a `line` dataset | Labels seven weekday names ending today; bars cries per day (`--primary`), line minutes (`--fg-2`, `yAxisID: 'minutes'`, right axis); today outlined 2 px; `interaction.mode: 'index'` | `onClick` → caption shows that day's numbers |

Captions (`<p class="hint chart-caption">`) are written on every update,
e.g. "4 cries today, most between 09:00 and 10:00. Peak intensity 57 at
09:46." The HTML legend under the donut lists reason, swatch with pattern,
confirmed count, guessed count.

### Backend (CHARTS): `app/backend/babytranslator/stats.py`

Pure functions over `EpisodeStore` output (`today(day)` returns dicts with
`start`, `end`, `duration_s`, `peak_stress`, `mean_stress`, `mood`, `need`,
`need_conf`, `confirmed`, `context`) and `FeedbackStore.records(day)`.

| Endpoint | Returns |
| --- | --- |
| `GET /api/today` (guarded like `/api/episodes`) | `{"day", "started": iso of process start, "now": iso, "summary": {count, crying_minutes, avg_stress}, "hours": [{"hour": 0..23, "count", "minutes", "peak", "mood"}] (24 entries, mood the strongest seen or null), "reasons": {"confirmed": {reason: n}, "guessed": {reason: n}} (guessed counts episodes without an answer by their `need`, null need skipped), "episodes": [{"id", "start", "end", "start_h", "end_h", "duration_s", "peak_stress", "mean_stress", "mood", "need", "need_conf", "confirmed", "context"}] newest first}` |
| `GET /api/week` | `{"started", "days": [{"day": "2026-12-22", "weekday": "Mon", "count", "minutes", "avg_stress"}]}` seven entries ending today, zeros for days without episodes or before `started` with `"before_start": true` |

Functions: `hours_of(episodes, day) -> list[dict]`, `reasons_of(episodes)
-> dict`, `week_of(store, today, days=7) -> list[dict]`, `hour_decimal(iso)
-> float` (local time; a cry crossing midnight is clipped to the day it
started). An episode that spans two hour bins is split by seconds. Tests in
`tests/test_stats.py`: an empty day; one cry at 09:46 of 8 s lands in hour 9
with 0.1 min; a cry from 09:59:50 to 10:00:10 splits 10 s and 10 s; a
confirmed cry counts in `confirmed` and not in `guessed`; an unconfirmed cry
with `need: null` counts nowhere; the week has seven days ending today and
marks days before the start; the routes answer 200 with the keys above and
401 with a bad token (reuse `tests/test_server.py` fixtures).

## 8. Component inventory

| Component | Class | Owner | Notes |
| --- | --- | --- | --- |
| Tab bar, sidebar | `.tabbar`, `.sidebar`, `.tab[aria-selected]` | LAYOUT | `role="tablist"`, buttons `role="tab"`, panels `role="tabpanel"`; arrow keys move between tabs |
| Dock | `.dock`, `.dock.compact` | LAYOUT | Holds `.controls` (`#start`, `#stop`) and `#status-pill` on phones |
| Panel | `.panel`, `.panel-grid` | LAYOUT | Two columns at 960 px: `minmax(0,7fr) minmax(0,5fr)` |
| Sheet | `.sheet`, `.sheet-head`, `.sheet-body`, `.scrim` | LAYOUT | `role="dialog"`, `aria-modal`, `aria-labelledby="sheet-title"` |
| Card | `.card`, `.card.raised`, `.card.flat` | POLISH (style.css) | 16 px radius, padding 16 |
| Hero | `.hero`, `.hero-dials`, `.hero-guess` | LAYOUT places, POLISH styles | |
| Ring, arc, scale, bars | as now | dashboard.js, unchanged | |
| Mood pill | `.pill.mood[data-mood]` | POLISH | Word plus shape |
| Stat tile | `.stat` | existing | |
| Quick tile | `.moments button` | POLISH styles | Icon 28 px, verb 700, ago line |
| Chart card | `.chart-card`, `.chart-box` (relative, fixed height), `.chart-caption`, `.chart-legend` | CHARTS | |
| Episode row | `.episodes li` | features.js builds, CHARTS adds tap | |
| Switch, stepper, number input | as now | existing | |
| Learning ring | `.ring.learning` | POLISH | Same SVG as the crying ring |
| Context row | `.context-row` | POLISH | Icon, label, ago |
| Empty state | `.empty` | POLISH | Icon 32 px, one sentence, optional button |
| Toast | `.toast` | POLISH | 3 s, bottom above the dock: "Saved", "Deleted" |

## 9. File ownership for the three build agents

| Agent | Owns (creates or edits) | Must not touch | Provides for the others |
| --- | --- | --- | --- |
| LAYOUT | `app/frontend/index.html`, `app/frontend/nav.js`, `app/frontend/layout.css`, `app/frontend/sw.js` (add the new files to the shell cache), `docs/USABILITY.md` (a Round 3 layout section) | `style.css`, `dashboard.js`, `app.js`, `features.js`, `samples.js`, anything in `app/backend` | The page skeleton with every id in section 5; empty containers `chart-strip`, `chart-day`, `chart-reasons`, `chart-intensity`, `chart-week`, `episode-detail`; the Baby and Settings markup pasted from section 4 inside `<!-- polish:baby -->` and `<!-- polish:settings -->` markers; `window.nav = { go(tab), current(), openSheet(id, {title, back}), closeSheet(), on(event, fn) }`; `#today-mirror` (a `<p>` nav.js keeps equal to `#today-summary` by MutationObserver) |
| CHARTS | `app/frontend/charts.js`, `app/frontend/charts.css`, `app/frontend/vendor/chart.umd.js` (plus `vendor/LICENSE-chart.txt`), `app/backend/babytranslator/stats.py`, `tests/test_stats.py`, `app/backend/babytranslator/server.py` (only the two new routes and their import), `docs/ARCHITECTURE.md` (the two endpoint rows) | `index.html` beyond the five containers it fills, `style.css`, `nav.js` | `window.charts = { refresh(), pattern(reason), theme() }`; refreshes on `bt:message` with `episodes` or `feedback`, on `bt:tab` to `today`, and every 60 s while Today is visible |
| POLISH | `app/frontend/tokens.css` (the `:root` blocks move here from `style.css`), `app/frontend/style.css` (components, hero, pill, tiles, empty states, toast), `app/frontend/motion.js`, `app/frontend/icons.svg`, `app/frontend/baby.js` (name, learning ring, context list, delete-data flow, About), the text inside the `polish:baby` and `polish:settings` markers after LAYOUT's first commit, `docs/design/TOKENS.md` (final ratios) | `index.html` outside the markers, `nav.js`, `charts.js`, `dashboard.js` | `window.motion`; the icon names in section 6; the tokens every stylesheet uses |

Script order in index.html: `vendor/gsap.min.js`, `vendor/chart.umd.js`,
`motion.js`, `dashboard.js`, `app.js`, `features.js`, `samples.js`,
`nav.js`, `charts.js`, `baby.js`. Stylesheet order: `tokens.css`,
`style.css`, `layout.css`, `charts.css`.

Sequencing: LAYOUT commits the skeleton (every id, empty containers, the
markers, the script and style links, even if `layout.css` is rough) as its
first commit within the first hour; CHARTS and POLISH start from the spec
and rebase on that commit. Each agent works on its own branch from
`round3/design` (`round3/layout`, `round3/charts`, `round3/polish`) and the
merge is done in that order. A build agent that needs a change in another
agent's file writes the request in its final report instead of editing.

## 10. Acceptance checklist

| Check | How |
| --- | --- |
| Phone 375 × 667 and 390 × 844, one-handed | Every tab reachable with the thumb; Start 52 px in the dock; no control above 60 % of the height is needed during a cry |
| Laptop 1280 × 800 | Sidebar plus two columns on Live and Today; nothing below the fold on Live except the quick actions' second row |
| Dark mode | Every token pair in section 6 at or above its ratio; charts re-read the theme on change |
| Reduced motion | Every tween at 0, Chart.js `animation: false`, the pulse still, sheets instant |
| Targets | Every button, tab, tile, row and chart hit area at least 44 × 44 px (chart hit radius 14 px on points, full column on bars) |
| Contrast | 4.5:1 for text, 3:1 for rings, bars, segments, focus ring; measured from the final tokens and written to `docs/design/TOKENS.md` |
| No overflow | No horizontal scroll at 375, 390, 412, 760, 960, 1280 px, light and dark, idle and crying, with the longest names ("Wants company", "Teething or vaccination today") |
| Contract | Every id in section 5 present once; a page with `chart.umd.js` blocked still runs (charts show their captions and empty states) |
| Screen reader | Tabs and sheets announce; one live region (`#announce`); every chart has its caption; the donut legend is an HTML list |
| Tests | `pytest` green including `tests/test_stats.py`; `python -m pyflakes` clean on `stats.py` |
| Honesty | The six rules in section 6 visible on screen in the final screenshots |
| Screenshots | `docs/screenshots/r3-*.png` at 390 and 1280, light and dark, Live and Today, idle and crying, plus the episode sheet |

## 11. Reference sketches

### Live, phone (390 px)

```
┌──────────────────────────────────────┐
│ ◠ Baby Translator        ● Listening │
│ Listening. Keep the phone near…      │
├──────────────────────────────────────┤
│ ┌──────────────────────────────────┐ │
│ │  Is Mina crying?    Intensity    │ │
│ │   ╭───────╮        ╭─────╮       │ │
│ │  │  Yes   │       │  52  │       │ │
│ │  │  90%   │       ╰─/100─╯       │ │
│ │   ╰───────╯                      │ │
│ │  ■ Fussy  ●━━━━━◉━━━━━◆          │ │
│ │                                  │ │
│ │  Best guess  Hungry              │ │
│ │  62% sure, from the sound and    │ │
│ │  what you entered     Why? ▾     │ │
│ └──────────────────────────────────┘ │
│ ┌ Listening ──────────── -11 dBFS ─┐ │
│ │ ┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄▌▌▌▌▌▌  │ │
│ └──────────────────────────────────┘ │
│ ┌ Last 30 seconds ─────────────────┐ │
│ │        ╱╲    ___╱‾‾‾╲            │ │
│ │ ______╱  ╲__╱         ╲_         │ │
│ └──────────────────────────────────┘ │
│ ┌──────┐ ┌──────┐ ┌──────┐ ┌──────┐ │
│ │🍼Fed │ │☾Slept│ │☼Woke │ │▣Diap.│ │
│ │2.5 h │ │  —   │ │40 min│ │1.2 h │ │
│ └──────┘ └──────┘ └──────┘ └──────┘ │
│        [ Test with a sample ]        │
├──────────────────────────────────────┤
│ [ 🎤 Start listening ]  [ ■ Stop ]   │  dock
├──────────────────────────────────────┤
│  ◉ Live   ◷ Today   ☺ Baby   ⚙ Set. │  tab bar
└──────────────────────────────────────┘
```

### Today, phone (390 px)

```
┌──────────────────────────────────────┐
│ Today                    Sun 28 Dec  │
├──────────────────────────────────────┤
│ ┌──────┐ ┌──────┐ ┌──────────────┐   │
│ │  4   │ │ 0.4  │ │     56       │   │
│ │cries │ │ min  │ │avg intensity │   │
│ └──────┘ └──────┘ └──────────────┘   │
│ Today: 4 cries, 0.4 min in all…      │
│ ┌ Day ────────────────────────────┐  │
│ │ 0   6     12    18      24      │  │
│ │ ░░░░░░░░░▌▌▐░░░░▒▒▒▒▒▒▒▒▒▒▒▒▒▒ │  │ strip: blocks = cries, ▒ = to come
│ └─────────────────────────────────┘  │
│ ┌ Cries by hour ──────────────────┐  │
│ │        ▄                        │  │
│ │        █ ▄                      │  │
│ │ ▁▁▁▁▁▁▁█▁█▁▁▁▁▁▁▁▁▁▁▁▁▁         │  │ tap a bar → sheet
│ │ 0      9 10          18      23 │  │
│ └─────────────────────────────────┘  │
│ ┌ Reasons ──────┐ ┌ Intensity ────┐  │
│ │   ╭────╮      │ │ 100           │  │
│ │  ╱ 4   ╲ ▦ H3 │ │  ◆  ■         │  │
│ │ │confrm│ ▩ T1 │ │ ─●──────●──── │  │
│ │  ╲____╱  ▤ D0 │ │ 0   9  12  18 │  │
│ └───────────────┘ └───────────────┘  │
│ ┌ This week ──────────────────────┐  │
│ │ ▁ ▃ ▂ ▅ ▂ ▁ █   ─ minutes       │  │
│ │ M T W T F S S   since 09:40     │  │
│ └─────────────────────────────────┘  │
│ ┌ All cries ──────────────────────┐  │
│ │ ● 09:46  8 s   peak ━━━━ 57   › │  │
│ │ ● 09:45  8 s   peak ━━━━ 57   › │  │
│ └─────────────────────────────────┘  │
│        [ ⤓ Download today as CSV ]   │
├──────────────────────────────────────┤
│ ● Listening                 [ ■ ]    │  compact dock
├──────────────────────────────────────┤
│  ◉ Live   ◷ Today   ☺ Baby   ⚙ Set. │
└──────────────────────────────────────┘
```

### Live, laptop (1280 px)

```
┌────────────┬──────────────────────────────────────────────────────────────┐
│ ◠ Baby     │ ┌──────────────────────────────────────┐ ┌──────────────────┐│
│ Translator │ │ Is Mina crying?     Cry intensity    │ │ Quick actions    ││
│            │ │  ╭───────╮           ╭─────╮         │ │ ┌──────┐┌──────┐ ││
│ ● Listening│ │ │  Yes   │          │  52  │         │ │ │🍼Fed ││☾Slept│ ││
│ [🎤 Start] │ │ │  90%   │          ╰─/100─╯         │ │ │2.5 h ││  —   │ ││
│ [■ Stop ]  │ │  ╰───────╯                           │ │ └──────┘└──────┘ ││
│            │ │  ■ Fussy  ●━━━━◉━━━━◆                │ │ ┌──────┐┌──────┐ ││
│ ◉ Live     │ │                                      │ │ │☼Woke ││▣Diap.│ ││
│ ◷ Today    │ │ Best guess  Hungry  62% sure         │ │ │40 min││1.2 h │ ││
│ ☺ Baby     │ │ Why? ▾  Hungry ━━━━━━━ 62%           │ │ └──────┘└──────┘ ││
│ ⚙ Settings │ │         Tired  ━━━ 18% …             │ │ Fed 09:12 · …    ││
│            │ └──────────────────────────────────────┘ └──────────────────┘│
│            │ ┌ Listening ──────────────── -11 dBFS ─┐ ┌ Today ───────────┐│
│            │ │ ┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄▌▌▌▌▌▌    │ │ 4 cries, 0.4 min ││
│            │ └──────────────────────────────────────┘ │ peak 56 on avg   ││
│            │ ┌ Last 30 seconds ─────────────────────┐ │ ░░░░▌▌▐░░▒▒▒▒▒▒  ││
│            │ │        ╱╲    ___╱‾‾‾╲                │ │ Open Today ›     ││
│ Audio is   │ │ ______╱  ╲__╱         ╲_             │ └──────────────────┘│
│ not stored │ └──────────────────────────────────────┘ [ Test with a sample]│
└────────────┴──────────────────────────────────────────────────────────────┘
```

### Today, laptop (1280 px)

```
┌────────────┬──────────────────────────────────────────────────────────────┐
│ ◠ Baby     │ Today                                           Sun 28 Dec   │
│ Translator │ ┌──────┐ ┌──────┐ ┌──────────────┐  Today: 4 cries, 0.4 min… │
│            │ │  4   │ │ 0.4  │ │     56       │                           │
│ ● Listening│ │cries │ │ min  │ │avg intensity │                           │
│ [🎤 Start] │ └──────┘ └──────┘ └──────────────┘                           │
│ [■ Stop ]  │ ┌ Day ────────────────────────────────┐ ┌ Reasons ──────────┐│
│            │ │ 0     6      12      18       24    │ │    ╭────╮  ▦ Hungry 3││
│ ◉ Live     │ │ ░░░░░░░░░▌▌▐░░░░░▒▒▒▒▒▒▒▒▒▒▒▒▒▒▒▒  │ │   ╱  4   ╲ ▩ Tired 1 ││
│ ◷ Today    │ └─────────────────────────────────────┘ │  │confirm│ ▤ Disc. 0││
│ ☺ Baby     │ ┌ Cries by hour ──────────────────────┐ │   ╲____╱  ▥ Pain 0  ││
│ ⚙ Settings │ │         ▄                           │ │  hatched = guessed  ││
│            │ │         █ ▄                         │ └─────────────────────┘│
│            │ │ ▁▁▁▁▁▁▁▁█▁█▁▁▁▁▁▁▁▁▁▁▁▁▁            │ ┌ Intensity ──────────┐│
│            │ │ 0       9 10          18         23 │ │100  ◆ ■             ││
│            │ └─────────────────────────────────────┘ │ ─●──────●─────────  ││
│            │ ┌ This week ──────────────────────────┐ │ 0   6   12   18  24 ││
│            │ │ ▁ ▃ ▂ ▅ ▂ ▁ █    ─ minutes          │ └─────────────────────┘│
│            │ │ M T W T F S S    since 09:40 today  │ ┌ All cries ──────────┐│
│            │ └─────────────────────────────────────┘ │ ● 09:46 8 s  peak 57 ││
│ Audio is   │                                         │ ● 09:45 8 s  peak 57 ││
│ not stored │ [ ⤓ Download today as CSV ]             │ [ … ]   drawer opens →││
└────────────┴──────────────────────────────────────────────────────────────┘
```
