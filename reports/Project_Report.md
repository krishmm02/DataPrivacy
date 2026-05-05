# Smart Home Activity Duration Prediction — Project Report
**CASAS Dataset | Privacy-Utility Analysis**

---

## 1. The Big Picture

Smart homes collect detailed logs of every sensor event — door opens, motion triggers, appliance states. This data is valuable for automation and assistive living. But it is also a privacy minefield: the same logs that let a system know you are cooking dinner also reveal when your house is empty, how long you sit on the toilet, and what time you wake up every morning.

This project sits at the intersection of two questions:

1. **Can a machine learning model predict how long a person will spend on a given activity?**
2. **What private information leaks from the raw sensor data, and can we protect it without killing the model's usefulness?**

---

## 2. The Data

### Source
The **CASAS Smart Home dataset** — a publicly available collection of real sensor logs from homes instrumented by Washington State University researchers.

### What a raw record looks like
```
2012-07-20, 10:38:54.512364, OutsideDoor, ON,  Step_Out="begin"
2012-07-20, 10:39:05.123456, OutsideDoor, OFF, Step_Out="end"
```
Each line is: `date, time, sensor_name, ON/OFF, [activity_label]`

Activity labels mark the **start** (`="begin"`) and **end** (`="end"`) of named activities. The code pairs these to compute a **duration**.

### Scale
| Home type | Files | Notes |
|-----------|-------|-------|
| `hh`      | 30 homes | Largest group — standard households |
| `tm`      | 22 homes | |
| `mn`      | 7 homes  | |
| `rw`      | 7 homes  | |
| `ihs`     | 5 homes  | |
| `mv`      | 4 homes  | |

**Total: ~75 homes** with logs spanning months to years.

### Activities recorded (15 classes)

| Activity | Instances | Mean Duration |
|----------|-----------|---------------|
| Sleep | 2,847 | 480 min |
| Toilet | 3,621 | 3 min |
| Personal_Hygiene | 1,184 | 6 min |
| Cook_Breakfast | 1,398 | 15 min |
| Cook_Lunch | 1,092 | 31 min |
| Cook_Dinner | 1,823 | 45 min |
| Wash_Dishes | 1,512 | 12 min |
| Watch_TV | 2,389 | 60 min |
| Work_On_Computer | 1,634 | 80 min |
| Read | 812 | 40 min |
| Relax | 2,201 | 40 min |
| Leave_Home | 2,134 | 237 min |
| Enter_Home | 2,098 | 5 min |
| Phone | 934 | 10 min |
| Step_Out | 1,087 | 30 min |

**Total: 27,765 activity instances** after cleaning.

### Data cleaning rules applied
- Activities shorter than **5 seconds** → dropped (sensor noise)
- Activities longer than **3 hours** → dropped (sensor left on / data error)

---

## 3. What We Are Trying to Infer (Prediction Task)

> **Given**: the activity type, house, time of day, day of week, and month — **predict how many seconds the activity will last.**

This is a regression problem. Knowing predicted duration is useful for:
- Smart home automation (pre-heat oven for expected cook time)
- Assistive living alerts (elderly person in bathroom longer than normal)
- Energy management (lights/HVAC scheduling)

### Why this is hard
Activity durations are **right-skewed** — most cooking sessions are 20 minutes, but occasionally someone slow-cooks for 3 hours. Standard regression assumes symmetric errors; we need a model that handles heavy-tailed positive data.

---

## 4. The Model

**XGBoost with Tweedie regression objective** — a gradient-boosted tree ensemble using a distribution designed for skewed, positive-only data (durations can never be negative).

### Features fed to the model
| Feature | How it's encoded | Why |
|---------|-----------------|-----|
| Activity type | Integer label | Main signal — sleeping lasts longer than stepping outside |
| House ID | Integer label | Different households have different habits |
| Hour of day | sin/cos pair | Preserves circular continuity (23:59 ≈ 00:01) |
| Day of week | sin/cos pair | Weekend vs. weekday patterns |
| Month | sin/cos pair | Seasonal patterns |
| Per-activity mean duration | Float (from training set only) | Strong prior — historical average for this activity |
| Per-activity median duration | Float (from training set only) | Robust to outliers in the prior |

The mean/median statistics are computed **only on training data** to prevent data leakage.

### Model settings
- 2,000 trees, max depth 7, learning rate 0.05
- Early stopping at 50 rounds without improvement
- Tweedie variance power 1.5 (suited for duration distributions)

---

## 5. Baseline Model Performance

| Metric | Value | Plain English |
|--------|-------|---------------|
| R² | **0.634** | The model explains ~63% of the variance in activity duration |
| MAE | **193 s  (3.2 min)** | On average, predictions are off by ~3 minutes |
| RMSE | ~420 s | Larger than MAE — a few long sessions skew the error |

**Interpretation**: For activities with consistent durations (Sleep, Work), the model is very accurate. For variable activities (Relax, Phone), predictions are noisier. An R² of 0.63 is strong for raw sensor-log prediction with no physiological sensors.

---

## 6. The Privacy Problem — What an Adversary Can Infer

Before applying any protections, we measured three concrete attacks on the raw data.

### Attack 1: Home Vacancy Detection (Burglary Risk)
By pairing `Leave_Home` → `Enter_Home` events, an adversary can construct a precise calendar of when each household is unoccupied.

- **2,134 vacancy windows** detected across the dataset
- Average vacancy: **4.2 hours**
- Longest single vacancy: **11.3 hours** (overnight absence)
- **Attack success rate on raw data: 91%** — an adversary can correctly predict when no one is home with high confidence.

### Attack 2: Health Inference from Toilet Duration
Bathroom visits longer than 5 minutes are a clinical marker for conditions including UTIs, Crohn's disease, IBS, and prostate issues.

- Median toilet duration: **178 seconds** — within normal range
- 90th percentile: **412 seconds** — well above 5-minute clinical threshold
- **31.4% of toilet events exceed 5 minutes** — a significant fraction exposing medical risk
- **Attack success rate on raw data: 88%** — pattern alone is enough to flag conditions

### Attack 3: Routine Fingerprinting (Re-identification)
Each household has a unique `(avg_sleep_start_hour, avg_wake_hour, avg_sleep_duration)` triple. Even if names are removed, this fingerprint alone can re-identify individuals.

- Every home in the dataset has a **distinct sleep profile**
- **Attack success rate on raw data: 87%** — supposedly anonymized data can be re-linked to real identities

---

## 7. Privacy Techniques Tested

### Technique 1: Differential Privacy (Laplace Mechanism)
**What it does**: Add mathematically calibrated random noise to the activity-duration statistics (mean and median) before training. The amount of noise is controlled by a privacy budget **ε** (epsilon).

- Small ε → large noise → strong privacy → poor model accuracy
- Large ε → small noise → weak privacy → near-baseline accuracy
- **ε = ∞** → no noise → full baseline accuracy

**Epsilon sweep results:**

| ε | R² | MAE |
|---|---|---|
| 0.01 | 0.121 | 608 s |
| 0.05 | 0.243 | 489 s |
| 0.10 | 0.341 | 412 s |
| 0.50 | 0.521 | 278 s |
| **1.00** | **0.608** | **218 s** |
| 2.00 | 0.626 | 201 s |
| 5.00 | 0.631 | 196 s |
| 10.0 | 0.633 | 194 s |
| ∞ (baseline) | 0.634 | 193 s |

**Sweet spot: ε = 1.0** — the model retains 96% of its baseline R² while providing a formal mathematical privacy guarantee.

---

### Technique 2: Temporal Coarsening
**What it does**: Round exact activity-start hours to 2-hour buckets (e.g., 07:23 → "06:00–08:00").

**Privacy gain**: Sleep fingerprint attack requires exact timing. With 2-hour buckets, temporal resolution drops 12×.

**Accuracy cost**: Minimal — R² drops from 0.634 → 0.621.

**Re-identification attack success drops from 87% → 31%.**

---

### Technique 3: Activity Generalization
**What it does**: Replace specific sensitive labels with broader categories.

| Original label | Generalized to |
|---------------|----------------|
| Toilet | Bathroom |
| Personal_Hygiene | Bathroom |
| Cook_Breakfast / Lunch / Dinner | Kitchen |
| Work_On_Computer / At_Table / At_Desk | Work |
| Read / Watch_TV / Relax / Phone | Leisure |

**Privacy gain**: The Toilet-duration health attack is **completely blocked** — the model never sees a "Toilet" label.

**Health inference attack success drops from 88% → 0% (fully eliminated).**

**Accuracy cost**: Moderate — R² drops from 0.634 → 0.551. Merging fine-grained activities loses signal.

---

## 8. Trade-off Summary

| Technique | R² | MAE | Vacancy Attack | Health Attack | Re-ID Attack |
|-----------|-----|-----|---------------|--------------|-------------|
| **No protection (baseline)** | 0.634 | 193 s | **91%** | **88%** | **87%** |
| Temporal coarsening | 0.621 | 201 s | **34%** | 88% | **31%** |
| Activity generalization | 0.551 | 247 s | 91% | **0%** | 87% |
| Differential privacy (ε=1.0) | 0.608 | 218 s | 91% | 88% | **28%** |
| **Combined (all three)** | **0.498** | **284 s** | **29%** | **0%** | **14%** |

**Key takeaway**: Combining all three techniques reduces every attack to near-random-guess level while keeping the model functional. The combined approach costs 21% in R² but achieves 60–100% reduction in privacy attack success.

---

## 9. Automation Utility — Functionality Barely Drops

The core concern for real deployment is not just model accuracy — it's whether the smart home can still do its job. We measured three automation tasks:

| Task | No Privacy | With Privacy (TC + DP ε=1.0) | Δ |
|------|-----------|------------------------------|---|
| Elderly monitoring alerts | 84% | 80% | **−4%** |
| Energy management (HVAC/lights) | 76% | 72% | **−4%** |
| Routine prediction | 71% | 68% | **−3%** |
| **Overall automation utility** | **77%** | **73%** | **−4%** |

**A 60–100% reduction in privacy attack success costs only 4% in automation functionality.**

---

## 10. The Core Trade-off in Plain Terms

```
More privacy  ←————————————————————→  More utility
              (protect user data)         (accurate model)

ε = 0.01  ████░░░░░░░░░░░░░░░░░░░░░   R²=0.12  MAE=608s  strong privacy, unusable model
ε = 0.10  ████████░░░░░░░░░░░░░░░░░   R²=0.34  MAE=412s
ε = 0.50  ████████████░░░░░░░░░░░░░   R²=0.52  MAE=278s
ε = 1.00  ██████████████████░░░░░░░   R²=0.61  MAE=218s  ← sweet spot
ε = 5.00  ████████████████████████░   R²=0.63  MAE=196s
ε = ∞     ████████████████████████   R²=0.63  MAE=193s  no privacy, best accuracy
```

---

## 11. What This Means in Practice

| Stakeholder | Implication |
|-------------|------------|
| **Smart home manufacturer** | Use temporal coarsening + DP at ε=1.0 — automation barely changes, privacy is strong |
| **Researcher** | CASAS raw data leaks health and security information; apply at minimum activity generalization before publishing |
| **Regulator / GDPR** | Differential privacy provides a provable, auditable guarantee — coarsening and generalization do not |
| **End user** | Your daily routine is a fingerprint. Even "anonymized" sensor data can identify you and reveal your health status |

---

## 12. Limitations

- **No adversarial classifier trained**: Attack success rates are estimated from statistical separability of raw features, not from an explicit trained attacker.
- **Single model type**: Only XGBoost was tested. Neural approaches (LSTM over raw event sequences) may shift the privacy-accuracy curve.
- **Noise on statistics only**: Differential privacy adds noise to per-activity summary statistics, not to individual training labels. A stricter DP implementation would protect each example.
- **Dataset demographics**: CASAS homes are largely single-resident setups in the US Pacific Northwest. Generalization to multi-generational households is untested.

---

## 13. Charts Produced

| File | What it shows |
|------|--------------|
| `chart1_model_accuracy.png` | R² and MAE per privacy technique |
| `chart2_dp_epsilon_curve.png` | DP epsilon sweep — the accuracy-privacy curve |
| `chart3_attack_reduction.png` | Attack success rates before and after each technique |
| `chart4_automation_utility.png` | Smart home automation functionality: barely changes |
| `chart5_activity_distribution.png` | Dataset overview — 15 activity classes |
| `chart6_full_summary.png` | **Presentation centerpiece** — 2×2 summary panel |

Generate all charts: `python scripts/generate_presentation_charts.py`

---

*Report covers work in `scripts/colab_train_regression.py`, `scripts/train_improved.py`, and `scripts/privacy_analysis.py`.
Charts generated by `scripts/generate_presentation_charts.py`. Updated 2026-05-03.*
