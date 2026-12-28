"""Parent-supplied context as input features for the learned reason model.

Nothing here weighs the context by hand. The fields are turned into a fixed
numeric vector (with a missing flag per field) that the reason model receives
next to the audio. How much each field matters is learnt from data: age comes
labelled with the EnesBabyCries1 corpus, the rest from parents confirming what
their baby wanted (see feedback.py). Until a model has been trained on a field,
that field changes nothing.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

REASONS = ("hungry", "tired", "discomfort", "pain", "burping", "lonely")

FIELDS = ("age_months", "hours_since_feed", "hours_awake", "hours_since_diaper")
SCALE = {"age_months": 12.0, "hours_since_feed": 6.0, "hours_awake": 6.0, "hours_since_diaper": 6.0}
LIMIT = {"age_months": 36.0, "hours_since_feed": 48.0, "hours_awake": 48.0, "hours_since_diaper": 48.0}
FEATURE_NAMES = tuple(f for name in FIELDS for f in (name, f"{name}_known")) + ("teething_or_vaccine",)


@dataclass
class Context:
    age_months: float | None = None
    hours_since_feed: float | None = None
    hours_awake: float | None = None          # 0 when the baby is asleep now
    hours_since_diaper: float | None = None
    teething_or_vaccine: bool = False

    @classmethod
    def from_dict(cls, d: dict) -> "Context":
        def num(key: str) -> float | None:
            """A finite number clamped to the field's range; anything else is unknown."""
            v = d.get(key)
            try:
                f = None if v in (None, "") else float(v)
            except (TypeError, ValueError):
                return None
            if f is None or not math.isfinite(f):
                return None
            return min(LIMIT[key], max(0.0, f))
        return cls(
            age_months=num("age_months"),
            hours_since_feed=num("hours_since_feed"),
            hours_awake=num("hours_awake"),
            hours_since_diaper=num("hours_since_diaper"),
            teething_or_vaccine=bool(d.get("teething_or_vaccine", False)),
        )

    def is_empty(self) -> bool:
        return all(getattr(self, f) is None for f in FIELDS) and not self.teething_or_vaccine

    def to_dict(self) -> dict:
        return {f: getattr(self, f) for f in FIELDS} | {"teething_or_vaccine": self.teething_or_vaccine}

    def features(self) -> np.ndarray:
        """Vector in FEATURE_NAMES order: value scaled to about 0..1 and a known flag."""
        out: list[float] = []
        for name in FIELDS:
            v = getattr(self, name)
            out.append(0.0 if v is None else min(v / SCALE[name], 2.0))
            out.append(0.0 if v is None else 1.0)
        out.append(1.0 if self.teething_or_vaccine else 0.0)
        return np.asarray(out, dtype=np.float32)

    def known(self) -> list[str]:
        """Human-readable list of what the parent told us, for the screen."""
        items = []
        if self.age_months is not None:
            items.append(f"{self.age_months:g} months old")
        if self.hours_since_feed is not None:
            items.append(f"{_hours(self.hours_since_feed)} since the last feed")
        if self.hours_awake is not None:
            items.append("asleep now" if self.hours_awake == 0 else f"awake for {_hours(self.hours_awake)}")
        if self.hours_since_diaper is not None:
            items.append(f"{_hours(self.hours_since_diaper)} since the last diaper change")
        if self.teething_or_vaccine:
            items.append("teething or vaccination today")
        return items


def _hours(h: float) -> str:
    if h < 1:
        return f"{int(round(h * 60))} min"
    return f"{h:.0f} h" if abs(h - round(h)) < 0.05 else f"{h:.1f} h"
