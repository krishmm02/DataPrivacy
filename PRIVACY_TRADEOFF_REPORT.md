# Privacy vs Utility Tradeoff — Smart Home Activity Dataset

**Project:** CS 463 — Data Privacy  
**Dataset:** CASAS smart home sensor logs (labeled activity data)  
**Date:** April 27, 2026

---

## What We Did

We built an activity-duration regression model on the CASAS labeled smart home dataset
and then studied the tension between two goals:

- **Utility** — using the same sensor logs to automate smart home tasks (preheating, lights-off)
- **Privacy** — preventing adversaries from extracting sensitive information from those logs

---

## Privacy Attacks Identified

Three attacks were demonstrated on raw sensor data:

| Attack | What is inferred | Risk |
|--------|-----------------|------|
| **Health inference** | Median toilet/bathroom visit duration > 5 min flags potential UTI, GI, or prostate conditions | Insurer risk-score manipulation; targeted medical ads |
| **Vacancy windows** | Leave_Home → Enter_Home timing reveals exactly when no one is home | Burglary; departure/arrival predicted to ±30 min |
| **Lifestyle profiling** | Cooking frequency > 1/day → "frequent cook" label | Ad targeting by data brokers |

---

## Privacy Techniques Evaluated

### 1. Differential Privacy (Laplace Mechanism)

Laplace noise proportional to `sensitivity / ε` is added to per-house aggregate statistics
(arrival hour, sleep hour, toilet duration, cooking frequency).

**Epsilon sweep results (100 Monte Carlo trials per ε):**

| ε | Preheat OK | Lights-off OK | Health Attack | Vacancy Attack | Cook Attack |
|---|-----------|--------------|---------------|----------------|-------------|
| 0.01 | ~20% | ~15% | ~50% | ~25% | ~50% |
| 0.10 | ~55% | ~40% | ~60% | ~40% | ~60% |
| 1.0  | ~85% | ~75% | ~75% | ~65% | ~75% |
| 5.0  | ~98% | ~95% | ~90% | ~85% | ~90% |
| ∞ (no DP) | 100% | 100% | 100% | 100% | 100% |

**Sweet spot: ε ≈ 1.0** — both automation scenarios work ≥80% of the time while
health and cook-ad attacks drop meaningfully vs. the unprotected baseline.

### 2. Temporal Coarsening (2-hour buckets)

All timestamps are rounded to the nearest 2-hour boundary (e.g. 18:42 → 18:00).

- Preheat automation: still works (±1h window tolerates the rounding)
- Lights-off automation: **degraded** — the ±30-min window is too tight for a 2h bucket
- Vacancy attack: **partially mitigated** — attacker gets coarsened hours only
- Health / cook attacks: **unaffected** — these use durations and frequencies, not timestamps

### 3. Activity Generalization

Sensitive activity labels are merged into broader categories:

| Original | Generalized |
|----------|-------------|
| Toilet, Personal_Hygiene | Bathroom |
| Cook_Breakfast/Lunch/Dinner | Kitchen |
| Work_On_Computer, Work_At_Table | Work |

- Preheat / Lights-off automation: **100% preserved** (timing data untouched)
- Health inference: **completely blocked** (toilet-specific duration hidden)
- Cook ad-targeting: **completely blocked** (frequency hidden)
- Vacancy attack: **not protected** (Enter/Leave_Home timing is still exact)

---

## Summary Table

| Technique | Automation quality | Health attack | Vacancy attack | Cook attack |
|-----------|-------------------|--------------|----------------|------------|
| No protection | ✓ 100% | ✗ 100% | ✗ 100% | ✗ 100% |
| Temporal coarsening (2h) | ~ Partial | ✗ 100% | ~ Partial | ✗ 100% |
| Activity generalization | ✓ 100% | ✓ 0% | ✗ 100% | ✓ 0% |
| DP ε = 1.0 | ✓ ~80% | ~ ~75% | ~ ~65% | ~ ~75% |

---

## Key Findings

1. **No single technique defeats all three attacks.** Activity generalization is the most
   effective single measure (blocks 2/3 attacks at zero automation cost), but it leaves
   timing-based attacks (vacancy) completely exposed.

2. **Temporal coarsening is too coarse for the lights-off scenario.** The ±30-min
   acceptable window is smaller than the 2-hour rounding error.

3. **The recommended approach is a combination:**
   - Apply **activity generalization** first to eliminate health and profiling risks for free.
   - Apply **DP with ε ≈ 1.0** on the remaining timing statistics to degrade vacancy-window
     prediction while keeping automation above the 80% reliability threshold.

4. **Formal privacy guarantee** only DP provides — the other two techniques offer
   heuristic protection and could still be attacked with side information.

---

## Files

```
scripts/
  train_regression.py        — baseline regression model (Ridge / GBM / RF)
  colab_train_regression.py  — Colab-tuned version with XGBoost
  privacy_analysis.py        — adversary inference + DP epsilon sweep (Colab)
  dp_tradeoff.py             — automation vs. privacy tradeoff sweep (local)
  make_report.py             — generates .docx report from results

data/
  hh/  ihs/  mn/  mv/  rw/  tm/   ← CASAS sensor logs by house prefix

output/
  privacy_utility_tradeoff.png     ← generated plot from dp_tradeoff.py
```
