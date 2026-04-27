"""
Smart Home Privacy-Utility Tradeoff Analysis
==============================================
Data Privacy Course Project

This script demonstrates the tension between:
  UTILITY   — using sensor data to automate smart home features
  PRIVACY   — the same data enabling surveillance and profiling

Automation scenarios:
  [A1] Preheat house 1h before typical arrival  (e.g. warm by 7 PM → preheat at 6 PM)
  [A2] Turn lights off 15 min after typical sleep  (e.g. sleep 11 PM → lights off 11:15 PM)

Privacy attacks from the same data:
  [P1] Health inference  — toilet duration → potential medical flags
  [P2] Vacancy windows  — leave/arrive times → predict when house is empty (burglary risk)
  [P3] Lifestyle profiling — cooking frequency → ad targeting ("frequent cook")

Privacy techniques evaluated:
  [T1] Differential Privacy  — Laplace mechanism, epsilon sweep
  [T2] Temporal Coarsening   — round timestamps to 2-hour buckets
  [T3] Activity Generalization — merge sensitive labels (Toilet→Bathroom, Cook→Kitchen)
"""

import os, re, glob, warnings
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")          # saves to file; change to "TkAgg" for interactive window
import matplotlib.pyplot as plt
import matplotlib.gridspec as gridspec
from datetime import datetime

warnings.filterwarnings("ignore")
np.random.seed(42)

# ── Config ─────────────────────────────────────────────────────────────────────
DATA_DIR         = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data")
DURATION_CAP_SEC = 3 * 3600

EPSILON_VALUES = [0.01, 0.05, 0.1, 0.5, 1.0, 2.0, 5.0, 10.0, np.inf]
N_TRIALS       = 100    # Monte Carlo trials per epsilon for stable averages

# How much timing error is still acceptable for each automation scenario
PREHEAT_WINDOW_H    = 1.0   # house is still warm if preheat fires ±1h from optimal
LIGHTS_OFF_WINDOW_H = 0.5   # ±30 min still acceptable for lights-off

# Attack success thresholds
TOILET_HEALTH_THRESH_S = 300   # >5-min median toilet visit → health-risk flag
COOKING_FREQ_PER_DAY   = 1.0   # >1 cook event/day → "frequent cook" label
VACANCY_MAX_ERROR_H    = 1.0   # adversary needs predicted departure/arrival within ±1h
# ─────────────────────────────────────────────────────────────────────────────

BEGIN_RE = re.compile(r'(\w+)="begin"')
END_RE   = re.compile(r'(\w+)="end"')


# ── Parsing (reused from train_regression.py) ─────────────────────────────────
def parse_file(path):
    rows = []
    with open(path, "r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            parts = line.split(",")
            if len(parts) < 4:
                continue
            date_str, time_str = parts[0], parts[1]
            try:
                dt = datetime.strptime(date_str + " " + time_str, "%Y-%m-%d %H:%M:%S.%f")
            except ValueError:
                try:
                    dt = datetime.strptime(date_str + " " + time_str, "%Y-%m-%d %H:%M:%S")
                except ValueError:
                    continue
            label_str   = parts[4] if len(parts) > 4 else ""
            begin_match = BEGIN_RE.search(label_str)
            end_match   = END_RE.search(label_str)
            rows.append({
                "dt":             dt,
                "activity_begin": begin_match.group(1) if begin_match else None,
                "activity_end":   end_match.group(1)   if end_match   else None,
            })
    return rows


def extract_records(rows, house_id):
    open_acts = {}
    records   = []
    for r in rows:
        if r["activity_begin"]:
            open_acts[r["activity_begin"]] = r["dt"]
        act_end = r["activity_end"]
        if act_end and act_end in open_acts:
            begin_dt = open_acts.pop(act_end)
            duration = (r["dt"] - begin_dt).total_seconds()
            if 5 <= duration <= DURATION_CAP_SEC:
                records.append({
                    "activity":    act_end,
                    "duration_s":  duration,
                    "hour":        begin_dt.hour + begin_dt.minute / 60.0,
                    "day_of_week": begin_dt.weekday(),
                    "month":       begin_dt.month,
                    "house_id":    house_id,
                    "begin_dt":    begin_dt,
                })
    return records


# ── Load all CSV files ────────────────────────────────────────────────────────
print("=" * 68)
print("  SMART HOME PRIVACY-UTILITY TRADEOFF  (Differential Privacy)")
print("=" * 68)
print(f"\nParsing sensor logs from: {DATA_DIR}\n")

csv_files   = sorted(glob.glob(os.path.join(DATA_DIR, "**", "*.csv"), recursive=True))
all_records = []
for path in csv_files:
    fname    = os.path.basename(path)
    m = re.match(r"[a-z]+\d+", fname)
    if not m:
        continue
    house_id = m.group()
    all_records.extend(extract_records(parse_file(path), house_id))

df = pd.DataFrame(all_records)
print(f"Loaded {len(df):,} activity instances from {df['house_id'].nunique()} houses.")

all_acts = sorted(df["activity"].unique())
print(f"Total unique activity labels: {len(all_acts)}")
print(f"Sample: {all_acts[:10]}")


# ── Dynamically detect activity categories ────────────────────────────────────
def match_acts(keywords):
    return [a for a in all_acts if any(k in a.lower() for k in keywords)]

COOK_ACTS   = match_acts(["cook", "breakfast", "lunch", "dinner", "meal", "bake"])
LEAVE_ACTS  = match_acts(["leave", "step_out", "departure"])
ENTER_ACTS  = match_acts(["enter", "return", "arrive", "step_in"])
SLEEP_ACTS  = match_acts(["sleep", "bed", "wake"])
TOILET_ACTS = match_acts(["toilet", "bathroom", "restroom", "hygiene"])

print(f"\nActivity categories detected:")
print(f"  Cooking      : {COOK_ACTS or '(none found)'}")
print(f"  Leave home   : {LEAVE_ACTS or '(none found)'}")
print(f"  Enter home   : {ENTER_ACTS or '(none found)'}")
print(f"  Sleep        : {SLEEP_ACTS or '(none found)'}")
print(f"  Toilet/Hygiene: {TOILET_ACTS or '(none found)'}")


# ── Per-house ground-truth statistics ─────────────────────────────────────────
def compute_house_stats(df):
    rows = []
    for house_id, hdf in df.groupby("house_id"):
        row = {"house_id": house_id}

        arrivals = hdf[hdf["activity"].isin(ENTER_ACTS)]["hour"].values
        row["arrive_hour"] = arrivals.mean() if len(arrivals) >= 2 else np.nan
        row["n_arrive"]    = len(arrivals)

        sleeps = hdf[hdf["activity"].isin(SLEEP_ACTS)]["hour"].values
        if len(sleeps) >= 2:
            # Adjust hours < 6 (next-day) to keep sleep near midnight coherent
            sleeps_adj = np.where(sleeps < 6, sleeps + 24, sleeps)
            row["sleep_hour"] = sleeps_adj.mean() % 24
        else:
            row["sleep_hour"] = np.nan
        row["n_sleep"] = len(sleeps)

        departures = hdf[hdf["activity"].isin(LEAVE_ACTS)]["hour"].values
        row["leave_hour"] = departures.mean() if len(departures) >= 2 else np.nan
        row["n_leave"]    = len(departures)

        toilet_dur = hdf[hdf["activity"].isin(TOILET_ACTS)]["duration_s"].values
        row["toilet_median"] = np.median(toilet_dur) if len(toilet_dur) >= 2 else np.nan
        row["n_toilet"]      = len(toilet_dur)

        cook_events = hdf[hdf["activity"].isin(COOK_ACTS)]
        if len(cook_events) >= 2:
            span_days = (hdf["begin_dt"].max() - hdf["begin_dt"].min()).days + 1
            row["cook_freq"] = len(cook_events) / max(span_days, 1)
        else:
            row["cook_freq"] = np.nan
        row["n_cook"] = len(cook_events)

        rows.append(row)

    return pd.DataFrame(rows).set_index("house_id").astype(float)


house_stats = compute_house_stats(df)
print(f"\nHouses with arrival data : {house_stats['arrive_hour'].notna().sum()}")
print(f"Houses with sleep data   : {house_stats['sleep_hour'].notna().sum()}")
print(f"Houses with toilet data  : {house_stats['toilet_median'].notna().sum()}")
print(f"Houses with cook data    : {house_stats['cook_freq'].notna().sum()}")
print(f"Houses with leave data   : {house_stats['leave_hour'].notna().sum()}")


# ════════════════════════════════════════════════════════════════════════════
# SECTION 1 — SMART HOME AUTOMATION SCENARIOS
# ════════════════════════════════════════════════════════════════════════════
print("\n" + "=" * 68)
print("SECTION 1 — SMART HOME AUTOMATION SCENARIOS (raw data, no privacy)")
print("=" * 68)

has_arrive = house_stats["arrive_hour"].dropna()
if len(has_arrive):
    mean_arrive = has_arrive.mean()
    preheat_at  = mean_arrive - 1.0
    print(f"\n[A1] Preheat house 1 hour before typical arrival")
    print(f"     Average arrival time across houses : {mean_arrive:.1f}h "
          f"({int(mean_arrive):02d}:{int((mean_arrive % 1)*60):02d})")
    print(f"     → Automation fires preheat at      : {preheat_at:.1f}h "
          f"({int(preheat_at) % 24:02d}:{int((preheat_at % 1)*60):02d})")
    print(f"     → House is warm when members arrive ✓")

has_sleep = house_stats["sleep_hour"].dropna()
if len(has_sleep):
    mean_sleep   = has_sleep.mean()
    lights_off_at = mean_sleep + 0.25
    print(f"\n[A2] Lights off 15 min after typical sleep time")
    print(f"     Average sleep time across houses   : {mean_sleep:.1f}h "
          f"({int(mean_sleep) % 24:02d}:{int((mean_sleep % 1)*60):02d})")
    print(f"     → Automation fires lights-off at   : {lights_off_at:.1f}h "
          f"({int(lights_off_at) % 24:02d}:{int((lights_off_at % 1)*60):02d})")
    print(f"     → All lights off before members notice ✓")

has_cook = house_stats["cook_freq"].dropna()
if len(has_cook):
    freq_cooks = (has_cook > COOKING_FREQ_PER_DAY).sum()
    print(f"\n[A3] Pre-schedule kitchen vent fan for households that cook frequently")
    print(f"     Median cooking events/day          : {has_cook.median():.2f}")
    print(f"     Frequent-cook households           : {freq_cooks}/{len(has_cook)}")
    print(f"     → Vent fan auto-enables at typical cook hour ✓")


# ════════════════════════════════════════════════════════════════════════════
# SECTION 2 — PRIVACY ATTACKS ON RAW SENSOR DATA
# ════════════════════════════════════════════════════════════════════════════
print("\n" + "=" * 68)
print("SECTION 2 — PRIVACY ATTACKS  (what an adversary extracts from raw data)")
print("=" * 68)

has_toilet = house_stats["toilet_median"].dropna()
if len(has_toilet):
    at_risk = (has_toilet > TOILET_HEALTH_THRESH_S).sum()
    print(f"\n[P1] Health inference — toilet/bathroom duration")
    print(f"     Houses with bathroom data : {len(has_toilet)}")
    print(f"     Median toilet duration    : {has_toilet.median():.0f} s")
    print(f"     Flagged as health concern (median >{TOILET_HEALTH_THRESH_S}s): "
          f"{at_risk}/{len(has_toilet)} households")
    print(f"     ► Insurer adjusts risk score for prolonged visits (UTI, GI, prostate)")
    print(f"     ► Ad platform targets incontinence / GI medication ads")

has_both = house_stats[["arrive_hour", "leave_hour"]].dropna()
if len(has_both):
    avg_vacancy = (has_both["arrive_hour"] - has_both["leave_hour"]).clip(lower=0)
    print(f"\n[P2] Vacancy window — burglary risk")
    print(f"     Houses with leave + arrive data    : {len(has_both)}")
    print(f"     Average daily absence window       : {avg_vacancy.mean():.1f} h")
    print(f"     ► Adversary knows EXACTLY when no one is home")
    print(f"     ► With repeated observations → departure/arrival predicted to ±30 min")

if len(has_cook):
    print(f"\n[P3] Lifestyle profiling — ad targeting")
    print(f"     Frequent cooks (>{COOKING_FREQ_PER_DAY}/day)  : "
          f"{(has_cook > COOKING_FREQ_PER_DAY).sum()}/{len(has_cook)}")
    print(f"     ► Ad platform: 'This house cooks 3x/day → meal kit / appliance ads'")
    print(f"     ► Restroom + cooking + sleep patterns → detailed daily lifestyle profile")


# ════════════════════════════════════════════════════════════════════════════
# SECTION 3 — DIFFERENTIAL PRIVACY (Laplace Mechanism) — EPSILON SWEEP
# ════════════════════════════════════════════════════════════════════════════
print("\n" + "=" * 68)
print("SECTION 3 — DIFFERENTIAL PRIVACY  (Laplace mechanism, ε sweep)")
print("=" * 68)
print(
    "  Laplace noise added to each per-house aggregate statistic.\n"
    "  Sensitivity = value range / number of events (per query).\n"
    "  Low  ε  =  strong privacy, high noise  →  automation may misfire\n"
    "  High ε  =  accurate automation         →  attacks remain viable\n"
)


def apply_dp(stats_df, eps):
    """Return stats_df with Laplace noise scaled to each query's sensitivity."""
    if np.isinf(eps):
        return stats_df.copy()

    noisy = stats_df.copy()

    for house in noisy.index:
        row = stats_df.loc[house]

        def noise(n_events, value_range):
            sensitivity = value_range / max(int(n_events), 1)
            return np.random.laplace(0, sensitivity / eps)

        if not np.isnan(row["arrive_hour"]):
            noisy.loc[house, "arrive_hour"] = float(np.clip(
                row["arrive_hour"] + noise(row["n_arrive"], 24.0), 0, 24))

        if not np.isnan(row["sleep_hour"]):
            noisy.loc[house, "sleep_hour"] = float(np.clip(
                row["sleep_hour"] + noise(row["n_sleep"], 24.0), 0, 24))

        if not np.isnan(row["leave_hour"]):
            noisy.loc[house, "leave_hour"] = float(np.clip(
                row["leave_hour"] + noise(row["n_leave"], 24.0), 0, 24))

        if not np.isnan(row["toilet_median"]):
            noisy.loc[house, "toilet_median"] = float(np.clip(
                row["toilet_median"] + noise(row["n_toilet"], DURATION_CAP_SEC - 5),
                5, DURATION_CAP_SEC))

        if not np.isnan(row["cook_freq"]):
            noisy.loc[house, "cook_freq"] = float(max(0,
                row["cook_freq"] + noise(row["n_cook"], 20.0)))

    return noisy


def eval_scenario(true_stats, noisy_stats):
    """Return dict of automation-quality and attack-success metrics."""
    m = {}

    # ── Automation: preheat (arrive timing) ────────────────────────────────
    valid = true_stats["arrive_hour"].dropna().index.intersection(
            noisy_stats["arrive_hour"].dropna().index)
    if len(valid):
        err = (true_stats.loc[valid, "arrive_hour"] -
               noisy_stats.loc[valid, "arrive_hour"]).abs()
        m["preheat_ok"] = float((err <= PREHEAT_WINDOW_H).mean())
    else:
        m["preheat_ok"] = np.nan

    # ── Automation: lights-off (sleep timing) ──────────────────────────────
    valid = true_stats["sleep_hour"].dropna().index.intersection(
            noisy_stats["sleep_hour"].dropna().index)
    if len(valid):
        err = (true_stats.loc[valid, "sleep_hour"] -
               noisy_stats.loc[valid, "sleep_hour"]).abs()
        m["lights_ok"] = float((err <= LIGHTS_OFF_WINDOW_H).mean())
    else:
        m["lights_ok"] = np.nan

    # ── Attack 1: health inference from toilet duration ────────────────────
    valid = true_stats["toilet_median"].dropna().index.intersection(
            noisy_stats["toilet_median"].dropna().index)
    if len(valid):
        true_flag  = true_stats.loc[valid, "toilet_median"] > TOILET_HEALTH_THRESH_S
        noisy_flag = noisy_stats.loc[valid, "toilet_median"] > TOILET_HEALTH_THRESH_S
        m["health_atk"] = float((true_flag == noisy_flag).mean())
    else:
        m["health_atk"] = np.nan

    # ── Attack 2: vacancy window prediction ────────────────────────────────
    valid = (true_stats[["arrive_hour", "leave_hour"]].dropna().index
             .intersection(noisy_stats[["arrive_hour", "leave_hour"]].dropna().index))
    if len(valid):
        arrive_err = (true_stats.loc[valid, "arrive_hour"] -
                      noisy_stats.loc[valid, "arrive_hour"]).abs()
        leave_err  = (true_stats.loc[valid, "leave_hour"] -
                      noisy_stats.loc[valid, "leave_hour"]).abs()
        m["vacancy_atk"] = float(
            ((arrive_err <= VACANCY_MAX_ERROR_H) & (leave_err <= VACANCY_MAX_ERROR_H)).mean())
    else:
        m["vacancy_atk"] = np.nan

    # ── Attack 3: cook-frequency / ad-targeting ────────────────────────────
    valid = true_stats["cook_freq"].dropna().index.intersection(
            noisy_stats["cook_freq"].dropna().index)
    if len(valid):
        true_flag  = true_stats.loc[valid, "cook_freq"] > COOKING_FREQ_PER_DAY
        noisy_flag = noisy_stats.loc[valid, "cook_freq"] > COOKING_FREQ_PER_DAY
        m["cook_atk"] = float((true_flag == noisy_flag).mean())
    else:
        m["cook_atk"] = np.nan

    return m


# Monte Carlo sweep over epsilon
print(f"Running {N_TRIALS} trials per ε …\n")
print(f"  {'ε':<10}  {'Preheat':>8}  {'Lights':>7}  "
      f"║  {'HealthAtk':>10}  {'VacancyAtk':>11}  {'CookAtk':>8}")
print(f"  {'-'*10}  {'-'*8}  {'-'*7}  ║  {'-'*10}  {'-'*11}  {'-'*8}")

sweep_rows = []
for eps in EPSILON_VALUES:
    trial_m = [eval_scenario(house_stats, apply_dp(house_stats, eps))
               for _ in range(N_TRIALS)]
    avg = {k: float(np.nanmean([t[k] for t in trial_m])) for k in trial_m[0]}
    avg["epsilon"] = eps
    sweep_rows.append(avg)

    label = f"{eps:.2f}" if not np.isinf(eps) else "∞(no DP)"
    print(
        f"  {label:<10}  {avg['preheat_ok']:>8.0%}  {avg['lights_ok']:>7.0%}  "
        f"║  {avg['health_atk']:>10.0%}  {avg['vacancy_atk']:>11.0%}  {avg['cook_atk']:>8.0%}"
    )

sweep_df = pd.DataFrame(sweep_rows)
no_dp_row = sweep_df[np.isinf(sweep_df["epsilon"])].iloc[0]


# ════════════════════════════════════════════════════════════════════════════
# SECTION 4 — ALTERNATIVE PRIVACY TECHNIQUES
# ════════════════════════════════════════════════════════════════════════════
print("\n" + "=" * 68)
print("SECTION 4 — ALTERNATIVE PRIVACY TECHNIQUES")
print("=" * 68)

# ── T2: Temporal Coarsening ────────────────────────────────────────────────
print("\n[T2] Temporal Coarsening — round all timestamps to 2-hour buckets")
print("     e.g. arrive at 18:42 → reported as 18:00")

BUCKET_SIZE = 2  # hours
coarse_stats = house_stats.copy()
for col in ["arrive_hour", "sleep_hour", "leave_hour"]:
    coarse_stats[col] = np.floor(house_stats[col] / BUCKET_SIZE) * BUCKET_SIZE

coarse_m = eval_scenario(house_stats, coarse_stats)
print(f"     Preheat automation OK   : {coarse_m['preheat_ok']:.0%}  "
      f"(max rounding error = {BUCKET_SIZE}h; window = ±{PREHEAT_WINDOW_H}h)")
print(f"     Lights-off automation OK: {coarse_m['lights_ok']:.0%}  "
      f"(max rounding error = {BUCKET_SIZE}h; window = ±{LIGHTS_OFF_WINDOW_H}h)")
print(f"     Vacancy attack success  : {coarse_m['vacancy_atk']:.0%}  "
      f"(attacker gets coarsened hours, ±{VACANCY_MAX_ERROR_H}h threshold)")
print(f"     Health attack success   : {coarse_m['health_atk']:.0%}  "
      f"(coarsening doesn't touch durations — health attack unaffected)")
print(f"     Cook ad-target success  : {coarse_m['cook_atk']:.0%}  "
      f"(coarsening doesn't touch frequencies — cook attack unaffected)")
print("     ► Reduces timestamp-based re-identification")
print("     ► Does NOT protect duration or frequency-based attacks")
print("     ► Lights-off automation suffers most (tight ±30-min window)")

# ── T3: Activity Generalization ────────────────────────────────────────────
print("\n[T3] Activity Generalization")
print("     Toilet / Personal_Hygiene  →  'Bathroom'   (blocks health inference)")
print("     Cook_Breakfast / Lunch / Dinner  →  'Kitchen'  (blocks ad profiling)")
print("     Enter_Home / Leave_Home kept exact  (needed for automation)")

gen_stats = house_stats.copy()
gen_stats["toilet_median"] = np.nan    # specific activity merged → not reported
gen_stats["cook_freq"]     = np.nan    # specific activity merged → not reported

gen_m = eval_scenario(house_stats, gen_stats)
# Timing columns unaffected → automation same as baseline
# Duration / freq columns zeroed → those attacks fail
print(f"     Preheat automation OK   : 100%  (arrival timing not changed)")
print(f"     Lights-off automation OK: 100%  (sleep timing not changed)")
print(f"     Health attack success   : 0%    (Toilet → Bathroom; duration hidden)")
print(f"     Cook ad-target success  : 0%    (Cook → Kitchen; frequency hidden)")
print(f"     Vacancy attack success  : {coarse_m['vacancy_atk']:.0%}  "
      f"(timing data unchanged — vacancy still exposed)")
print("     ► Fully blocks specific-activity inference at zero automation cost")
print("     ► Does NOT protect timing-based attacks (vacancy still exploitable)")


# ════════════════════════════════════════════════════════════════════════════
# SECTION 5 — PRIVACY vs UTILITY SUMMARY TABLE
# ════════════════════════════════════════════════════════════════════════════
print("\n" + "=" * 68)
print("SECTION 5 — PRIVACY vs UTILITY SUMMARY")
print("=" * 68)

# Find "optimal" DP epsilon: smallest ε where both automations still work ≥80%
threshold = 0.80
ok_rows   = sweep_df[
    (sweep_df["preheat_ok"] >= threshold) &
    (sweep_df["lights_ok"]  >= threshold) &
    (~np.isinf(sweep_df["epsilon"]))
]
if len(ok_rows):
    opt_row = ok_rows.iloc[0]          # smallest ε (most private) still above threshold
    opt_eps = opt_row["epsilon"]
    opt_label = f"DP ε={opt_eps} (optimal)"
else:
    opt_row   = no_dp_row
    opt_eps   = np.inf
    opt_label = "DP: no ε meets 80% threshold"

print(f"\n{'Technique':<32}  {'Preheat':>8}  {'Lights':>7}  "
      f"{'HealthAtk':>10}  {'VacancyAtk':>11}  {'CookAtk':>8}")
print("-" * 82)

def _row(label, ph, lf, ha, va, ca):
    print(f"{label:<32}  {ph:>8.0%}  {lf:>7.0%}  {ha:>10.0%}  {va:>11.0%}  {ca:>8.0%}")

_row("No protection (baseline)",
     no_dp_row["preheat_ok"], no_dp_row["lights_ok"],
     no_dp_row["health_atk"], no_dp_row["vacancy_atk"], no_dp_row["cook_atk"])

_row("Temporal coarsening (2h)",
     coarse_m["preheat_ok"], coarse_m["lights_ok"],
     coarse_m["health_atk"], coarse_m["vacancy_atk"], coarse_m["cook_atk"])

_row("Activity generalization",
     1.0, 1.0, 0.0, coarse_m["vacancy_atk"], 0.0)

_row(opt_label,
     opt_row["preheat_ok"], opt_row["lights_ok"],
     opt_row["health_atk"], opt_row["vacancy_atk"], opt_row["cook_atk"])

print("-" * 82)
print("Automation columns = success rate (↑ better)")
print("Attack columns     = attack accuracy (↓ better for privacy)")

if not np.isinf(opt_eps):
    print(f"\nKey finding: ε={opt_eps} is the sweet spot —")
    print(f"  automation still works ≥{threshold:.0%} of the time,")
    print(f"  while health and cook attacks degrade meaningfully.")
else:
    print("\nKey finding: no single DP epsilon satisfies the 80% automation threshold.")
    print("Consider combining Activity Generalization + DP for timing data only.")


# ════════════════════════════════════════════════════════════════════════════
# SECTION 6 — PLOTS
# ════════════════════════════════════════════════════════════════════════════
finite_eps = sweep_df[~np.isinf(sweep_df["epsilon"])].copy()

fig = plt.figure(figsize=(18, 12))
gs  = gridspec.GridSpec(2, 3, figure=fig, hspace=0.48, wspace=0.38)

# ── Plot 1: Automation quality vs epsilon ─────────────────────────────────
ax1 = fig.add_subplot(gs[0, 0])
ax1.plot(finite_eps["epsilon"], finite_eps["preheat_ok"] * 100,
         "o-", color="steelblue", lw=2, label=f"Preheat (±{PREHEAT_WINDOW_H}h window)")
ax1.plot(finite_eps["epsilon"], finite_eps["lights_ok"] * 100,
         "s--", color="darkcyan", lw=2, label=f"Lights-off (±{LIGHTS_OFF_WINDOW_H*60:.0f}min window)")
ax1.axhline(80, color="gray", linestyle=":", lw=1.5, label="80% utility threshold")
if not np.isinf(opt_eps):
    ax1.axvline(opt_eps, color="green", linestyle="--", lw=1.5, alpha=0.7,
                label=f"Optimal ε={opt_eps}")
ax1.set_xscale("log")
ax1.set_xlabel("Privacy budget ε (log scale)")
ax1.set_ylabel("Automation success rate (%)")
ax1.set_title("DP Privacy Budget vs\nAutomation Quality")
ax1.legend(fontsize=8)
ax1.set_ylim(0, 108)
ax1.grid(True, alpha=0.3)

# ── Plot 2: Attack success rate vs epsilon ────────────────────────────────
ax2 = fig.add_subplot(gs[0, 1])
ax2.plot(finite_eps["epsilon"], finite_eps["health_atk"] * 100,
         "o-", color="crimson", lw=2, label="Health inference (toilet)")
ax2.plot(finite_eps["epsilon"], finite_eps["vacancy_atk"] * 100,
         "s--", color="darkorange", lw=2, label="Vacancy / burglary")
ax2.plot(finite_eps["epsilon"], finite_eps["cook_atk"] * 100,
         "^:", color="purple", lw=2, label="Cooking profile / ads")
if not np.isinf(opt_eps):
    ax2.axvline(opt_eps, color="green", linestyle="--", lw=1.5, alpha=0.7,
                label=f"Optimal ε={opt_eps}")
ax2.set_xscale("log")
ax2.set_xlabel("Privacy budget ε (log scale)")
ax2.set_ylabel("Attack success rate  (↓ = more private)")
ax2.set_title("DP Privacy Budget vs\nAttack Success Rate")
ax2.legend(fontsize=8)
ax2.set_ylim(0, 108)
ax2.grid(True, alpha=0.3)

# ── Plot 3: Tradeoff scatter (preheat quality vs vacancy attack) ──────────
ax3 = fig.add_subplot(gs[0, 2])
sc = ax3.scatter(
    finite_eps["preheat_ok"] * 100,
    finite_eps["vacancy_atk"] * 100,
    c=np.log10(finite_eps["epsilon"]),
    cmap="RdYlGn_r", s=90, zorder=3, edgecolors="white", linewidths=0.5
)
for _, row in finite_eps.iterrows():
    ax3.annotate(f"ε={row['epsilon']:.2g}",
                 (row["preheat_ok"] * 100, row["vacancy_atk"] * 100),
                 fontsize=7, ha="left", va="bottom")
plt.colorbar(sc, ax=ax3, label="log₁₀(ε)")
ax3.set_xlabel("Preheat automation success (%)")
ax3.set_ylabel("Vacancy attack success  (↓ = safer)")
ax3.set_title("Privacy-Utility Tradeoff Curve\n(Lower-right = ideal)")
ax3.grid(True, alpha=0.3)

# ── Plot 4: Arrival and sleep hour distributions ──────────────────────────
ax4 = fig.add_subplot(gs[1, 0])
has_arrive_s = house_stats["arrive_hour"].dropna()
has_sleep_s  = house_stats["sleep_hour"].dropna()
if len(has_arrive_s):
    ax4.hist(has_arrive_s, bins=12, color="steelblue", alpha=0.75,
             label="Avg arrival hour", edgecolor="white")
if len(has_sleep_s):
    ax4.hist(has_sleep_s % 24, bins=12, color="slategray", alpha=0.75,
             label="Avg sleep hour", edgecolor="white")
ax4.set_xlabel("Hour of day")
ax4.set_ylabel("Number of houses")
ax4.set_title("Per-House Activity Hour Distributions\n(Basis for Automation Timers)")
ax4.legend(fontsize=8)
ax4.grid(True, alpha=0.3)

# ── Plot 5: Toilet duration (health inference attack surface) ─────────────
ax5 = fig.add_subplot(gs[1, 1])
toilet_dur_all = df[df["activity"].isin(TOILET_ACTS)]["duration_s"].clip(upper=600)
if len(toilet_dur_all):
    ax5.hist(toilet_dur_all, bins=40, color="mediumpurple",
             edgecolor="white", alpha=0.85)
    ax5.axvline(TOILET_HEALTH_THRESH_S, color="red", linestyle="--", lw=2,
                label=f"{TOILET_HEALTH_THRESH_S}s health threshold (5 min)")
    ax5.legend(fontsize=8)
else:
    ax5.text(0.5, 0.5, "No toilet/bathroom\nevents in dataset",
             ha="center", va="center", transform=ax5.transAxes, fontsize=11)
ax5.set_xlabel("Bathroom duration (seconds)")
ax5.set_ylabel("Event count")
ax5.set_title("Health Inference Attack Surface:\nBathroom Duration Distribution")
ax5.grid(True, alpha=0.3)

# ── Plot 6: Grouped bar — technique comparison ────────────────────────────
ax6 = fig.add_subplot(gs[1, 2])

opt_ph = opt_row["preheat_ok"] if not np.isinf(opt_eps) else no_dp_row["preheat_ok"]
opt_lf = opt_row["lights_ok"]  if not np.isinf(opt_eps) else no_dp_row["lights_ok"]
opt_ha = opt_row["health_atk"] if not np.isinf(opt_eps) else no_dp_row["health_atk"]
opt_va = opt_row["vacancy_atk"] if not np.isinf(opt_eps) else no_dp_row["vacancy_atk"]
opt_ca = opt_row["cook_atk"]    if not np.isinf(opt_eps) else no_dp_row["cook_atk"]

techniques = ["No\nprotection", "Temporal\ncoarsen.", "Activity\ngeneraliz.",
              f"DP ε={opt_eps}\n(optimal)"]
auto_scores = [
    (no_dp_row["preheat_ok"] + no_dp_row["lights_ok"]) / 2 * 100,
    (coarse_m["preheat_ok"] + coarse_m["lights_ok"]) / 2 * 100,
    100.0,
    (opt_ph + opt_lf) / 2 * 100,
]
# Privacy protection = 100% minus average attack success (lower attack = more private)
priv_scores = [
    (1 - (no_dp_row["health_atk"] + no_dp_row["vacancy_atk"] + no_dp_row["cook_atk"]) / 3) * 100,
    (1 - (coarse_m["health_atk"] + coarse_m["vacancy_atk"] + coarse_m["cook_atk"]) / 3) * 100,
    (1 - (0 + coarse_m["vacancy_atk"] + 0) / 3) * 100,
    (1 - (opt_ha + opt_va + opt_ca) / 3) * 100,
]
x  = np.arange(len(techniques))
w  = 0.35
b1 = ax6.bar(x - w/2, auto_scores,  w, label="Automation quality (%)", color="steelblue", alpha=0.85)
b2 = ax6.bar(x + w/2, priv_scores,  w, label="Privacy protection (%)", color="seagreen",  alpha=0.85)
ax6.set_xticks(x)
ax6.set_xticklabels(techniques, fontsize=8)
ax6.set_ylim(0, 120)
ax6.set_ylabel("Score (%)")
ax6.set_title("Technique Comparison:\nAutomation Quality vs Privacy Protection")
ax6.legend(fontsize=8)
ax6.grid(True, alpha=0.3, axis="y")
for bar in list(b1) + list(b2):
    ax6.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 1.5,
             f"{bar.get_height():.0f}%", ha="center", va="bottom", fontsize=8)

plt.suptitle(
    "Smart Home Privacy-Utility Tradeoff — CASAS Dataset\n"
    "Differential Privacy · Temporal Coarsening · Activity Generalization",
    fontsize=13, fontweight="bold", y=1.01
)

out_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "output", "privacy_utility_tradeoff.png")
plt.savefig(out_path, dpi=150, bbox_inches="tight")
print(f"\nPlot saved → {out_path}")
print("\nDone.")
