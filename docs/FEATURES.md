# What the parent can do

| Feature | Where | How it works |
| --- | --- | --- |
| See whether the baby is crying, the mood and the stress level | Four cards | One analysis per second over the WebSocket |
| See a need guess, with its confidence | Need card | A personal shrunk-centroid model learnt from the parent's confirmations, used from 20 of them for at least two reasons; the line under the card says how far the learning is and what accuracy to expect (about 40 percent right, 33 by chance, measured in `research/personal-model.md`). A population model is blended in only if one has beaten chance on unseen babies; none has |
| Follow the last 30 seconds | Chart | Cry probability and stress |
| Review today's cries | Today list | Time, duration, need guess or confirmed need, stress peak, newest first. Duration runs from the first to the last second the Crying card said yes (a 10 s cry reads 10 to 12 s); the quiet gap that ends an episode is not counted |
| Read a daily summary | Today line | Number of cries, total crying minutes, average peak stress |
| Download the day | Download today as CSV | `GET /api/episodes.csv`: one row per episode and per confirmation, with the context columns |
| Tell the app about the baby | About your baby | Age, last feed, awake time, diaper change, teething; input features of the reason model |
| Log a moment with one tap | Fed now, Fell asleep now, Woke up now, Diaper changed now | Timestamps kept in the browser (localStorage); hours since each are recomputed every minute and sent when they change. Typing hours in a field sets the moment; the teething flag clears the next day |
| Be alerted when crying starts | Alerts | Opt-in, off by default. A notification when the page is in the background (needs the browser permission; without it nothing breaks), plus an optional soft two-note sound above the cry pitch range. At most one alert per 30 s |
| Keep the screen on | Phone, "Keep the screen on while listening" | Screen Wake Lock while listening, off by default; the line under it says when the browser has none or refused it |
| Forget the access token | Phone section, shown when a token is held | Removes the token this browser remembered from the `#token=…` link |
| See what the phone is sending | Details, "Sending" | Window length, sample format and data rate; every 2 s when quiet for 20 s or in the background |
| Teach the model | What did your baby want? | Appears when a cry has ended, names that cry (time, duration), and hides after the answer or after two minutes. The answer is stored with the episode id, the context at the time and the last seconds of that cry; confirmations persist across server restarts and the model refits from them at start |
| Take back a wrong tap | Undo last answer | Shown for 20 s after an answer; removes the newest confirmation (record and clip), clears that cry's answer in the Today list and refits the model (`DELETE /api/feedback/last`) |

Episodes and the summary are kept in memory for the current server process and reload with the page. They are shared by every client of the same server, so a household server shows the same Today list on every phone; context numbers are checked on the server (finite, age 0 to 36 months, hours 0 to 48) before they enter an episode.
