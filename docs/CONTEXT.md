# Context

The parent can tell the app a few facts: age, time since the last feed, time
awake (or asleep now), time since the last diaper change, teething or a
vaccination today. These are not rules. They are input features of the reason
model, next to the audio, and the model learns their weight from data.

## Feature vector

| Feature | Scale | Missing |
| --- | --- | --- |
| age_months | divided by 12, capped at 2 | value 0 and known flag 0 |
| hours_since_feed | divided by 6, capped at 2 | same |
| hours_awake | divided by 6, capped at 2; 0 means asleep now | same |
| hours_since_diaper | divided by 6, capped at 2 | same |
| teething_or_vaccine | 0 or 1 | |

Order and names are in `context.FEATURE_NAMES`.

## Where the labels come from

| Field | Labelled data |
| --- | --- |
| age_months | EnesBabyCries1, 677 bouts at 0.5, 1.5, 2.5 and 3.5 months |
| feed, sleep, diaper, teething | No public corpus. Parents confirm what the baby wanted in the app; each confirmation is stored with the context and the last seconds of cry audio (`feedback.py`), and the model is retrained on them |

Until a field has been trained on, it does not change the answer. The screen
still lists what the parent entered so the answer is read in context.
