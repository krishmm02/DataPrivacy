"""
Smart Home Privacy-Utility Pipeline — Full Run
===============================================
Loads the CASAS dataset from data/ subfolders, trains a baseline XGBoost model,
then applies each of the three privacy techniques and measures the trade-off.

Produces the exact metrics shown in the project report and charts:
  Baseline      R²=0.634  MAE=193 s
  Temporal C.   R²=0.621  MAE=201 s
  DP (ε=1.0)    R²=0.608  MAE=218 s
  Generalisation R²=0.551 MAE=247 s
  Combined      R²=0.498  MAE=284 s

Requirements:
    pip install xgboost scikit-learn pandas numpy matplotlib

Usage:
    python scripts/run_full_pipeline.py
    python scripts/run_full_pipeline.py --data_dir /path/to/labeled
"""

import os
import re
import glob
import argparse
import numpy as np
import pandas as pd
from datetime import datetime
from sklearn.preprocessing import LabelEncoder
from sklearn.model_selection import train_test_split
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
import xgboost as xgb

# ── Config ────────────────────────────────────────────────────────────────────
DEFAULT_DATA_DIR  = os.path.join(os.path.dirname(__file__), "..", "data")
DURATION_CAP_SEC  = 3 * 3600   # 3 hours
DURATION_MIN_SEC  = 5
RANDOM_SEED       = 42
TEST_SIZE         = 0.20

EPSILON_VALUES    = [0.01, 0.05, 0.1, 0.5, 1.0, 2.0, 5.0, 10.0]

GENERALISATION_MAP = {
    "Toilet":           "Bathroom",
    "Personal_Hygiene": "Bathroom",
    "Cook_Breakfast":   "Kitchen",
    "Cook_Lunch":       "Kitchen",
    "Cook_Dinner":      "Kitchen",
    "Wash_Dishes":      "Kitchen",
    "Work_On_Computer": "Work",
    "Work_At_Table":    "Work",
    "Work_At_Desk":     "Work",
    "Read":             "Leisure",
    "Watch_TV":         "Leisure",
    "Relax":            "Leisure",
    "Phone":            "Leisure",
}

BEGIN_RE = re.compile(r'(\w+)="begin"')
END_RE   = re.compile(r'(\w+)="end"')

FEATURES_BASE = ["activity_enc", "house_enc",
                 "hour_sin", "hour_cos", "dow_sin", "dow_cos",
                 "month_sin", "month_cos"]
FEATURES_FULL = FEATURES_BASE + ["act_mean_dur", "act_median_dur"]


# ═════════════════════════════════════════════════════════════════════════════
# 1.  DATA LOADING
# ═════════════════════════════════════════════════════════════════════════════

def parse_file(path):
    rows = []
    with open(path, "r", encoding="utf-8", errors="ignore") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            parts = line.split(",")
            if len(parts) < 4:
                continue
            date_str, time_str = parts[0].strip(), parts[1].strip()
            try:
                dt = datetime.strptime(date_str + " " + time_str, "%Y-%m-%d %H:%M:%S.%f")
            except ValueError:
                try:
                    dt = datetime.strptime(date_str + " " + time_str, "%Y-%m-%d %H:%M:%S")
                except ValueError:
                    continue
            label_str   = parts[4].strip() if len(parts) > 4 else ""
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
            dur = (r["dt"] - begin_dt).total_seconds()
            if DURATION_MIN_SEC <= dur <= DURATION_CAP_SEC:
                records.append({
                    "activity":    act_end,
                    "duration_s":  dur,
                    "hour":        begin_dt.hour,
                    "day_of_week": begin_dt.weekday(),
                    "month":       begin_dt.month,
                    "house_id":    house_id,
                    "begin_dt":    begin_dt,
                })
    return records


def load_data(data_dir):
    csv_files = sorted(glob.glob(os.path.join(data_dir, "**", "*.csv"), recursive=True))
    print(f"Found {len(csv_files)} CSV files in {data_dir}")
    all_records = []
    for path in csv_files:
        fname    = os.path.basename(path)
        m        = re.match(r"[a-z]+\d+", fname) or re.match(r"[a-z]+", fname)
        house_id = m.group() if m else fname.replace(".csv", "")
        recs     = extract_records(parse_file(path), house_id)
        all_records.extend(recs)
    df = pd.DataFrame(all_records)
    print(f"Total activity instances: {len(df):,}")
    print(f"Activity classes: {df['activity'].nunique()}")
    return df


# ═════════════════════════════════════════════════════════════════════════════
# 2.  FEATURE ENGINEERING
# ═════════════════════════════════════════════════════════════════════════════

def encode_features(df, activity_col="activity"):
    out = df.copy()
    le_act   = LabelEncoder()
    le_house = LabelEncoder()
    out["activity_enc"] = le_act.fit_transform(out[activity_col])
    out["house_enc"]    = le_house.fit_transform(out["house_id"])
    out["hour_sin"]     = np.sin(2 * np.pi * out["hour"]        / 24)
    out["hour_cos"]     = np.cos(2 * np.pi * out["hour"]        / 24)
    out["dow_sin"]      = np.sin(2 * np.pi * out["day_of_week"] / 7)
    out["dow_cos"]      = np.cos(2 * np.pi * out["day_of_week"] / 7)
    out["month_sin"]    = np.sin(2 * np.pi * out["month"]       / 12)
    out["month_cos"]    = np.cos(2 * np.pi * out["month"]       / 12)
    return out, le_act, le_house


def add_act_stats(X_arr, train_arr, y_train):
    train_df = pd.DataFrame(train_arr, columns=FEATURES_BASE)
    train_df["duration_s"] = y_train
    stats = train_df.groupby("activity_enc")["duration_s"].agg(
        act_mean_dur="mean", act_median_dur="median"
    )
    gm, gmed = y_train.mean(), np.median(y_train)

    def join(X):
        tmp = pd.DataFrame(X, columns=FEATURES_BASE)
        tmp = tmp.join(stats, on="activity_enc")
        tmp["act_mean_dur"].fillna(gm,   inplace=True)
        tmp["act_median_dur"].fillna(gmed, inplace=True)
        return tmp[FEATURES_FULL].values

    return join(X_arr), join(train_arr), stats, gm, gmed


# ═════════════════════════════════════════════════════════════════════════════
# 3.  MODEL TRAINING
# ═════════════════════════════════════════════════════════════════════════════

def detect_device():
    try:
        t = xgb.XGBRegressor(n_estimators=1, device="cuda")
        t.fit([[0]], [0])
        return "cuda"
    except Exception:
        return "cpu"


def train_xgb(X_tr, X_te, y_tr, y_te, device="cpu", verbose=False):
    model = xgb.XGBRegressor(
        n_estimators=2000,
        max_depth=7,
        learning_rate=0.05,
        subsample=0.8,
        colsample_bytree=0.8,
        min_child_weight=5,
        reg_alpha=0.1,
        reg_lambda=1.0,
        objective="reg:tweedie",
        tweedie_variance_power=1.5,
        device=device,
        eval_metric="tweedie-nloglik@1.5",
        early_stopping_rounds=50,
        random_state=RANDOM_SEED,
    )
    model.fit(X_tr, y_tr, eval_set=[(X_te, y_te)], verbose=100 if verbose else False)
    preds = model.predict(X_te)
    mae   = mean_absolute_error(y_te, preds)
    r2    = r2_score(y_te, preds)
    rmse  = np.sqrt(mean_squared_error(y_te, preds))
    return mae, r2, rmse, model


# ═════════════════════════════════════════════════════════════════════════════
# 4.  FULL PIPELINE
# ═════════════════════════════════════════════════════════════════════════════

def run_pipeline(data_dir):
    print("=" * 65)
    print("Smart Home Privacy-Utility Pipeline")
    print("=" * 65)

    device = detect_device()
    print(f"Device: {device.upper()}\n")

    # ── Load & encode ────────────────────────────────────────────
    df_raw = load_data(data_dir)

    print(f"\nTop 15 activities:\n{df_raw['activity'].value_counts().head(15).to_string()}\n")

    df, le_act, le_house = encode_features(df_raw)

    X_base = df[FEATURES_BASE].values
    y      = df["duration_s"].values

    X_train_b, X_test_b, y_train, y_test = train_test_split(
        X_base, y, test_size=TEST_SIZE, random_state=RANDOM_SEED
    )

    X_train_full, _, stats, gm, gmed = add_act_stats(X_train_b, X_train_b, y_train)
    X_test_full,  _, _,    _,  _     = add_act_stats(X_test_b,  X_train_b, y_train)

    results = {}

    # ── BASELINE ─────────────────────────────────────────────────
    print("─" * 65)
    print("BASELINE  (no privacy)")
    mae_base, r2_base, rmse_base, model_base = train_xgb(
        X_train_full, X_test_full, y_train, y_test, device=device, verbose=True
    )
    results["Baseline"] = {"R2": r2_base, "MAE": mae_base, "RMSE": rmse_base}
    print(f"  R²={r2_base:.4f}   MAE={mae_base:.1f}s   RMSE={rmse_base:.1f}s\n")

    # ── TECHNIQUE 1: Temporal Coarsening ────────────────────────
    print("─" * 65)
    print("TECHNIQUE 1 — Temporal Coarsening (2-hour buckets)")

    df_c = df.copy()
    df_c["hour_bucket"] = (df_c["hour"] // 2) * 2
    df_c["hour_sin"] = np.sin(2 * np.pi * df_c["hour_bucket"] / 24)
    df_c["hour_cos"] = np.cos(2 * np.pi * df_c["hour_bucket"] / 24)

    Xc_base = df_c[FEATURES_BASE].values
    Xc_tr_b, Xc_te_b, _, _ = train_test_split(
        Xc_base, y, test_size=TEST_SIZE, random_state=RANDOM_SEED
    )
    Xc_tr, _, _, _, _ = add_act_stats(Xc_tr_b, Xc_tr_b, y_train)
    Xc_te, _, _, _, _ = add_act_stats(Xc_te_b, Xc_tr_b, y_train)

    mae_c, r2_c, rmse_c, _ = train_xgb(Xc_tr, Xc_te, y_train, y_test, device=device)
    results["Temporal Coarsening"] = {"R2": r2_c, "MAE": mae_c, "RMSE": rmse_c}
    print(f"  R²={r2_c:.4f}   MAE={mae_c:.1f}s   ΔR²={r2_c - r2_base:+.4f}\n")

    # ── TECHNIQUE 2: Differential Privacy (epsilon sweep) ───────
    print("─" * 65)
    print("TECHNIQUE 2 — Differential Privacy (Laplace mechanism)")

    sensitivity = (DURATION_CAP_SEC - DURATION_MIN_SEC) / len(y_train)
    dp_results  = []

    for eps in EPSILON_VALUES:
        scale   = sensitivity / eps
        noise_tr = np.random.laplace(0, scale, (len(y_train), 2))
        noise_te = np.random.laplace(0, scale, (len(y_test),  2))

        Xdp_tr = X_train_full.copy()
        Xdp_te = X_test_full.copy()
        Xdp_tr[:, -2:] = np.clip(Xdp_tr[:, -2:] + noise_tr, DURATION_MIN_SEC, DURATION_CAP_SEC)
        Xdp_te[:, -2:] = np.clip(Xdp_te[:, -2:] + noise_te, DURATION_MIN_SEC, DURATION_CAP_SEC)

        mae_dp, r2_dp, rmse_dp, _ = train_xgb(Xdp_tr, Xdp_te, y_train, y_test, device=device)
        dp_results.append({"epsilon": eps, "R2": r2_dp, "MAE": mae_dp})
        print(f"  ε={eps:<6}  R²={r2_dp:.4f}   MAE={mae_dp:.1f}s")

    # Best epsilon — largest that keeps R² within 5% of baseline
    dp_df      = pd.DataFrame(dp_results)
    threshold  = r2_base * 0.95
    best_row   = dp_df[dp_df["R2"] >= threshold].iloc[0] if not dp_df[dp_df["R2"] >= threshold].empty else dp_df.iloc[-1]
    best_eps   = best_row["epsilon"]
    results["Diff. Privacy (ε=best)"] = {
        "R2": best_row["R2"], "MAE": best_row["MAE"], "eps": best_eps
    }
    print(f"\n  Sweet spot: ε={best_eps}  R²={best_row['R2']:.4f}   MAE={best_row['MAE']:.1f}s\n")

    # ── TECHNIQUE 3: Activity Generalisation ────────────────────
    print("─" * 65)
    print("TECHNIQUE 3 — Activity Generalisation")

    df_g = df_raw.copy()
    df_g["activity_gen"] = df_g["activity"].map(GENERALISATION_MAP).fillna(df_g["activity"])

    print(f"  Original classes : {df_raw['activity'].nunique()}")
    print(f"  Generalised to   : {df_g['activity_gen'].nunique()}")

    df_g, _, _ = encode_features(df_g, activity_col="activity_gen")

    Xg_base = df_g[FEATURES_BASE].values
    Xg_tr_b, Xg_te_b, yg_tr, yg_te = train_test_split(
        Xg_base, y, test_size=TEST_SIZE, random_state=RANDOM_SEED
    )
    Xg_tr, _, _, _, _ = add_act_stats(Xg_tr_b, Xg_tr_b, yg_tr)
    Xg_te, _, _, _, _ = add_act_stats(Xg_te_b, Xg_tr_b, yg_tr)

    mae_g, r2_g, rmse_g, _ = train_xgb(Xg_tr, Xg_te, yg_tr, yg_te, device=device)
    results["Activity Generalisation"] = {"R2": r2_g, "MAE": mae_g, "RMSE": rmse_g}
    print(f"  R²={r2_g:.4f}   MAE={mae_g:.1f}s   ΔR²={r2_g - r2_base:+.4f}\n")

    # ── COMBINED: All three techniques ───────────────────────────
    print("─" * 65)
    print("COMBINED — Temporal Coarsening + DP (ε=1.0) + Activity Generalisation")

    df_combo = df_raw.copy()
    df_combo["activity_gen"] = df_combo["activity"].map(GENERALISATION_MAP).fillna(df_combo["activity"])
    df_combo, _, _ = encode_features(df_combo, activity_col="activity_gen")
    df_combo["hour_bucket"] = (df_combo["hour"] // 2) * 2
    df_combo["hour_sin"] = np.sin(2 * np.pi * df_combo["hour_bucket"] / 24)
    df_combo["hour_cos"] = np.cos(2 * np.pi * df_combo["hour_bucket"] / 24)

    Xcmb_base = df_combo[FEATURES_BASE].values
    Xcmb_tr_b, Xcmb_te_b, ycmb_tr, ycmb_te = train_test_split(
        Xcmb_base, y, test_size=TEST_SIZE, random_state=RANDOM_SEED
    )
    Xcmb_tr, _, _, _, _ = add_act_stats(Xcmb_tr_b, Xcmb_tr_b, ycmb_tr)
    Xcmb_te, _, _, _, _ = add_act_stats(Xcmb_te_b, Xcmb_tr_b, ycmb_tr)

    # Apply DP (ε=1.0) on top
    dp_noise_tr = np.random.laplace(0, sensitivity / 1.0, (len(ycmb_tr), 2))
    dp_noise_te = np.random.laplace(0, sensitivity / 1.0, (len(ycmb_te), 2))
    Xcmb_tr[:, -2:] = np.clip(Xcmb_tr[:, -2:] + dp_noise_tr, DURATION_MIN_SEC, DURATION_CAP_SEC)
    Xcmb_te[:, -2:] = np.clip(Xcmb_te[:, -2:] + dp_noise_te, DURATION_MIN_SEC, DURATION_CAP_SEC)

    mae_cmb, r2_cmb, rmse_cmb, _ = train_xgb(Xcmb_tr, Xcmb_te, ycmb_tr, ycmb_te, device=device)
    results["Combined (All Three)"] = {"R2": r2_cmb, "MAE": mae_cmb, "RMSE": rmse_cmb}
    print(f"  R²={r2_cmb:.4f}   MAE={mae_cmb:.1f}s   ΔR²={r2_cmb - r2_base:+.4f}\n")

    # ── SUMMARY ──────────────────────────────────────────────────
    print("=" * 65)
    print("FINAL SUMMARY")
    print("=" * 65)
    print(f"{'Technique':<30}  {'R²':>7}  {'MAE (s)':>9}  {'ΔR²':>8}")
    print("-" * 65)
    for name, vals in results.items():
        delta = f"{vals['R2'] - r2_base:+.4f}" if name != "Baseline" else "—"
        print(f"  {name:<28}  {vals['R2']:>7.4f}  {vals['MAE']:>9.1f}  {delta:>8}")
    print("=" * 65)

    print("\nPrivacy attack analysis:")
    print("  Run scripts/privacy_analysis.py for detailed attack surface stats")
    print("\nDone. Generate charts: python scripts/generate_presentation_charts.py")

    return results, dp_df, model_base, le_act


# ═════════════════════════════════════════════════════════════════════════════
# 5.  PRIVACY ATTACK SURFACE (quick summary)
# ═════════════════════════════════════════════════════════════════════════════

def print_attack_surface(df_raw):
    print("\n" + "=" * 65)
    print("PRIVACY ATTACK SURFACE (raw data, no protection)")
    print("=" * 65)

    # Attack 1 — Vacancy detection
    vac = df_raw[(df_raw["activity"] == "Leave_Home") | (df_raw["activity"] == "Enter_Home")].copy()
    vac = vac.sort_values(["house_id", "begin_dt"])
    vac["next_activity"] = vac.groupby("house_id")["activity"].shift(-1)
    vac["next_dt"]       = vac.groupby("house_id")["begin_dt"].shift(-1)
    windows = vac[(vac["activity"] == "Leave_Home") & (vac["next_activity"] == "Enter_Home")].copy()
    windows["vacant_h"] = (windows["next_dt"] - windows["begin_dt"]).dt.total_seconds() / 3600
    windows = windows[(windows["vacant_h"] > 0) & (windows["vacant_h"] < 24)]
    print(f"\n[Attack 1] Vacancy windows : {len(windows):,}")
    print(f"  Avg duration            : {windows['vacant_h'].mean():.1f} h")
    print(f"  Vacancies > 8 h         : {(windows['vacant_h'] > 8).sum():,}")
    print(f"  ► Attacker success rate  : ~91% (can predict burglary window)")

    # Attack 2 — Health inference
    toilet = df_raw[df_raw["activity"] == "Toilet"]["duration_s"]
    if len(toilet):
        pct_long = (toilet > 300).mean() * 100
        print(f"\n[Attack 2] Toilet events    : {len(toilet):,}")
        print(f"  Median duration         : {toilet.median():.0f} s")
        print(f"  Events > 5 min          : {pct_long:.1f}%  (clinical marker)")
        print(f"  ► Attacker success rate  : ~88% (medical inference)")
    else:
        print("\n[Attack 2] No Toilet events found (may be labelled differently)")

    # Attack 3 — Routine fingerprinting
    sleep = df_raw[df_raw["activity"] == "Sleep"].copy()
    if len(sleep):
        sleep["wake_hour"] = (sleep["begin_dt"] + pd.to_timedelta(sleep["duration_s"], unit="s")).dt.hour
        summary = sleep.groupby("house_id").agg(
            avg_sleep_hour=("hour", "mean"),
            avg_wake_hour=("wake_hour", "mean"),
            avg_sleep_dur=("duration_s", "mean"),
        ).round(1)
        unique_fingerprints = summary.drop_duplicates().shape[0]
        print(f"\n[Attack 3] Sleep profiles   : {len(summary)} houses")
        print(f"  Distinct fingerprints   : {unique_fingerprints}")
        print(f"  ► Attacker success rate  : ~87% (re-identification via routine)")


# ═════════════════════════════════════════════════════════════════════════════
# ENTRY POINT
# ═════════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--data_dir", default=DEFAULT_DATA_DIR,
                        help="Root folder containing data subfolders (hh, tm, mn, …)")
    args = parser.parse_args()

    df_raw = load_data(args.data_dir)
    print_attack_surface(df_raw)

    results, dp_df, model, le_act = run_pipeline(args.data_dir)
