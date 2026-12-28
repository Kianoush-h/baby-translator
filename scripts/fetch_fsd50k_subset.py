"""Fetch a small animal, outdoor and human-confuser subset of FSD50K as detector negatives.

FSD50K (Fonseca et al., CC BY 4.0 as a whole, each clip under its own Creative
Commons licence) is served clip by clip from the Hugging Face mirror
Fhrozen/FSD50k, so only the clips that are needed are downloaded: a few
hundred from the dev split for training the detection head (animals that
hoyyu1 has no negatives for, outdoor sounds, human confusers) and a smaller
set from the eval split kept as an untouched check. Clips carrying any of the
cry-like labels are never taken as negatives.

Writes <lab>/data/fsd50k_subset/{dev,eval}/<fname>.wav and a manifest CSV per
split with the labels, licence and uploader of every clip, for attribution.
The label CSVs and clip metadata must already be in <lab>/data/fsd50k_subset/meta
(labels/dev.csv, labels/eval.csv, metadata/*_clips_info_FSD50K.json from the
same mirror).

Usage:
  python -X utf8 scripts/fetch_fsd50k_subset.py            # both splits
  python -X utf8 scripts/fetch_fsd50k_subset.py --split dev --dry-run
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import random
import time
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

LAB = Path(os.environ.get("BABY_LAB", "C:/Users/ASUS/Desktop/baby-lab"))
ROOT = LAB / "data" / "fsd50k_subset"
MIRROR = "https://huggingface.co/datasets/Fhrozen/FSD50k/resolve/main/clips"

# Groups of FSD50K labels and how many clips to take per group and split.
# A clip counts for the first group whose labels it carries.
GROUPS = {
    "farm animals": (("Livestock_and_farm_animals_and_working_animals",), 200, 120),
    "frog": (("Frog",), 72, 38),
    "poultry and crow": (("Chicken_and_rooster", "Crow", "Fowl"), 80, 50),
    "insects": (("Insect", "Cricket", "Buzz"), 80, 50),
    "dog": (("Dog", "Bark", "Growling"), 80, 50),
    "cat": (("Cat", "Meow", "Purr"), 80, 50),
    "wild animals and birds": (("Wild_animals", "Bird", "Bird_vocalization_and_bird_call_and_bird_song",
                                "Chirp_and_tweet", "Animal"), 100, 60),
    "wind and rain": (("Wind", "Rain", "Raindrop", "Thunder", "Thunderstorm"), 90, 50),
    "water": (("Stream", "Ocean", "Waves_and_surf"), 50, 30),
    "fire": (("Fire", "Crackle"), 40, 20),
    "traffic": (("Traffic_noise_and_roadway_noise", "Car", "Engine", "Motor_vehicle_(road)", "Truck", "Bus",
                 "Motorcycle"), 80, 40),
    "rail and air": (("Train", "Rail_transport", "Aircraft", "Fixed-wing_aircraft_and_airplane"), 40, 20),
    "siren and alarm": (("Siren", "Alarm"), 40, 40),
    "fireworks and crowd": (("Fireworks", "Crowd", "Cheering"), 50, 20),
    "laughter": (("Laughter", "Giggle", "Chuckle_and_chortle"), 50, 30),
    "cough and sneeze": (("Cough", "Sneeze", "Respiratory_sounds"), 40, 20),
    "yell and shout": (("Yell", "Shout"), 40, 20),
    "breathing": (("Breathing", "Gasp", "Sigh"), 30, 20),
    "squeak and hiss": (("Squeak", "Hiss", "Screech"), 40, 20),
}
# Any clip with one of these labels may hold a baby and is never a negative.
EXCLUDE = {"Crying_and_sobbing", "Child_speech_and_kid_speaking", "Screaming", "Baby_cry_and_infant_cry",
           "Whimper", "Wail_and_moan"}


def pick(split: str, seed: int) -> list[dict]:
    rows = list(csv.DictReader(open(ROOT / "meta" / f"{split}.csv", encoding="utf-8")))
    info = json.loads((ROOT / "meta" / f"{split}_clips_info_FSD50K.json").read_text(encoding="utf-8"))
    rng = random.Random(seed)
    rng.shuffle(rows)
    taken: dict[str, list[dict]] = {g: [] for g in GROUPS}
    for r in rows:
        labels = set(r["labels"].split(","))
        if labels & EXCLUDE:
            continue
        for group, (names, n_dev, n_eval) in GROUPS.items():
            quota = n_dev if split == "dev" else n_eval
            if labels & set(names) and len(taken[group]) < quota:
                meta = info.get(r["fname"], {})
                taken[group].append({"fname": r["fname"], "group": group, "labels": r["labels"],
                                     "license": meta.get("license", ""), "uploader": meta.get("uploader", ""),
                                     "title": meta.get("title", "")})
                break
    return [c for clips in taken.values() for c in clips]


def fetch(split: str, clip: dict, retries: int = 4) -> tuple[str, bool]:
    target = ROOT / split / f"{clip['fname']}.wav"
    if target.exists() and target.stat().st_size > 1000:
        return clip["fname"], True
    url = f"{MIRROR}/{split}/{clip['fname']}.wav"
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "curl/8"}), timeout=60) as r:
                data = r.read()
            if len(data) < 1000:
                raise OSError("short response")
            target.write_bytes(data)
            return clip["fname"], True
        except Exception as exc:  # noqa: BLE001 - retried, then reported
            time.sleep(2 * (attempt + 1))
            last = exc
    print(f"failed {split}/{clip['fname']}: {last}", flush=True)
    return clip["fname"], False


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", choices=("dev", "eval", "both"), default="both")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    for split in (("dev", "eval") if args.split == "both" else (args.split,)):
        clips = pick(split, args.seed)
        print(split, len(clips), "clips", dict(Counter(c["group"] for c in clips)))
        print("licences", dict(Counter(c["license"].split("/")[-3] if "/" in c["license"] else c["license"] for c in clips)))
        if args.dry_run:
            continue
        (ROOT / split).mkdir(parents=True, exist_ok=True)
        with ThreadPoolExecutor(args.workers) as pool:
            results = dict(pool.map(lambda c: fetch(split, c), clips))
        ok = [c for c in clips if results[c["fname"]]]
        with open(ROOT / f"manifest_{split}.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=["fname", "group", "labels", "license", "uploader", "title"])
            w.writeheader()
            w.writerows(ok)
        size = sum((ROOT / split / f"{c['fname']}.wav").stat().st_size for c in ok) / 1e6
        print(f"{split}: {len(ok)} of {len(clips)} downloaded, {size:.0f} MB, manifest {ROOT / f'manifest_{split}.csv'}")


if __name__ == "__main__":
    main()
