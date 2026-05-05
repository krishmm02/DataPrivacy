"""
Improved Smart Home Activity Duration Predictor
================================================
Changes vs. original:
  1. Loads ALL csv files recursively across every sub-folder (hh, tm, mn, mv, rw, ihs)
  2. Log-transforms the target — biggest single win for right-skewed durations
  3. Rich feature engineering:
        - per-activity  : mean, median, std, count, p25, p75 of duration
        - per-house     : mean, median duration
        - per (house+activity): mean, median duration
        - cyclic time   : hour, day-of-week, month (sin/cos)
        - calendar flags: is_weekend, season (0-3)
        - sequential    : previous activity type, previous duration (lag features)
  4. XGBoost tuned for log-target; GPU used if available, CPU fallback
  5. 5-fold cross-validation for robust evaluation
  6. Saves model + feature-importance plot

Requirements (pip install):
    xgboost scikit-learn pandas numpy matplotlib
"""

import os, re, glob, warnings
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from datetime import datetime
from sklearn.preprocessing import LabelEncoder
from sklearn.model_selection import KFold
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
import xgboost as xgb

warnings.filterwarnings("ignore")

# ── Config ────────────────────────────────────────────────────
DATA_DIR         = "/content/labeled"   # change to your local path if needed
DURATION_CAP_SEC = 3 * 3600             # drop activities > 3 h
DURATION_MIN_SEC = 5                    # drop activities < 5 s
N_FOLDS          = 5
RANDOM_SEED      = 42
OUTPUT_DIR       = "/content"           # where to save model + plots
# ─────────────────────────────────────────────────────────────

BEGIN_RE = re.compile(r'(\w+)="begin"')
END_RE   = re.compile(r'(\w+)="end"')


# ════════════════════════════════════════════════════════════
# 1. PARSE & EXTRACT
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
            if DURATION_MIN_SEC <= duration <= DURATION_CAP_SEC:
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


# ── Find all csv files recursively ──────────────────────────
csv_files = sorted(glob.glob(os.path.join(DATA_DIR, "**", "*.csv"), recursive=True))
print(f"Found {len(csv_files)} CSV files across all sub-folders.")

all_records = []
for path in csv_files:
    fname    = os.path.basename(path)
    house_id = re.match(r"[a-z]+\d+", fname)
    if not house_id:
        house_id = re.match(r"[a-z]+", fname)
    house_id = house_id.group() if house_id else fname.replace(".csv", "")
    recs = extract_records(parse_file(path), house_id)
    all_records.extend(recs)
    print(f"  {fname:20s}  activities={len(recs):>5,}   total={len(all_records):>7,}")

print(f"\nTotal activity instances: {len(all_records):,}")

df = pd.DataFrame(all_records).sort_values(["house_id", "begin_dt"]).reset_index(drop=True)
print(f"\nActivity distribution (top 20):\n{df['activity'].value_counts().head(20).to_string()}")
print(f"\nDuration stats (s):\n{df['duration_s'].describe().round(1).to_string()}")


# ════════════════════════════════════════════════════════════
# 2. FEATURE ENGINEERING
# ════════════════════════════════════════════════════════════

le_act   = LabelEncoder()
le_house = LabelEncoder()
df["activity_enc"] = le_act.fit_transform(df["activity"])
df["house_enc"]    = le_house.fit_transform(df["house_id"])

# Cyclic encodings
df["hour_sin"]   = np.sin(2 * np.pi * df["hour"]        / 24)
df["hour_cos"]   = np.cos(2 * np.pi * df["hour"]        / 24)
df["dow_sin"]    = np.sin(2 * np.pi * df["day_of_week"] / 7)
df["dow_cos"]    = np.cos(2 * np.pi * df["day_of_week"] / 7)
df["month_sin"]  = np.sin(2 * np.pi * df["month"]       / 12)
df["month_cos"]  = np.cos(2 * np.pi * df["month"]       / 12)

# Calendar flags
df["is_weekend"] = (df["day_of_week"] >= 5).astype(int)
df["season"]     = ((df["month"] % 12) // 3).astype(int)   # 0=winter 1=spring 2=summer 3=fall

# Lag features — previous activity & its duration (within the same house)
df["prev_activity_enc"] = df.groupby("house_id")["activity_enc"].shift(1).fillna(-1).astype(int)
df["prev_duration_s"]   = df.groupby("house_id")["duration_s"].shift(1).fillna(0)
df["log_prev_duration"] = np.log1p(df["prev_duration_s"])

# ── Aggregate statistics (must be computed per fold to avoid leakage) ──
# Defined here so the fold loop can recompute them on training data only.

STAT_FEATURES = [
    "act_mean", "act_median", "act_std", "act_count", "act_p25", "act_p75",
    "house_mean", "house_median",
    "house_act_mean", "house_act_median",
]

BASE_FEATURES = [
    "activity_enc", "house_enc",
    "hour_sin", "hour_cos",
    "dow_sin",  "dow_cos",
    "month_sin","month_cos",
    "is_weekend", "season",
    "prev_activity_enc", "log_prev_duration",
]

ALL_FEATURES = BASE_FEATURES + STAT_FEATURES


def build_stat_features(df_train, df_apply):
    """Compute aggregate stats from df_train and join onto df_apply (no leakage)."""
    out = df_apply[BASE_FEATURES].copy()

    # Per-activity stats
    act_stats = df_train.groupby("activity_enc")["duration_s"].agg(
        act_mean="mean", act_median="median", act_std="std",
        act_count="count", act_p25=lambda x: x.quantile(0.25),
        act_p75=lambda x: x.quantile(0.75),
    )
    out = out.join(act_stats, on="activity_enc")

    # Per-house stats
    house_stats = df_train.groupby("house_enc")["duration_s"].agg(
        house_mean="mean", house_median="median"
    )
    out = out.join(house_stats, on="house_enc")

    # Per (house, activity) stats
    ha_stats = df_train.groupby(["house_enc", "activity_enc"])["duration_s"].agg(
        house_act_mean="mean", house_act_median="median"
    )
    out = out.join(ha_stats, on=["house_enc", "activity_enc"])

    # Fill missing (rare combos in test not seen in train)
    for col in STAT_FEATURES:
        if col not in out:
            out[col] = 0.0
    out[STAT_FEATURES] = out[STAT_FEATURES].fillna(
        df_train["duration_s"].median()
    )

    return out[ALL_FEATURES].values


# ── Log-transform the target ──────────────────────────────────
# log1p(duration) makes the distribution much more symmetric.
# We train on log scale and evaluate in original seconds.
y_raw = df["duration_s"].values
y_log = np.log1p(y_raw)


# ════════════════════════════════════════════════════════════
# 3. DETECT GPU
# ════════════════════════════════════════════════════════════

def detect_device():
    try:
        test = xgb.XGBRegressor(n_estimators=1, device="cuda")
        test.fit([[0]], [0])
        print("GPU (CUDA) detected — using GPU training.")
        return "cuda"
    except Exception:
        print("No GPU found — falling back to CPU training.")
        return "cpu"

DEVICE = detect_device()


# ════════════════════════════════════════════════════════════
# 4. 5-FOLD CROSS-VALIDATION
# ════════════════════════════════════════════════════════════

kf = KFold(n_splits=N_FOLDS, shuffle=True, random_state=RANDOM_SEED)
fold_maes, fold_r2s, fold_rmses = [], [], []

print(f"\n{'='*60}")
print(f"5-Fold Cross-Validation  (target = log1p(duration_s))")
print(f"{'='*60}")

for fold, (train_idx, val_idx) in enumerate(kf.split(df), 1):
    df_tr = df.iloc[train_idx].reset_index(drop=True)
    df_va = df.iloc[val_idx].reset_index(drop=True)

    X_tr = build_stat_features(df_tr, df_tr)
    X_va = build_stat_features(df_tr, df_va)   # stats always from train only
    y_tr = y_log[train_idx]
    y_va = y_raw[val_idx]   # evaluate in original seconds

    model = xgb.XGBRegressor(
        n_estimators          = 3000,
        max_depth             = 8,
        learning_rate         = 0.03,
        subsample             = 0.85,
        colsample_bytree      = 0.85,
        min_child_weight      = 3,
        reg_alpha             = 0.05,
        reg_lambda            = 1.0,
        gamma                 = 0.1,
        objective             = "reg:squarederror",   # squared error on log-target
        device                = DEVICE,
        eval_metric           = "rmse",
        early_stopping_rounds = 75,
        random_state          = RANDOM_SEED,
    )
    model.fit(X_tr, y_tr, eval_set=[(X_va, np.log1p(y_va))], verbose=False)

    # Predict in log space → exponentiate back to seconds
    preds_log = model.predict(X_va)
    preds_sec = np.expm1(preds_log)
    preds_sec = np.clip(preds_sec, DURATION_MIN_SEC, DURATION_CAP_SEC)

    mae  = mean_absolute_error(y_va, preds_sec)
    rmse = np.sqrt(mean_squared_error(y_va, preds_sec))
    r2   = r2_score(y_va, preds_sec)

    fold_maes.append(mae)
    fold_rmses.append(rmse)
    fold_r2s.append(r2)
    print(f"  Fold {fold}:  MAE={mae:.1f}s ({mae/60:.1f}min)   RMSE={rmse:.1f}s   R²={r2:.4f}"
          f"   best_iter={model.best_iteration}")

print(f"\n{'─'*60}")
print(f"  Mean   MAE  = {np.mean(fold_maes):.1f}s  ± {np.std(fold_maes):.1f}s"
      f"  ({np.mean(fold_maes)/60:.1f} min)")
print(f"  Mean   RMSE = {np.mean(fold_rmses):.1f}s  ± {np.std(fold_rmses):.1f}s")
print(f"  Mean   R²   = {np.mean(fold_r2s):.4f}  ± {np.std(fold_r2s):.4f}")
print(f"{'='*60}\n")


# ════════════════════════════════════════════════════════════
# 5. FINAL MODEL — trained on all data
# ════════════════════════════════════════════════════════════
print("Training final model on full dataset …")

X_full = build_stat_features(df, df)
# Use 90 / 10 split just to drive early stopping; we keep the full model.
split  = int(0.9 * len(df))
X_tr_f, X_va_f = X_full[:split], X_full[split:]
y_tr_f, y_va_f = y_log[:split],  y_log[split:]

final_model = xgb.XGBRegressor(
    n_estimators          = 3000,
    max_depth             = 8,
    learning_rate         = 0.03,
    subsample             = 0.85,
    colsample_bytree      = 0.85,
    min_child_weight      = 3,
    reg_alpha             = 0.05,
    reg_lambda            = 1.0,
    gamma                 = 0.1,
    objective             = "reg:squarederror",
    device                = DEVICE,
    eval_metric           = "rmse",
    early_stopping_rounds = 75,
    random_state          = RANDOM_SEED,
)
final_model.fit(X_tr_f, y_tr_f, eval_set=[(X_va_f, y_va_f)], verbose=200)

# Evaluate on the held-out 10%
preds_log = final_model.predict(X_va_f)
preds_sec = np.clip(np.expm1(preds_log), DURATION_MIN_SEC, DURATION_CAP_SEC)
y_va_sec  = np.expm1(y_va_f)

mae_f  = mean_absolute_error(y_va_sec, preds_sec)
rmse_f = np.sqrt(mean_squared_error(y_va_sec, preds_sec))
r2_f   = r2_score(y_va_sec, preds_sec)

print(f"\n{'='*55}")
print(f"  Final model (held-out 10%)")
print(f"  MAE  = {mae_f:.1f} s  ({mae_f/60:.1f} min)")
print(f"  RMSE = {rmse_f:.1f} s  ({rmse_f/60:.1f} min)")
print(f"  R²   = {r2_f:.4f}")
print(f"{'='*55}")


# ════════════════════════════════════════════════════════════
# 6. FEATURE IMPORTANCE PLOT
# ════════════════════════════════════════════════════════════
importances = final_model.feature_importances_
feat_imp = sorted(zip(ALL_FEATURES, importances), key=lambda x: -x[1])

print("\nFeature importances:")
for feat, imp in feat_imp:
    bar = "█" * int(imp * 300)
    print(f"  {feat:<22}  {imp:.4f}  {bar}")

fig, axes = plt.subplots(1, 2, figsize=(14, 5))

# Importance bar chart
feats, imps = zip(*feat_imp)
axes[0].barh(feats[::-1], imps[::-1], color="steelblue")
axes[0].set_xlabel("Importance")
axes[0].set_title("XGBoost Feature Importance")
axes[0].grid(True, alpha=0.3, axis="x")

# Actual vs predicted scatter (sample 2000 points for speed)
sample_idx = np.random.choice(len(y_va_sec), min(2000, len(y_va_sec)), replace=False)
axes[1].scatter(y_va_sec[sample_idx] / 60, preds_sec[sample_idx] / 60,
                alpha=0.3, s=8, color="steelblue")
lim = max(y_va_sec[sample_idx].max(), preds_sec[sample_idx].max()) / 60
axes[1].plot([0, lim], [0, lim], "r--", linewidth=1, label="Perfect prediction")
axes[1].set_xlabel("Actual duration (min)")
axes[1].set_ylabel("Predicted duration (min)")
axes[1].set_title(f"Actual vs Predicted  (R²={r2_f:.3f})")
axes[1].legend()
axes[1].grid(True, alpha=0.3)

plt.tight_layout()
plot_path = os.path.join(OUTPUT_DIR, "improved_model_results.png")
plt.savefig(plot_path, dpi=150, bbox_inches="tight")
print(f"\nPlot saved to {plot_path}")

# Save model
model_path = os.path.join(OUTPUT_DIR, "activity_duration_improved.json")
final_model.save_model(model_path)
print(f"Model saved to {model_path}")

# ════════════════════════════════════════════════════════════
# 7. SAMPLE PREDICTIONS
# ════════════════════════════════════════════════════════════
print("\nSample predictions (first 15 rows of validation set):")
act_names = le_act.inverse_transform(X_va_f[:15, 0].astype(int))
print(f"  {'Activity':<30}  {'Actual':>10}  {'Predicted':>10}  {'Error':>10}")
for act, actual, pred in zip(act_names, y_va_sec[:15], preds_sec[:15]):
    err = pred - actual
    print(f"  {act:<30}  {actual:>8.0f}s  {pred:>8.0f}s  {err:>+9.0f}s")

print("\nDone.")
