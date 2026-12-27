"""Build a baby-disjoint train/val/test manifest for the EnesBabyCries1 bouts.

Bout filenames look like BM29_M_2_F_F_10102019_2058.wav:
baby id, sex, session (age: 1 = 0.5 mo, 2 = 1.5, 3 = 2.5, 4 = 3.5), cause the
parents gave, cause that actually stopped the cry, date, time. The stop cause is
the label: F hunger, I discomfort, S loneliness, D pain, J or N don't know,
U other. Any other code (a few dozen bouts) is also filed as other.

Usage: python scripts/enes_manifest.py <bouts-dir> <out.csv> [--seed 7]
"""

from __future__ import annotations

import argparse
import csv
import random
from collections import Counter, defaultdict
from pathlib import Path

CAUSES = {"F": "hunger", "I": "discomfort", "S": "loneliness", "D": "pain",
          "J": "unknown", "N": "unknown", "U": "other"}
SESSION_AGE = {"1": 0.5, "2": 1.5, "3": 2.5, "4": 3.5}


def parse(name: str) -> dict | None:
    parts = name[:-4].split("_")
    if len(parts) < 7:
        return None
    baby, sex, session, cause_parents, cause_stop = parts[:5]
    return {
        "file": name, "baby": baby, "sex": sex,
        "age_months": SESSION_AGE.get(session, ""),
        "cause_parents": CAUSES.get(cause_parents, "other"),
        "cause": CAUSES.get(cause_stop, "other"),
    }


def split_babies(babies: list[str], seed: int, val: int, test: int) -> dict[str, str]:
    rng = random.Random(seed)
    order = sorted(babies)
    rng.shuffle(order)
    return {b: ("test" if i < test else "val" if i < test + val else "train")
            for i, b in enumerate(order)}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("bouts")
    ap.add_argument("out")
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--val-babies", type=int, default=4)
    ap.add_argument("--test-babies", type=int, default=4)
    args = ap.parse_args()

    rows = [r for r in (parse(p.name) for p in sorted(Path(args.bouts).glob("*.wav"))) if r]
    assignment = split_babies(sorted({r["baby"] for r in rows}), args.seed,
                              args.val_babies, args.test_babies)
    for r in rows:
        r["split"] = assignment[r["baby"]]

    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    with open(args.out, "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

    per_split: dict[str, Counter] = defaultdict(Counter)
    for r in rows:
        per_split[r["split"]][r["cause"]] += 1
    print(f"{len(rows)} bouts, {len(assignment)} babies -> {args.out}")
    for split in ("train", "val", "test"):
        babies = sum(1 for b, s in assignment.items() if s == split)
        print(f"  {split:5s} {babies:2d} babies  " +
              "  ".join(f"{k} {v}" for k, v in sorted(per_split[split].items())))


if __name__ == "__main__":
    main()
