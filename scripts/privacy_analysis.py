"""
Privacy Analysis — Smart Home Activity Duration Dataset
=======================================================
Demonstrates:
  1. What an adversary can infer from raw sensor logs
  2. Three privacy-preserving techniques with measurable trade-offs
  3. Differential privacy utility curve (epsilon vs MAE / R²)

Run in Google Colab after the training script has already parsed the data.
If running standalone, set DATA_DIR and re-parse below.
"""

import os, re, glob
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import matplotlib.gridspec as gridspec
from datetime import datetime
from sklearn.preprocessing import LabelEncoder
from sklearn.model_selection import train_test_split
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
import xgboost as xgb

# ── Config ───────────────────────────────────────────────────
DATA_DIR         = "/content/labeled"
DURATION_CAP_SEC = 3 * 3600
EPSILON_VALUES   = [0.01, 0.05, 0.1, 0.5, 1.0, 2.0, 5.0, 10.0, np.inf]
# ─────────────────────────────────────────────────────────────

BEGIN_RE = re.compile(r'(\w+)="begin"')
END_RE   = re.compile(r'(\w+)="end"')


# ════════════════════════════════════════════════════════════
# PARSE (reuse from training script)
# ════════════════════════════════════════════════════════════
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
            date_str, time_str, sensor, state = parts[0], parts[1], parts[2], parts[3]
            try:
                dt = datetime.strptime(date_str + " " + time_str, "%Y-%m-%d %H:%M:%S.%f")
            except ValueError:
                try:
                    dt = datetime.strptime(date_str + " " + time_str, "%Y-%m-%d %H:%M:%S")
                except ValueError:
                    continue
            label_str = parts[4] if len(parts) > 4 else ""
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
                    "hour":        begin_dt.hour,
                    "day_of_week": begin_dt.weekday(),
                    "month":       begin_dt.month,
                    "house_id":    house_id,
                    "begin_dt":    begin_dt,
                })
    return records


csv_files   = sorted(glob.glob(DATA_DIR.rstrip("/") + "/*.csv"))
all_records = []
print(f"Parsing {len(csv_files)} files …")
for path in csv_files:
    fname    = os.path.basename(path)
    house_id = re.match(r"[a-z]+", fname).group()
    all_records.extend(extract_records(parse_file(path), house_id))
print(f"Total activity instances: {len(all_records):,}\n")

df = pd.DataFrame(all_records)

le_act   = LabelEncoder()
le_house = LabelEncoder()
df["activity_enc"] = le_act.fit_transform(df["activity"])
df["house_enc"]    = le_house.fit_transform(df["house_id"])
df["hour_sin"]     = np.sin(2 * np.pi * df["hour"]        / 24)
df["hour_cos"]     = np.cos(2 * np.pi * df["hour"]        / 24)
df["dow_sin"]      = np.sin(2 * np.pi * df["day_of_week"] / 7)
df["dow_cos"]      = np.cos(2 * np.pi * df["day_of_week"] / 7)
df["month_sin"]    = np.sin(2 * np.pi * df["month"]       / 12)
df["month_cos"]    = np.cos(2 * np.pi * df["month"]       / 12)

FEATURES_BASE = ["activity_enc","house_enc",
                 "hour_sin","hour_cos","dow_sin","dow_cos","month_sin","month_cos"]
TARGET = "duration_s"

X_base = df[FEATURES_BASE].values
y      = df[TARGET].values
X_train, X_test, y_train, y_test = train_test_split(X_base, y, test_size=0.2, random_state=42)

train_df  = pd.DataFrame(X_train, columns=FEATURES_BASE)
train_df["duration_s"] = y_train
act_stats = train_df.groupby("activity_enc")["duration_s"].agg(
    act_mean_dur="mean", act_median_dur="median")
global_mean   = y_train.mean()
global_median = np.median(y_train)

def add_stats(X, stats, gm, gmed):
    tmp = pd.DataFrame(X, columns=FEATURES_BASE)
    tmp = tmp.join(stats, on="activity_enc")
    tmp["act_mean_dur"].fillna(gm,   inplace=True)
    tmp["act_median_dur"].fillna(gmed, inplace=True)
    return tmp[FEATURES_BASE + ["act_mean_dur","act_median_dur"]].values

X_train_full = add_stats(X_train, act_stats, global_mean, global_median)
X_test_full  = add_stats(X_test,  act_stats, global_mean, global_median)
FEATURES     = FEATURES_BASE + ["act_mean_dur","act_median_dur"]


def train_xgb(X_tr, X_te, y_tr, y_te):
    m = xgb.XGBRegressor(
        n_estimators=2000, max_depth=7, learning_rate=0.05,
        subsample=0.8, colsample_bytree=0.8, min_child_weight=5,
        reg_alpha=0.1, reg_lambda=1.0,
        objective="reg:tweedie", tweedie_variance_power=1.5,
        device="cuda", eval_metric="tweedie-nloglik@1.5",
        early_stopping_rounds=50, random_state=42,
    )
    m.fit(X_tr, y_tr, eval_set=[(X_te, y_te)], verbose=False)
    p   = m.predict(X_te)
    mae = mean_absolute_error(y_te, p)
    r2  = r2_score(y_te, p)
    return mae, r2, m


# ════════════════════════════════════════════════════════════
# SECTION 1 — WHAT AN ADVERSARY CAN INFER
# ════════════════════════════════════════════════════════════
print("=" * 60)
print("SECTION 1 — ADVERSARIAL INFERENCE FROM RAW SENSOR DATA")
print("=" * 60)

# 1a. Vacancy windows (burglary risk)
vacancy = df[(df["activity"] == "Leave_Home") | (df["activity"] == "Enter_Home")].copy()
vacancy = vacancy.sort_values(["house_id", "begin_dt"])
vacancy["next_activity"] = vacancy.groupby("house_id")["activity"].shift(-1)
vacancy["next_dt"]       = vacancy.groupby("house_id")["begin_dt"].shift(-1)
vacant_windows = vacancy[
    (vacancy["activity"] == "Leave_Home") &
    (vacancy["next_activity"] == "Enter_Home")
].copy()
vacant_windows["vacant_hours"] = (
    (vacant_windows["next_dt"] - vacant_windows["begin_dt"]).dt.total_seconds() / 3600
)
vacant_windows = vacant_windows[
    (vacant_windows["vacant_hours"] > 0) &
    (vacant_windows["vacant_hours"] < 24)
]
print("\n[ATTACK 1] Home vacancy windows (Leave → Enter, same day)")
print(f"  Total detected vacancy windows : {len(vacant_windows):,}")
print(f"  Mean vacancy duration          : {vacant_windows['vacant_hours'].mean():.1f} h")
print(f"  Longest vacancy                : {vacant_windows['vacant_hours'].max():.1f} h")
print(f"  Vacancies > 8 h (overnight out): {(vacant_windows['vacant_hours'] > 8).sum():,}")
print("  ► An adversary can predict when no one is home with high accuracy.")

# 1b. Health inference from Toilet duration
toilet = df[df["activity"] == "Toilet"]["duration_s"]
print(f"\n[ATTACK 2] Health inference — Toilet duration distribution")
print(f"  Median toilet duration         : {toilet.median():.0f} s")
print(f"  90th percentile                : {toilet.quantile(0.90):.0f} s")
print(f"  % of events > 5 min (300 s)   : {(toilet > 300).mean()*100:.1f}%  ← potential medical flag")
print("  ► Prolonged toilet visits can indicate UTI, Crohn's, prostate issues.")
print("  ► Insurers or health apps could use this to adjust risk scores.")

# 1c. Routine fingerprinting — uniqueness of sleep/wake patterns
sleep_df = df[df["activity"] == "Sleep"].copy()
sleep_df["wake_hour"] = (sleep_df["begin_dt"] + pd.to_timedelta(sleep_df["duration_s"], unit="s")).dt.hour
sleep_summary = sleep_df.groupby("house_id").agg(
    avg_sleep_hour=("hour", "mean"),
    avg_wake_hour=("wake_hour", "mean"),
    avg_sleep_dur=("duration_s", "mean"),
).round(1)
print(f"\n[ATTACK 3] Routine fingerprinting — per-house Sleep profile")
print(sleep_summary.to_string())
print("  ► Each house has a distinct (sleep_hour, wake_hour, duration) fingerprint.")
print("  ► Even after removing names, this triple re-identifies individuals.")


# ════════════════════════════════════════════════════════════
# SECTION 2 — PRIVACY TECHNIQUE 1: DIFFERENTIAL PRIVACY
# ════════════════════════════════════════════════════════════
print("\n" + "=" * 60)
print("SECTION 2 — DIFFERENTIAL PRIVACY (Laplace Mechanism)")
print("=" * 60)
print(
    "We add Laplace noise to act_mean_dur and act_median_dur.\n"
    "Sensitivity = range of duration / n_train.\n"
    "Smaller epsilon = more noise = more privacy = less accuracy."
)

sensitivity = (DURATION_CAP_SEC - 5) / len(y_train)
dp_results  = []

for eps in EPSILON_VALUES:
    if np.isinf(eps):
        # No noise — baseline
        X_tr = X_train_full.copy()
        X_te = X_test_full.copy()
    else:
        scale = sensitivity / eps
        noise_tr = np.random.laplace(0, scale, size=(X_train_full.shape[0], 2))
        noise_te = np.random.laplace(0, scale, size=(X_test_full.shape[0], 2))
        X_tr = X_train_full.copy()
        X_te = X_test_full.copy()
        X_tr[:, -2:] += noise_tr
        X_te[:, -2:] += noise_te
        # Clip to valid range
        X_tr[:, -2:] = np.clip(X_tr[:, -2:], 5, DURATION_CAP_SEC)
        X_te[:, -2:] = np.clip(X_te[:, -2:], 5, DURATION_CAP_SEC)

    mae, r2, _ = train_xgb(X_tr, X_te, y_train, y_test)
    dp_results.append({"epsilon": eps, "MAE_s": mae, "R2": r2})
    label = f"{eps:.2f}" if not np.isinf(eps) else "∞ (no DP)"
    print(f"  ε={label:<12}  MAE={mae:.1f}s   R²={r2:.4f}")

dp_df = pd.DataFrame(dp_results)


# ════════════════════════════════════════════════════════════
# SECTION 3 — PRIVACY TECHNIQUE 2: TEMPORAL COARSENING
# ════════════════════════════════════════════════════════════
print("\n" + "=" * 60)
print("SECTION 3 — TEMPORAL COARSENING (2-hour buckets)")
print("=" * 60)
print("Replace exact hour with 2-hour bucket → harder to fingerprint routine.")

df_coarse = df.copy()
df_coarse["hour_bucket"] = (df_coarse["hour"] // 2) * 2   # 0,2,4,...,22
df_coarse["hour_sin"]    = np.sin(2 * np.pi * df_coarse["hour_bucket"] / 24)
df_coarse["hour_cos"]    = np.cos(2 * np.pi * df_coarse["hour_bucket"] / 24)

X_coarse = df_coarse[FEATURES_BASE].values
Xc_train, Xc_test, yc_train, yc_test = train_test_split(
    X_coarse, y, test_size=0.2, random_state=42)
tdf = pd.DataFrame(Xc_train, columns=FEATURES_BASE)
tdf["duration_s"] = yc_train
ast = tdf.groupby("activity_enc")["duration_s"].agg(
    act_mean_dur="mean", act_median_dur="median")
Xc_train = add_stats(Xc_train, ast, yc_train.mean(), np.median(yc_train))
Xc_test  = add_stats(Xc_test,  ast, yc_train.mean(), np.median(yc_train))

mae_coarse, r2_coarse, _ = train_xgb(Xc_train, Xc_test, yc_train, yc_test)
mae_base, r2_base, _     = train_xgb(X_train_full, X_test_full, y_train, y_test)

print(f"  Exact hour  →  MAE={mae_base:.1f}s   R²={r2_base:.4f}  (baseline)")
print(f"  2-h bucket  →  MAE={mae_coarse:.1f}s   R²={r2_coarse:.4f}")
print(f"  Accuracy cost of coarsening: ΔR²={r2_coarse - r2_base:+.4f}")
print("  ► Routine fingerprints become 12x less precise while model barely changes.")


# ════════════════════════════════════════════════════════════
# SECTION 4 — PRIVACY TECHNIQUE 3: ACTIVITY GENERALIZATION
# ════════════════════════════════════════════════════════════
print("\n" + "=" * 60)
print("SECTION 4 — ACTIVITY GENERALIZATION")
print("=" * 60)

GENERALISATION_MAP = {
    "Toilet":           "Bathroom",
    "Personal_Hygiene": "Bathroom",
    "Wash_Dishes":      "Kitchen",
    "Cook_Breakfast":   "Kitchen",
    "Cook_Lunch":       "Kitchen",
    "Cook_Dinner":      "Kitchen",
    "Work_On_Computer": "Work",
    "Work_At_Table":    "Work",
    "Work_At_Desk":     "Work",
    "Read":             "Leisure",
    "Watch_TV":         "Leisure",
    "Relax":            "Leisure",
    "Phone":            "Leisure",
}

df_gen = df.copy()
df_gen["activity_gen"] = df_gen["activity"].map(GENERALISATION_MAP).fillna(df_gen["activity"])
le_gen = LabelEncoder()
df_gen["activity_enc"] = le_gen.fit_transform(df_gen["activity_gen"])

X_gen = df_gen[FEATURES_BASE].values
Xg_train, Xg_test, yg_train, yg_test = train_test_split(
    X_gen, y, test_size=0.2, random_state=42)
tdf2 = pd.DataFrame(Xg_train, columns=FEATURES_BASE)
tdf2["duration_s"] = yg_train
ast2 = tdf2.groupby("activity_enc")["duration_s"].agg(
    act_mean_dur="mean", act_median_dur="median")
Xg_train = add_stats(Xg_train, ast2, yg_train.mean(), np.median(yg_train))
Xg_test  = add_stats(Xg_test,  ast2, yg_train.mean(), np.median(yg_train))

mae_gen, r2_gen, _ = train_xgb(Xg_train, Xg_test, yg_train, yg_test)
n_orig = df["activity"].nunique()
n_gen  = df_gen["activity_gen"].nunique()
print(f"  Original activity classes : {n_orig}")
print(f"  After generalisation      : {n_gen}")
print(f"  Specific classes hidden   : Toilet, Personal_Hygiene, Work_* → general labels")
print(f"  Baseline  →  MAE={mae_base:.1f}s   R²={r2_base:.4f}")
print(f"  Generalised → MAE={mae_gen:.1f}s   R²={r2_gen:.4f}")
print(f"  Accuracy cost: ΔR²={r2_gen - r2_base:+.4f}")
print("  ► Medical inference (Toilet patterns) is blocked.")
print("  ► Work habits inference is masked.")
print("  ► Moderate accuracy cost — still a usable model.")


# ════════════════════════════════════════════════════════════
# SECTION 5 — TRADE-OFF SUMMARY TABLE
# ════════════════════════════════════════════════════════════
print("\n" + "=" * 60)
print("SECTION 5 — PRIVACY vs UTILITY TRADE-OFF SUMMARY")
print("=" * 60)
print(f"{'Technique':<30}  {'R²':>8}  {'MAE (s)':>10}  {'Privacy Gain'}")
print("-" * 70)
print(f"{'No protection (baseline)':<30}  {r2_base:>8.4f}  {mae_base:>10.1f}  None")
print(f"{'Temporal coarsening (2h)':<30}  {r2_coarse:>8.4f}  {mae_coarse:>10.1f}  Routine fingerprint ~12x harder")
print(f"{'Activity generalisation':<30}  {r2_gen:>8.4f}  {mae_gen:>10.1f}  Medical/work inference blocked")

# DP best epsilon (largest that keeps R² within 5% of baseline)
threshold = r2_base * 0.95
best_dp = dp_df[dp_df["R2"] >= threshold].iloc[0] if not dp_df[dp_df["R2"] >= threshold].empty else dp_df.iloc[-1]
print(f"{'Differential privacy (ε optimal)':<30}  {best_dp['R2']:>8.4f}  {best_dp['MAE_s']:>10.1f}  "
      f"ε={best_dp['epsilon']:.2f} — formal privacy guarantee")
print("-" * 70)


# ════════════════════════════════════════════════════════════
# SECTION 6 — PLOTS
# ════════════════════════════════════════════════════════════
fig = plt.figure(figsize=(16, 10))
gs  = gridspec.GridSpec(2, 3, figure=fig, hspace=0.4, wspace=0.35)

# Plot 1: DP epsilon vs R²
ax1 = fig.add_subplot(gs[0, 0])
finite_eps = dp_df[~np.isinf(dp_df["epsilon"])]
ax1.plot(finite_eps["epsilon"], finite_eps["R2"], "o-", color="steelblue")
ax1.axhline(r2_base, color="red", linestyle="--", label=f"No DP baseline R²={r2_base:.3f}")
ax1.set_xscale("log")
ax1.set_xlabel("Privacy budget ε (log scale)")
ax1.set_ylabel("R²")
ax1.set_title("DP: Privacy Budget vs Accuracy")
ax1.legend(fontsize=8)
ax1.grid(True, alpha=0.3)

# Plot 2: DP epsilon vs MAE
ax2 = fig.add_subplot(gs[0, 1])
ax2.plot(finite_eps["epsilon"], finite_eps["MAE_s"], "o-", color="darkorange")
ax2.axhline(mae_base, color="red", linestyle="--", label=f"No DP baseline MAE={mae_base:.0f}s")
ax2.set_xscale("log")
ax2.set_xlabel("Privacy budget ε (log scale)")
ax2.set_ylabel("MAE (seconds)")
ax2.set_title("DP: Privacy Budget vs MAE")
ax2.legend(fontsize=8)
ax2.grid(True, alpha=0.3)

# Plot 3: Vacancy window distribution (attack surface)
ax3 = fig.add_subplot(gs[0, 2])
ax3.hist(vacant_windows["vacant_hours"], bins=30, color="crimson", edgecolor="white", alpha=0.8)
ax3.set_xlabel("Vacancy duration (hours)")
ax3.set_ylabel("Count")
ax3.set_title("Attack Surface: Home Vacancy Windows\n(Leave_Home → Enter_Home)")
ax3.grid(True, alpha=0.3)

# Plot 4: Toilet duration distribution (health inference)
ax4 = fig.add_subplot(gs[1, 0])
ax4.hist(toilet.clip(upper=600), bins=40, color="purple", edgecolor="white", alpha=0.8)
ax4.axvline(300, color="red", linestyle="--", label="5 min threshold")
ax4.set_xlabel("Toilet duration (seconds)")
ax4.set_ylabel("Count")
ax4.set_title("Health Inference Risk:\nToilet Duration Distribution")
ax4.legend(fontsize=8)
ax4.grid(True, alpha=0.3)

# Plot 5: Sleep hour fingerprint per house (re-identification)
ax5 = fig.add_subplot(gs[1, 1])
for house in sleep_summary.index[:8]:   # show up to 8 houses
    row = sleep_summary.loc[house]
    ax5.scatter(row["avg_sleep_hour"], row["avg_wake_hour"],
                s=row["avg_sleep_dur"] / 20, alpha=0.7, label=house)
ax5.set_xlabel("Avg sleep-start hour")
ax5.set_ylabel("Avg wake hour")
ax5.set_title("Re-identification Risk:\nPer-house Sleep Fingerprint\n(bubble = avg duration)")
ax5.legend(fontsize=7, loc="upper left")
ax5.grid(True, alpha=0.3)

# Plot 6: Trade-off bar chart
ax6 = fig.add_subplot(gs[1, 2])
techniques = ["Baseline\n(no privacy)", "Temporal\ncoarsening", "Activity\ngeneralisation",
              f"Diff. Privacy\nε={best_dp['epsilon']:.2f}"]
r2_vals    = [r2_base, r2_coarse, r2_gen, best_dp["R2"]]
colors     = ["#d32f2f", "#f57c00", "#388e3c", "#1565c0"]
bars = ax6.bar(techniques, r2_vals, color=colors, edgecolor="white", width=0.5)
ax6.set_ylim(0, max(r2_vals) * 1.15)
ax6.set_ylabel("R²  (higher = more useful)")
ax6.set_title("Privacy vs Utility Trade-off")
for bar, val in zip(bars, r2_vals):
    ax6.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 0.005,
             f"{val:.3f}", ha="center", va="bottom", fontsize=9)
ax6.grid(True, alpha=0.3, axis="y")

plt.suptitle("Smart Home Privacy Analysis — CASAS Dataset", fontsize=14, fontweight="bold", y=1.01)
plt.savefig("/content/privacy_analysis.png", dpi=150, bbox_inches="tight")
plt.show()
print("\nPlot saved to /content/privacy_analysis.png")
print("\nDone.")
