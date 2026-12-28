# On the phone

Round 2, phone delivery. The parent runs the page on a phone held near the
cot; the server runs on a computer in the house. What the phone browsers do
differently from desktop Chromium, what the client does about it, and what was
checked in emulation (Playwright Chromium with iPhone and Android viewports and
user agents, the laptop's own microphone) against what needs a real device
([docs/PHONE-TEST.md](PHONE-TEST.md)).

## Reaching the server

| Need | How | Checked |
| --- | --- | --- |
| https (phones give the microphone only to a secure page) | `run.py --https`: self-signed certificate for the LAN address, host name and loopback in `data/tls`, reissued when the address changes; `/baby-translator.crt` for the phone to install (README, "Trusting the certificate") | Emulated iPhone over https with the certificate ignored: page loads, token taken from the fragment, `/api/access` 200 with it and 401 without, `wss://` answers a frame, a wrong token is refused. Trusting the certificate on a real iPhone and Android is the owner's step |
| Token on an installed app | The fragment token is kept in the browser's localStorage so the home-screen app, which starts from `./`, connects; "Forget the access token" clears it | Emulation: token held after the fragment is stripped |
| Install | `manifest.webmanifest` (standalone, icons 192, 512, maskable), iOS meta tags and `apple-touch-icon`, theme colour per light and dark scheme | Emulated Android: worker active, 12 shell files cached, nothing under `/api`; offline reload shows the page; a context with workers blocked works unchanged. The install prompt itself needs a real phone |

## Audio on phone browsers

| Browser behaviour | What the client does | Checked |
| --- | --- | --- |
| iOS Safari ignores or refuses a 16 kHz AudioContext and wants the hardware rate for a microphone source | On iOS the context is opened at the default rate and `resample()` brings it to 16 kHz; elsewhere 16 kHz is tried and the default rate is the fallback when the context or the connection fails | Emulated iPhone user agent: context at 48 kHz, resampled frames, server reads the same level as the 16 kHz path (-41 dBFS both). Real Safari needs the device |
| Resampling without a low-pass aliases | Box average over `round(ratio)` samples, then linear interpolation | 1 kHz tone through 48 to 16 kHz keeps its level (0.703 of 0.707); 20 kHz content drops to 0.17 |
| iOS starts the AudioContext suspended, and suspends it again on an interruption (call, Siri, screen lock) | `resume()` inside the Start tap; any later tap resumes a suspended context; `statechange` puts "Audio paused by the phone (…). Tap anywhere to resume." in the status line | The resume inside the tap runs in emulation; a real interruption needs the device |
| The microphone track ends when the screen locks, another app takes the microphone or a call comes in | `track.onended` stops cleanly: "The phone took the microphone away (screen lock, a call or another app). Press Start to listen again." | Emulation: an `ended` event on the track gives that status, Start enabled, nothing left open |
| No AudioWorklet (old browsers) | `ScriptProcessorNode` fallback collecting 1 s windows; connected to the output because Safari only runs it then | Code path only; every emulated browser had the worklet |
| The screen locks after the phone's timeout and listening stops | Screen Wake Lock behind "Keep the screen on while listening" (Phone section), requested while listening, re-requested when the page comes back, released on Stop; the status says when the browser has no wake lock or refused it | Emulation: headless Chromium refuses the lock and the status says so. Holding the lock needs a real screen |
| Permission prompt refused, dismissed or blocked in the phone's settings | One sentence with where to turn it on (iPhone: Settings, Safari, Microphone; Android: the lock icon by the address, Permissions); busy microphone, no microphone and an insecure page have their own sentences | Wording only; the prompts need the device |
| Page in the background | Android Chrome keeps the worklet running while the microphone is on; iOS Safari suspends the context, so listening pauses until the page is back | Needs the device |

## Battery and data

| Measure | Before | Now |
| --- | --- | --- |
| Frame format | float32, 64 kB per second | int16, 32 kB per second (31 kB/s on screen), the server accepts both (`format` text frame) |
| Frame rate, sound heard | every 1 s | every 1 s |
| Frame rate, nothing over -50 dBFS for 20 s | every 1 s | every 2 s, one 2 s frame (16 kB/s); the first loud window goes out at once |
| Frame rate, page in the background | every 1 s | every 2 s |
| On screen | nothing | Details, "Sending: every 2 s (quiet for a while), 16-bit, 16 kB/s" |

The server smooths the cry decision over 3 s of audio, not 3 windows, so a 2 s
frame changes nothing in the result (tests in `tests/test_phone.py`: int16 and
float32 give the same analysis, a 2 s frame counts as 2 s of history). Battery
itself cannot be measured here; the checklist asks for the phone's own number
after 30 minutes.

## Screenshots

| File | Shows |
| --- | --- |
| [phone-section-light.png](screenshots/phone-section-light.png) | 390 px, light: Phone section, chart, Details with the Sending line, bottom bar while listening |
| [phone-section-dark.png](screenshots/phone-section-dark.png) | the same in dark mode |
