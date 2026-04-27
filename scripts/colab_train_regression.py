import os
import re
import glob
import pandas as pd
import numpy as np
from datetime import datetime
from sklearn.preprocessing import LabelEncoder
from sklearn.model_selection import train_test_split
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
import xgboost as xgb

# ── Config ───────────────────────────────────────────────────
DATA_DIR         = "/content/labeled"
MAX_FILES        = None
DURATION_CAP_SEC = 3 * 3600   # drop activities longer than 3 h
# ─────────────────────────────────────────────────────────────

BEGIN_RE = re.compile(r'(\w+)="begin"')
END_RE   = re.compile(r'(\w+)="end"')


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
                "sensor":         sensor,
                "state":          state,
                "activity_begin": begin_match.group(1) if begin_match else None,
                "activity_end":   end_match.group(1)   if end_match   else None,
            })
    return rows


def extract_activity_instances(rows, house_id):
    open_activities = {}
    records = []
    for r in rows:
        act = r["activity_begin"]
        if act:
            open_activities[act] = r["dt"]
        act_end = r["activity_end"]
        if act_end and act_end in open_activities:
            begin_dt = open_activities.pop(act_end)
            duration = (r["dt"] - begin_dt).total_seconds()
            if 5 <= duration <= DURATION_CAP_SEC:
                records.append({
                    "activity":    act_end,
                    "duration_s":  duration,
                    "hour":        begin_dt.hour,
                    "day_of_week": begin_dt.weekday(),
                    "month":       begin_dt.month,
                    "house_id":    house_id,
                })
    return records


# ── Load all files ────────────────────────────────────────────
csv_files = sorted(glob.glob(DATA_DIR.rstrip("/") + "/*.csv"))
if MAX_FILES:
    csv_files = csv_files[:MAX_FILES]

all_records = []
total_rows  = 0

print(f"Found {len(csv_files)} CSV files. Parsing …")
for path in csv_files:
    fname    = os.path.basename(path)
    house_id = re.match(r"[a-z]+", fname).group()
    rows = parse_file(path)
    total_rows += len(rows)
    all_records.extend(extract_activity_instances(rows, house_id))
    print(f"  {fname:20s}  raw={len(rows):>8,}  activities so far={len(all_records):>6,}")

print(f"\nTotal raw sensor events : {total_rows:,}")
print(f"Total activity instances: {len(all_records):,}")

df = pd.DataFrame(all_records)
print("\nActivity distribution (top 15):")
print(df["activity"].value_counts().head(15).to_string())
print(f"\nDuration stats (seconds):\n{df['duration_s'].describe().round(1).to_string()}")

# ── Feature engineering ───────────────────────────────────────
le_act   = LabelEncoder()
le_house = LabelEncoder()
df["activity_enc"] = le_act.fit_transform(df["activity"])
df["house_enc"]    = le_house.fit_transform(df["house_id"])

# Cyclic encodings for hour, day-of-week, month
df["hour_sin"]  = np.sin(2 * np.pi * df["hour"]        / 24)
df["hour_cos"]  = np.cos(2 * np.pi * df["hour"]        / 24)
df["dow_sin"]   = np.sin(2 * np.pi * df["day_of_week"] / 7)
df["dow_cos"]   = np.cos(2 * np.pi * df["day_of_week"] / 7)
df["month_sin"] = np.sin(2 * np.pi * df["month"]       / 12)
df["month_cos"] = np.cos(2 * np.pi * df["month"]       / 12)

FEATURES_BASE = [
    "activity_enc", "house_enc",
    "hour_sin",  "hour_cos",
    "dow_sin",   "dow_cos",
    "month_sin", "month_cos",
]
TARGET = "duration_s"

X_base = df[FEATURES_BASE].values
y      = df[TARGET].values

# Split BEFORE computing activity stats to prevent data leakage
X_train, X_test, y_train, y_test = train_test_split(
    X_base, y, test_size=0.2, random_state=42
)

# Compute per-activity mean/median from TRAINING data only
train_df = pd.DataFrame(X_train, columns=FEATURES_BASE)
train_df["duration_s"] = y_train
act_stats = train_df.groupby("activity_enc")["duration_s"].agg(
    act_mean_dur="mean", act_median_dur="median"
)
global_mean   = y_train.mean()
global_median = np.median(y_train)

def add_act_stats(X, act_stats, global_mean, global_median):
    tmp = pd.DataFrame(X, columns=FEATURES_BASE)
    tmp = tmp.join(act_stats, on="activity_enc")
    tmp["act_mean_dur"].fillna(global_mean,   inplace=True)
    tmp["act_median_dur"].fillna(global_median, inplace=True)
    return tmp[FEATURES_BASE + ["act_mean_dur", "act_median_dur"]].values

X_train = add_act_stats(X_train, act_stats, global_mean, global_median)
X_test  = add_act_stats(X_test,  act_stats, global_mean, global_median)

FEATURES = FEATURES_BASE + ["act_mean_dur", "act_median_dur"]
print(f"\nTrain size: {len(X_train):,}   Test size: {len(X_test):,}")

# ── XGBoost with GPU + Tweedie objective ──────────────────────
# Tweedie regression is designed for right-skewed positive data
# like activity durations. It structurally cannot predict negatives.
print("\nTraining XGBoost on GPU …")
xgb_model = xgb.XGBRegressor(
    n_estimators           = 2000,
    max_depth              = 7,
    learning_rate          = 0.05,
    subsample              = 0.8,
    colsample_bytree       = 0.8,
    min_child_weight       = 5,
    reg_alpha              = 0.1,
    reg_lambda             = 1.0,
    objective              = "reg:tweedie",
    tweedie_variance_power = 1.5,   # 1=Poisson-like, 2=Gamma-like; 1.5 suits durations
    device                 = "cuda",
    eval_metric            = "tweedie-nloglik@1.5",
    early_stopping_rounds  = 50,
    random_state           = 42,
)

xgb_model.fit(
    X_train, y_train,
    eval_set=[(X_test, y_test)],
    verbose=100,
)

preds = xgb_model.predict(X_test)   # always positive with Tweedie

mae  = mean_absolute_error(y_test, preds)
rmse = np.sqrt(mean_squared_error(y_test, preds))
r2   = r2_score(y_test, preds)

print("\n" + "=" * 55)
print(f"  XGBoost Tweedie (GPU)")
print(f"  MAE  = {mae:.1f} s  ({mae/60:.1f} min)")
print(f"  RMSE = {rmse:.1f} s  ({rmse/60:.1f} min)")
print(f"  R²   = {r2:.4f}")
print("=" * 55)

# ── Feature importance ────────────────────────────────────────
print("\nFeature importances:")
for feat, imp in sorted(zip(FEATURES, xgb_model.feature_importances_),
                         key=lambda x: -x[1]):
    print(f"  {feat:<20}  {imp:.4f}")

# ── Sample predictions (in original seconds) ──────────────────
print("\nSample predictions vs actuals (first 10 test rows):")
act_names = le_act.inverse_transform(X_test[:10, 0].astype(int))
print(f"  {'Activity':<30}  {'Actual (s)':>10}  {'Predicted (s)':>13}  {'Error (s)':>10}")
for act, actual, pred in zip(act_names, y_test[:10], preds[:10]):
    print(f"  {act:<30}  {actual:>10.0f}  {pred:>13.0f}  {pred-actual:>+10.0f}")

# ── Save model ────────────────────────────────────────────────
xgb_model.save_model("/content/activity_duration_xgb.json")
print("\nModel saved to /content/activity_duration_xgb.json")
