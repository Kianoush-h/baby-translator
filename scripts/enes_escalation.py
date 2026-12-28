"""Does a cry bout escalate? Round 2 check behind the weak-label idea (#29, #40).

For every EnesBabyCries1 bout with at least 20 segments, the Spearman
correlation of each corpus descriptor with the segment's position in the bout
(start time over bout duration), and the mean within-bout z-score of the
descriptor per position quintile. Reads only the corpus metadata csv.

Usage: python -X utf8 scripts/enes_escalation.py
"""
import csv, numpy as np
from collections import defaultdict
from scipy.stats import spearmanr
P = "C:/Users/ASUS/Desktop/baby-lab/data/osf_EnesBabyCries1/data_extracted/dataset_44605_full.csv"
rows = list(csv.DictReader(open(P, encoding="utf-8")))
def bout_of(f): return f.rsplit("_", 1)[0] + ".wav"
feats = ["pitch_median_S", "pitch_iqr_S", "HNR_median_S", "HNRVoiced_median_S", "roughness_median_S", "roughnessVoiced_median_S",
         "entropy_median_S", "loudness_median_S", "ampl_median_S", "voiced_S", "duration_S", "duration_noSilence_S",
         "specCentroid_median_S", "harmEnergy_median_S", "f0_mean_P", "f0_stdev_P", "jitter_P", "shimmer_P", "harm_P", "amvar_P", "fmrate_P"]
bouts = defaultdict(list)
for r in rows:
    bouts[bout_of(r["file"])].append(r)
def fl(v):
    try: return float(v)
    except: return np.nan
print("bouts", len(bouts))
res = {f: [] for f in feats}
rate_rho = []
pos_all = {f: [] for f in feats}
for b, segs in bouts.items():
    if len(segs) < 20: continue
    segs.sort(key=lambda r: fl(r["start_P"]))
    t = np.array([fl(r["start_P"]) for r in segs]); dur = fl(segs[0]["seq_dur_P"]); pos = t / dur
    # cry rate: segments per 10 s bin vs time
    for f in feats:
        v = np.array([fl(r[f]) for r in segs])
        ok = ~np.isnan(v)
        if ok.sum() >= 15 and np.std(v[ok]) > 0:
            res[f].append(spearmanr(pos[ok], v[ok]).statistic)
            z = (v[ok] - v[ok].mean()) / (v[ok].std() + 1e-9)
            pos_all[f].append((pos[ok], z))
    # bout-level trend of cry density: number of segments in first vs last third
    n1 = (pos < 1/3).sum(); n3 = (pos > 2/3).sum(); rate_rho.append(np.sign(n3 - n1))
print("cry density last third > first third in", np.mean(np.array(rate_rho) > 0).round(2), "of bouts; <:", np.mean(np.array(rate_rho) < 0).round(2))
print(f"{'feature':28s} {'mean rho':>9s} {'share>0':>8s} {'n':>5s}   z by position quintile")
for f in feats:
    r = np.array(res[f])
    if len(r) == 0: continue
    P_ = np.concatenate([p for p, _ in pos_all[f]]); Z = np.concatenate([z for _, z in pos_all[f]])
    q = [Z[(P_ >= a) & (P_ < a + 0.2)].mean() for a in (0, .2, .4, .6, .8)]
    print(f"{f:28s} {np.nanmean(r):9.3f} {np.mean(r > 0):8.2f} {len(r):5d}   " + " ".join(f"{x:6.2f}" for x in q))
