"""Sample sounds for testing the app without a baby.

The clips are the detector's regression fixtures: three-second ESC-10 excerpts
(CC BY 3.0 and CC0, credits in tests/fixtures/README.md), 16 kHz mono. They are
listed by GET /api/samples and served under /samples/<file>.
"""

from __future__ import annotations

import re
from pathlib import Path

FIXTURES = Path(__file__).resolve().parents[3] / "tests" / "fixtures"
SAFE_NAME = re.compile(r"^[A-Za-z0-9_-]+\.wav$")

LABELS = {
    "cry_crying_baby_187207": "Baby cry 1",
    "cry_crying_baby_211527": "Baby cry 2 (newborn)",
    "cry_crying_baby_22694": "Baby cry 3",
    "cry_crying_baby_60997": "Baby cry 4 (small room)",
    "not_dog_100032": "Dog barking",
    "not_rain_17367": "Rain",
    "not_sneezing_26143": "Sneezing",
    "not_clock_tick_21934": "Clock ticking",
}


def _credits() -> dict[str, str]:
    """Credit line per file from the fixtures README table."""
    readme = FIXTURES / "README.md"
    out: dict[str, str] = {}
    if not readme.exists():
        return out
    for line in readme.read_text(encoding="utf-8").splitlines():
        if line.startswith("| `") and line.count("|") >= 4:
            cells = [c.strip() for c in line.strip("|").split("|")]
            name = cells[0].strip("`")
            source = cells[2]
            m = re.search(r"by (.+?) \[(.+?)\]", source)
            out[name] = f"{m.group(1)}, {m.group(2)}" if m else source[:60]
    return out


def list_samples() -> list[dict]:
    credits = _credits()
    items = []
    for path in sorted(FIXTURES.glob("*.wav")):
        stem = path.stem
        items.append({
            "id": stem,
            "label": LABELS.get(stem, stem.replace("_", " ")),
            "kind": "cry" if stem.startswith("cry_") else "not",
            "url": f"/samples/{path.name}",
            "seconds": round((path.stat().st_size - 44) / (16000 * 2), 1),
            "credit": credits.get(path.name, "ESC-50, CC BY"),
        })
    return items


def sample_path(name: str) -> Path | None:
    if not SAFE_NAME.match(name):
        return None
    path = FIXTURES / name
    return path if path.is_file() else None
