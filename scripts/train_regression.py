"""
Smart Home Activity Duration Regression
========================================
Dataset: CASAS-style smart home sensor logs (labeled)
Target:  Activity duration in seconds
Features: activity type, hour of day, day of week, house ID, month
"""

import os
import re
import glob
import pandas as pd
import numpy as np
from datetime import datetime
from sklearn.ensemble import RandomForestRegressor, GradientBoostingRegressor
from sklearn.linear_model import Ridge
from sklearn.preprocessing import LabelEncoder
from sklearn.model_selection import train_test_split
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score

# ── Config ──────────────────────────────────────────────────────────────────
DATA_DIR    = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data")
MAX_FILES   = None          # set to e.g. 10 to limit files during dev
MAX_ROWS    = 5_000_000     # cap raw rows to keep RAM reasonable
DURATION_CAP_SEC = 3 * 3600 # ignore activities longer than 3 h (outliers)
# ────────────────────────────────────────────────────────────────────────────

BEGIN_RE = re.compile(r'(\w+)="begin"')
END_RE   = re.compile(r'(\w+)="end"')


def parse_file(path):
    """Parse one CSV into a DataFrame with columns:
       datetime, sensor, state, activity_begin, activity_end
    """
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
    """Match begin/end markers → list of activity duration records."""
    open_activities = {}  # activity_name → begin_datetime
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
                    "day_of_week": begin_dt.weekday(),   # 0=Mon
                    "month":       begin_dt.month,
                    "house_id":    house_id,
                })
    return records


# ── Load all files ───────────────────────────────────────────────────────────
csv_files = sorted(glob.glob(os.path.join(DATA_DIR, "**", "*.csv"), recursive=True))
if MAX_FILES:
    csv_files = csv_files[:MAX_FILES]

all_records = []
total_rows  = 0

print(f"Found {len(csv_files)} CSV files. Parsing …")
for path in csv_files:
    fname    = os.path.basename(path)
    house_id = re.match(r"[a-z]+", fname).group()   # e.g. "hh", "tm", "mn" …
    rows = parse_file(path)
    total_rows += len(rows)
    all_records.extend(extract_activity_instances(rows, house_id))
    print(f"  {fname:20s}  raw={len(rows):>8,}  activities so far={len(all_records):>6,}")
    if total_rows >= MAX_ROWS:
        print(f"  [row cap {MAX_ROWS:,} reached, stopping early]")
        break

print(f"\nTotal raw sensor events parsed : {total_rows:,}")
print(f"Total activity instances       : {len(all_records):,}")

df = pd.DataFrame(all_records)
print("\nActivity distribution (top 15):")
print(df["activity"].value_counts().head(15).to_string())
print(f"\nDuration stats (seconds):\n{df['duration_s'].describe().round(1).to_string()}")

# ── Feature engineering ──────────────────────────────────────────────────────
le_act   = LabelEncoder()
le_house = LabelEncoder()
df["activity_enc"] = le_act.fit_transform(df["activity"])
df["house_enc"]    = le_house.fit_transform(df["house_id"])

# cyclic encoding for hour and day
df["hour_sin"]  = np.sin(2 * np.pi * df["hour"]        / 24)
df["hour_cos"]  = np.cos(2 * np.pi * df["hour"]        / 24)
df["dow_sin"]   = np.sin(2 * np.pi * df["day_of_week"] / 7)
df["dow_cos"]   = np.cos(2 * np.pi * df["day_of_week"] / 7)
df["month_sin"] = np.sin(2 * np.pi * df["month"]       / 12)
df["month_cos"] = np.cos(2 * np.pi * df["month"]       / 12)

FEATURES = [
    "activity_enc", "house_enc",
    "hour_sin", "hour_cos",
    "dow_sin",  "dow_cos",
    "month_sin","month_cos",
]
TARGET = "duration_s"

X = df[FEATURES].values
y = df[TARGET].values

X_train, X_test, y_train, y_test = train_test_split(
    X, y, test_size=0.2, random_state=42
)
print(f"\nTrain size: {len(X_train):,}   Test size: {len(X_test):,}")

# ── Models ────────────────────────────────────────────────────────────────────
models = {
    "Ridge Regression":      Ridge(alpha=1.0),
    "Gradient Boosting":     GradientBoostingRegressor(
                                 n_estimators=200, max_depth=4,
                                 learning_rate=0.1, random_state=42),
    "Random Forest":         RandomForestRegressor(
                                 n_estimators=200, max_depth=12,
                                 n_jobs=-1, random_state=42),
}

print("\n" + "=" * 60)
print(f"{'Model':<25}  {'MAE (s)':>10}  {'RMSE (s)':>10}  {'R²':>8}")
print("=" * 60)

best_model, best_r2 = None, -np.inf
for name, model in models.items():
    model.fit(X_train, y_train)
    preds = model.predict(X_test)
    mae   = mean_absolute_error(y_test, preds)
    rmse  = np.sqrt(mean_squared_error(y_test, preds))
    r2    = r2_score(y_test, preds)
    print(f"{name:<25}  {mae:>10.1f}  {rmse:>10.1f}  {r2:>8.4f}")
    if r2 > best_r2:
        best_r2, best_model = r2, (name, model)

print("=" * 60)
print(f"\nBest model: {best_model[0]}  (R² = {best_r2:.4f})")

# ── Feature importance (tree models) ─────────────────────────────────────────
model_obj = best_model[1]
if hasattr(model_obj, "feature_importances_"):
    print("\nFeature importances:")
    for feat, imp in sorted(zip(FEATURES, model_obj.feature_importances_),
                             key=lambda x: -x[1]):
        print(f"  {feat:<18}  {imp:.4f}")

# ── Sample predictions ────────────────────────────────────────────────────────
print("\nSample predictions vs actuals (first 10 test rows):")
preds = model_obj.predict(X_test[:10])
act_names = le_act.inverse_transform(X_test[:10, 0].astype(int))
print(f"  {'Activity':<30}  {'Actual (s)':>10}  {'Predicted (s)':>13}")
for act, actual, pred in zip(act_names, y_test[:10], preds):
    print(f"  {act:<30}  {actual:>10.0f}  {pred:>13.0f}")
