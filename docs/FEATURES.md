# What the parent can do

| Feature | Where | How it works |
| --- | --- | --- |
| See whether the baby is crying, the mood and the stress level | Four cards | One analysis per second over the WebSocket |
| See a need guess, with its confidence | Need card | Population model plus a personal model learnt from confirmations |
| Follow the last 30 seconds | Chart | Cry probability and stress |
| Review today's cries | Today list | Time, duration, need guess or confirmed need, stress peak, newest first |
| Read a daily summary | Today line | Number of cries, total crying minutes, average peak stress |
| Tell the app about the baby | About your baby | Age, last feed, awake time, diaper change, teething; input features of the reason model |
| Teach the model | What did your baby want? | One tap stores the answer with the context and the last seconds of the cry |

Episodes and the summary are kept for the current server process and reload with the page.
