# First run on a phone: the checklist

There is no phone in the development setup, so this is the owner's test. It
takes about 40 minutes, most of it waiting. Report the table at the end.

## 1. Start the server

On the computer, in the repository, with the phone on the same Wi-Fi:

```bash
cd app/backend
BT_DETECTOR=clap BT_TOKEN=<a long random string> .venv/Scripts/python.exe run.py --https
```

| Expect in the terminal | If not |
| --- | --- |
| `Open on the phone:  https://10.0.0.x:8000/#token=…` | "Refusing to listen…": BT_TOKEN is empty |
| A QR code | "install the qrcode package": `uv pip install --python .venv/Scripts/python.exe cryptography qrcode` |
| `Certificate to install on the phone once:  https://10.0.0.x:8000/baby-translator.crt` | `--https` needs the cryptography package, same command |
| `detector ready: ClapDetector` within about a minute | The weights are missing: README, "How to run" |

`--https` binds to every interface; the firewall may ask once to allow Python.

## 2. Trust the certificate and open the page

| Step | iPhone | Android |
| --- | --- | --- |
| Certificate | README, "Trusting the certificate": download, install the profile, enable full trust | README: download, install as CA certificate under Encryption & credentials |
| Open | Scan the QR code with the Camera app | Scan it with the camera or Google Lens |
| Expect | The page with a lock in the address bar and no warning; the address bar shows no `#token=` | Same; a "Network may be monitored" notice is normal |
| Install (optional) | Share, Add to Home Screen | Menu, Add to Home screen |

If the page warns about the certificate, go back to the certificate step; a
page opened through "visit anyway" may load but fail to connect on iPhone.

## 3. Microphone

| Step | Expect |
| --- | --- |
| Tap Start listening | The browser asks for the microphone; allow |
| Status line, in order | Asking for the microphone… / Connecting to the analysis server… / Connected. Loading the model… / Listening. Keep the phone within a few metres of your baby. |
| Crying card, quiet room | No, "Quiet, nothing to judge" (level under -50 dBFS in Details) |
| Details, Sending | every 1 s, 16-bit, 31 kB/s; after 20 quiet seconds: every 2 s (quiet for a while), 16 kB/s |
| Phone section | Keep the screen on: tick it; the line should say "On. The screen stays on while listening…". Note if it says not available or refused |

Write down the exact status text if anything else appears. Refused by
mistake: iPhone Settings, Safari, Microphone; Android: the lock icon by the
address, Permissions.

## 4. The three checks

Put the phone about 1 m from the sound source. Each check lasts 60 s.

| Check | Source | Expect |
| --- | --- | --- |
| A. Cry | A recorded baby cry played from another phone at a normal speaker volume | Crying: Yes within 3 s of the cry starting, "xx% likely a cry"; Cry intensity rises; the Today line shows "Crying now"; when the clip stops, Crying: No within about 5 s, and "What did your baby want?" appears |
| B. Vacuum cleaner | Run it in the same room | Crying stays No ("Sound, but not a cry"); note the highest cry percentage seen |
| C. Speech | Two people talking normally near the phone, some laughter | Crying stays No; note the highest percentage |

| D. Speakers | Settings, Test sounds, "Try it without a baby", then Play on Baby cry 1 (the phone's own speaker; nothing is sent to the app) | The line "Playing Baby cry 1 through the speakers, 3 s" with the bar filling, the cry audible from the phone, then "Played Baby cry 1, 3 s"; with listening on, Crying goes to Yes. A red line "The browser blocked the sound" means the browser refused autoplay: tap Play again and note it. This is the one check that cannot run in emulation, so it is yours |

Then, with check A still available:

| Check | Expect |
| --- | --- |
| Screen off | Press the side button to lock the phone during the cry, 20 s, unlock. Note whether the status says the phone took the microphone away, or whether listening carried on (Keep the screen on ticked: it should not lock at all) |
| Background | Switch to another app for 20 s during the cry, come back. Note the status and whether Sending read "page in the background" |
| Installed app | Open from the home screen, tap Start: does it connect without the `#token` link? Does it ask for the microphone again? |

## 5. Battery

Leave the phone listening in the quiet room, screen on (Keep the screen on
ticked), unplugged, for 30 minutes. Note the battery percentage before and
after.

## 6. Report

| Item | Fill in |
| --- | --- |
| Phone and OS version | |
| Browser (Safari / Chrome) and installed app yes/no | |
| Certificate step worked first time (yes / no, where it stuck) | |
| Status texts seen, in order | |
| A. Cry: seconds to Yes, highest %, seconds back to No, panel appeared | |
| B. Vacuum: highest % | |
| C. Speech: highest % | |
| D. Speakers: played / blocked, the text seen | |
| Screen off: what happened | |
| Background: what happened | |
| Battery before and after 30 min | |
| Anything that read wrong or was too small to tap | |

Screenshots of the page during check A and of any unexpected status are
welcome. Nothing in the report contains audio; the server stores none.
