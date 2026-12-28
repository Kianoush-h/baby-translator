"""Parent-labelled pain segments in EnesBabyCries1 (#29, #40).

Which babies carry the label, and the AUC of each corpus descriptor for pain
versus every other cause, pooled and within each baby that has both. Reads
only the corpus metadata csv.

Usage: python -X utf8 scripts/enes_pain_labels.py
"""
import csv, numpy as np
from collections import defaultdict, Counter
from sklearn.metrics import roc_auc_score
P = "C:/Users/ASUS/Desktop/baby-lab/data/osf_EnesBabyCries1/data_extracted/dataset_44605_full.csv"
rows = list(csv.DictReader(open(P, encoding="utf-8")))
def bout_of(f): return f.rsplit("_", 1)[0] + ".wav"
def fl(v):
    try: return float(v)
    except: return np.nan
for lab in ("cause_parents_engl", "cause_stop_engl"):
    pain = [r for r in rows if r[lab] == "pain"]
    print(lab, "pain segs", len(pain), "bouts", len(set(bout_of(r["file"]) for r in pain)), "babies", Counter(r["baby"] for r in pain))
pain_babies = set(r["baby"] for r in rows if r["cause_parents_engl"] == "pain")
feats = ["HNR_median_S", "HNRVoiced_median_S", "roughness_median_S", "entropy_median_S", "entropyVoiced_median_S", "jitter_P", "shimmer_P", "harm_P", "harmEnergy_median_S",
         "pitch_median_S", "pitch_iqr_S", "f0_stdev_P", "loudness_median_S", "ampl_median_S", "specCentroid_median_S", "voiced_S", "duration_S", "amvar_P", "fmrate_P", "fmextent_P", "inflex_P"]
print(f"{'feature':26s} {'pooled AUC':>10s} {'within-baby AUC (median over babies)':>40s}")
for f in feats:
    v = np.array([fl(r[f]) for r in rows]); y = np.array([r["cause_parents_engl"] == "pain" for r in rows]); ok = ~np.isnan(v)
    pooled = roc_auc_score(y[ok], v[ok])
    per = []
    for b in pain_babies:
        m = ok & np.array([r["baby"] == b for r in rows])
        if y[m].sum() >= 10 and (~y[m]).sum() >= 10:
            per.append(roc_auc_score(y[m], v[m]))
    print(f"{f:26s} {pooled:10.3f} {np.median(per):10.3f}  n_babies={len(per)}  per={np.round(per,2)}")
