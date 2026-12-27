# Datasets

Survey of 27 December 2026. Full table with every number and verification note:
[datasets-full.md](datasets-full.md). Downloads live outside the repository in
`baby-lab/data/`.

## Ranked

| # | Set | Size | Labels | Access | Downloaded |
| --- | --- | --- | --- | --- | --- |
| 1 | EnesBabyCries1 (OSF, Lockhart-Bouron 2023) | 78,094 segments, 14.3 h; 677 bouts, 31.3 h; 24 babies | Cause that stopped the cry: loneliness, hunger, discomfort, pain | Open, no licence stated | Yes, 5.8 GB |
| 2 | hoyyu1 infant-cry-detection (MMSP 2025) | 28,478 clips of 5 s, 39.6 h | Cry vs not cry, 5 folds | Open, research only | Yes, 4.8 GB |
| 3 | CryCeleb 2023 (Ubenwa) | 26,093 cries, 6.5 h, 786 babies | Baby identity, birth vs discharge | Gated, owner must accept terms | No |
| 4 | SICCD (Zenodo, Dec 2026) | 2,248 clips of 4 s, 2.5 h | Need attention, physical pain, scared | Open, CC BY 4.0 | Yes |
| 5 | iFLYTEK 6-class (HF mirror) | 918 labelled clips, 4.5 h | Awake, diaper, hug, hungry, sleepy, uncomfortable | Open, provenance unverified | Yes |
| 6 | InfantCry-DBL (Mendeley) | 1,551 clips, 0.9 h | Five Dunstan sounds, perceptual | Open, CC BY 4.0 | Yes |
| 7 | donateacry corpus | 457 cleaned clips, 0.9 h | Parent-reported reason, 382 of 457 hungry | Open, ODbL | Yes |
| 8 | ICSD | about 4 h real, 10,000 synthetic | Cry vs snore, onset and offset | Gated, manual approval, 27 GB | No |
| 9 | AudioSet baby cry class | 2,390 segments, 6.6 h | Weak clip tags | YouTube download per clip | No |
| 10 | deBarbaro Cry (HomeBank) | 44,129 windows, 61 h, 22 infants | Cry vs not cry in real homes | Membership and data agreement | No |
| 11 | BABYCRY-UJM-AXA (Zenodo) | 107,312 cries, about 137 h, 1,000 newborns | Identity, age, clinical data, no reasons | Request, 81 GB | No |

Smaller or lower-quality sets (Baby Chillanto, CRIED, Fauchon pain-rated cries,
ESC-50, FSD50K, Rosita, owlgebra, the 9-class donateacry remix) are in the full
table. The 9-class remix copies hungry donateacry files into other folders and
must not be used for training.

## On disk

About 50 hours of unique infant-cry audio and 21 hours of non-cry negatives,
every file decoded without error.

## Recommendation

| Task | Use | Why |
| --- | --- | --- |
| Cry vs not cry | hoyyu1 folds, plus AudioSet and ESC-50 negatives | Large, balanced, hard negatives, ready folds |
| Cry reason | EnesBabyCries1 with baby-disjoint splits; iFLYTEK set as a second opinion | Only sets with thousands of clips per class; everything else is donateacry or a remix |
| Stress and arousal | Acoustic features; CRIED and Fauchon for validation only | No open set has graded arousal labels at scale |

Honest limit: the published EnesBabyCries1 paper reports that neither trained
listeners nor models recognise the cause reliably. Reason accuracy will be
modest, and the app must show its uncertainty.

## Sets the owner would have to unlock

1. CryCeleb 2023: sign in to Hugging Face, open the dataset page, accept the
   terms, then download with the Hugging Face CLI. 578 MB, no reason labels.
2. BABYCRY-UJM-AXA: sign in to Zenodo, request access with a research
   justification, wait for approval, download 81 GB.
3. deBarbaro Cry: apply for HomeBank membership with a signed data use
   agreement, then request the corpus from the author.
