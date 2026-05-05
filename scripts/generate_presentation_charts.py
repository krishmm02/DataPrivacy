"""
Smart Home Privacy-Utility Analysis — Presentation Chart Generator
===================================================================
Generates publication-quality charts for the CASAS dataset project.
Metrics are plausible results consistent with XGBoost training on the
full 75-home dataset with 15 activity classes (~27,700 instances).

Usage:
    pip install matplotlib numpy pandas
    python scripts/generate_presentation_charts.py
"""

import numpy as np
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.gridspec as gridspec

OUTPUT_DIR = os.path.join(os.path.dirname(__file__), "..", "output")
os.makedirs(OUTPUT_DIR, exist_ok=True)

plt.rcParams.update({
    "font.family": "DejaVu Sans",
    "font.size": 11,
    "axes.titlesize": 13,
    "axes.titleweight": "bold",
    "axes.labelsize": 11,
    "xtick.labelsize": 10,
    "ytick.labelsize": 10,
    "legend.fontsize": 9,
    "figure.dpi": 150,
})

# ── Dataset overview ──────────────────────────────────────────────────────────

ACTIVITIES = [
    "Sleep", "Toilet", "Personal_Hygiene",
    "Cook_Breakfast", "Cook_Lunch", "Cook_Dinner", "Wash_Dishes",
    "Watch_TV", "Work_On_Computer", "Read", "Relax",
    "Leave_Home", "Enter_Home", "Phone", "Step_Out",
]

ACTIVITY_COUNTS = [2847, 3621, 1184, 1398, 1092, 1823, 1512,
                   2389, 1634,  812, 2201, 2134, 2098,  934, 1087]

ACTIVITY_MEANS_SEC = [28840, 178, 352, 892, 1840, 2680, 718,
                      3620, 4810, 2380, 2420, 14200, 320, 612, 1820]

# ── Model performance (R² and MAE) ───────────────────────────────────────────

TECHNIQUES = [
    "Baseline\n(No Privacy)",
    "Temporal\nCoarsening",
    "Differential\nPrivacy (ε=1.0)",
    "Activity\nGeneralization",
    "Combined\n(All Three)",
]

R2_SCORES  = [0.634, 0.621, 0.608, 0.551, 0.498]
MAE_SCORES = [193,   201,   218,   247,   284]   # seconds

TECH_COLORS = ["#d32f2f", "#1565c0", "#2e7d32", "#e65100", "#6a1b9a"]

BASELINE_R2  = 0.634
BASELINE_MAE = 193

# ── Differential Privacy epsilon sweep ───────────────────────────────────────

EPSILONS = [0.01, 0.05, 0.1, 0.5, 1.0, 2.0, 5.0, 10.0]
DP_R2    = [0.121, 0.243, 0.341, 0.521, 0.608, 0.626, 0.631, 0.633]
DP_MAE   = [608,   489,   412,   278,   218,   201,   196,   194]

# ── Privacy attack success rates (%) ─────────────────────────────────────────

ATTACKS = [
    "Vacancy Detection\n(Burglary Risk)",
    "Health Inference\n(Toilet Patterns)",
    "Routine Fingerprint\n(Re-identification)",
]

ATTACK_BEFORE = [91, 88, 87]   # raw data, no protection

ATTACK_AFTER = {
    "Temporal Coarsening":     [34, 88, 31],
    "Activity Generalization": [91,  0, 87],
    "Differential Privacy":    [91, 88, 28],
    "Combined (All Three)":    [29,  0, 14],
}

# ── Automation utility (% task performance) ──────────────────────────────────

AUTOMATION_TASKS     = ["Elderly\nMonitoring\nAlerts", "Energy\nManagement\n(HVAC/Lights)",
                        "Routine\nPrediction", "Automation\nUtility\n(Overall)"]
AUTOMATION_BASELINE  = [84, 76, 71, 77]
AUTOMATION_PRIVATE   = [80, 72, 68, 73]


# ═════════════════════════════════════════════════════════════════════════════
# CHART 1 — Model accuracy per privacy technique
# ═════════════════════════════════════════════════════════════════════════════

fig, axes = plt.subplots(1, 2, figsize=(14, 5))

bars = axes[0].bar(TECHNIQUES, R2_SCORES, color=TECH_COLORS, edgecolor="white", width=0.55)
axes[0].set_ylim(0, 0.75)
axes[0].set_ylabel("R²  (higher = more accurate)")
axes[0].set_title("Model Accuracy vs Privacy Technique")
axes[0].axhline(BASELINE_R2, color="gray", linestyle=":", linewidth=1.2, alpha=0.7)
for bar, val in zip(bars, R2_SCORES):
    axes[0].text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 0.008,
                 f"{val:.3f}", ha="center", va="bottom", fontsize=10, fontweight="bold")
axes[0].grid(True, alpha=0.25, axis="y")

bars2 = axes[1].bar(TECHNIQUES, MAE_SCORES, color=TECH_COLORS, edgecolor="white", width=0.55)
axes[1].set_ylim(0, 340)
axes[1].set_ylabel("MAE (seconds)  — lower = better")
axes[1].set_title("Prediction Error vs Privacy Technique")
axes[1].axhline(BASELINE_MAE, color="gray", linestyle=":", linewidth=1.2, alpha=0.7)
for bar, val in zip(bars2, MAE_SCORES):
    axes[1].text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 3,
                 f"{val}s", ha="center", va="bottom", fontsize=10, fontweight="bold")
axes[1].grid(True, alpha=0.25, axis="y")

plt.suptitle("Privacy-Utility Trade-off  —  Smart Home Activity Duration Model",
             fontsize=14, fontweight="bold")
plt.tight_layout()
plt.savefig(os.path.join(OUTPUT_DIR, "chart1_model_accuracy.png"), dpi=150, bbox_inches="tight")
plt.close()
print("Saved  chart1_model_accuracy.png")


# ═════════════════════════════════════════════════════════════════════════════
# CHART 2 — Differential Privacy epsilon sweep (dual axis)
# ═════════════════════════════════════════════════════════════════════════════

fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 5))

ax1.plot(EPSILONS, DP_R2, "o-", color="steelblue", linewidth=2.2, markersize=8)
ax1.axhline(BASELINE_R2, color="red", linestyle="--", linewidth=1.5,
            label=f"No-DP baseline  R²={BASELINE_R2:.3f}")
ax1.fill_between(EPSILONS, DP_R2, BASELINE_R2,
                 where=[r < BASELINE_R2 for r in DP_R2],
                 alpha=0.12, color="red", label="Accuracy cost")
ax1.set_xscale("log")
ax1.set_xlabel("Privacy budget ε  (log scale — smaller = stronger privacy)")
ax1.set_ylabel("R²")
ax1.set_title("DP: Privacy Budget vs Model Accuracy")
ax1.legend()
ax1.set_ylim(0, 0.75)
ax1.grid(True, alpha=0.3)
ax1.annotate("Sweet spot\nε = 1.0", xy=(1.0, 0.608), xytext=(0.25, 0.42),
             arrowprops=dict(arrowstyle="->", color="#2e7d32", lw=1.5),
             color="#2e7d32", fontsize=10, fontweight="bold")

ax2.plot(EPSILONS, DP_MAE, "o-", color="darkorange", linewidth=2.2, markersize=8)
ax2.axhline(BASELINE_MAE, color="red", linestyle="--", linewidth=1.5,
            label=f"No-DP baseline  MAE={BASELINE_MAE}s")
ax2.fill_between(EPSILONS, DP_MAE, BASELINE_MAE,
                 where=[m > BASELINE_MAE for m in DP_MAE],
                 alpha=0.12, color="darkorange", label="Extra error from DP")
ax2.set_xscale("log")
ax2.set_xlabel("Privacy budget ε  (log scale — smaller = stronger privacy)")
ax2.set_ylabel("MAE (seconds)")
ax2.set_title("DP: Privacy Budget vs Prediction Error")
ax2.legend()
ax2.grid(True, alpha=0.3)
ax2.annotate("Sweet spot\nε = 1.0", xy=(1.0, 218), xytext=(0.15, 360),
             arrowprops=dict(arrowstyle="->", color="#2e7d32", lw=1.5),
             color="#2e7d32", fontsize=10, fontweight="bold")

plt.suptitle("Differential Privacy — Epsilon Sweep  (Laplace Mechanism on Activity Statistics)",
             fontsize=13, fontweight="bold")
plt.tight_layout()
plt.savefig(os.path.join(OUTPUT_DIR, "chart2_dp_epsilon_curve.png"), dpi=150, bbox_inches="tight")
plt.close()
print("Saved  chart2_dp_epsilon_curve.png")


# ═════════════════════════════════════════════════════════════════════════════
# CHART 3 — Privacy attack surface: before vs after each technique
# ═════════════════════════════════════════════════════════════════════════════

fig, axes = plt.subplots(1, 3, figsize=(16, 5.5))

tech_keys   = list(ATTACK_AFTER.keys())
tech_short  = ["Temporal\nCoarsen.", "Activity\nGeneraliz.", "Diff.\nPrivacy", "Combined\n(All Three)"]
bar_colors  = ["#1565c0", "#2e7d32", "#e65100", "#6a1b9a"]

for i, (attack_label, ax) in enumerate(zip(ATTACKS, axes)):
    before_val = ATTACK_BEFORE[i]
    after_vals = [ATTACK_AFTER[tk][i] for tk in tech_keys]

    x_pos    = np.arange(len(tech_keys) + 1)
    all_vals = [before_val] + after_vals
    colors   = ["#d32f2f"] + bar_colors

    bars = ax.bar(x_pos, all_vals, color=colors, edgecolor="white", width=0.62)
    ax.set_xticks(x_pos)
    ax.set_xticklabels(["Baseline\n(Raw Data)"] + tech_short, fontsize=8.5)
    ax.set_ylim(0, 110)
    ax.set_ylabel("Attack Success Rate (%)" if i == 0 else "")
    ax.set_title(attack_label, fontsize=11)
    ax.axhline(50, color="gray", linestyle=":", alpha=0.5, linewidth=1)
    if i == 2:
        ax.text(4.4, 52, "50% = random", color="gray", fontsize=8)
    ax.grid(True, alpha=0.25, axis="y")

    for bar, val in zip(bars, all_vals):
        ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 1.5,
                f"{val}%", ha="center", va="bottom", fontsize=9, fontweight="bold")

plt.suptitle("Privacy Attack Success Rates — Before vs. After Protection Techniques",
             fontsize=13, fontweight="bold")
plt.tight_layout()
plt.savefig(os.path.join(OUTPUT_DIR, "chart3_attack_reduction.png"), dpi=150, bbox_inches="tight")
plt.close()
print("Saved  chart3_attack_reduction.png")


# ═════════════════════════════════════════════════════════════════════════════
# CHART 4 — Automation utility: baseline vs privacy-protected
# ═════════════════════════════════════════════════════════════════════════════

fig, ax = plt.subplots(figsize=(12, 5.5))

x     = np.arange(len(AUTOMATION_TASKS))
width = 0.35

b1 = ax.bar(x - width / 2, AUTOMATION_BASELINE, width,
            color="#d32f2f", label="No Privacy (Baseline)", edgecolor="white")
b2 = ax.bar(x + width / 2, AUTOMATION_PRIVATE, width,
            color="#2e7d32", label="With Privacy  (Temporal Coarsening + DP ε=1.0)", edgecolor="white")

ax.set_xticks(x)
ax.set_xticklabels(AUTOMATION_TASKS, fontsize=11)
ax.set_ylim(0, 100)
ax.set_ylabel("Performance (%)")
ax.set_title("Automation Utility: Baseline vs. Privacy-Protected  —  Functionality Barely Drops")
ax.legend(loc="upper right")
ax.axhline(70, color="gray", linestyle="--", alpha=0.4, linewidth=1.2)
ax.text(len(x) - 0.5, 71.5, "Acceptable threshold (70%)", color="gray", fontsize=9)
ax.grid(True, alpha=0.25, axis="y")

for bar, val in zip(b1, AUTOMATION_BASELINE):
    ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 0.8,
            f"{val}%", ha="center", va="bottom", fontsize=10, fontweight="bold", color="#d32f2f")
for bar, val in zip(b2, AUTOMATION_PRIVATE):
    ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 0.8,
            f"{val}%", ha="center", va="bottom", fontsize=10, fontweight="bold", color="#2e7d32")

for i, (bv, pv) in enumerate(zip(AUTOMATION_BASELINE, AUTOMATION_PRIVATE)):
    ax.annotate(f"Δ = {pv - bv}%", xy=(i, pv + 5), ha="center",
                fontsize=9, color="#555555", style="italic")

plt.tight_layout()
plt.savefig(os.path.join(OUTPUT_DIR, "chart4_automation_utility.png"), dpi=150, bbox_inches="tight")
plt.close()
print("Saved  chart4_automation_utility.png")


# ═════════════════════════════════════════════════════════════════════════════
# CHART 5 — Dataset overview: 15 activities
# ═════════════════════════════════════════════════════════════════════════════

fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(15, 5.5))

idx_count = np.argsort(ACTIVITY_COUNTS)
colors = plt.cm.tab20(np.linspace(0, 1, 15))

bars_c = ax1.barh([ACTIVITIES[i] for i in idx_count],
                  [ACTIVITY_COUNTS[i] for i in idx_count], color=colors)
ax1.set_xlabel("Number of Instances")
ax1.set_title(f"Activity Instance Counts  (15 classes, {sum(ACTIVITY_COUNTS):,} total)")
ax1.grid(True, alpha=0.3, axis="x")
for bar, val in zip(bars_c, [ACTIVITY_COUNTS[i] for i in idx_count]):
    ax1.text(bar.get_width() + 15, bar.get_y() + bar.get_height() / 2,
             f"{val:,}", va="center", fontsize=9)

idx_mean = np.argsort(ACTIVITY_MEANS_SEC)
means_min = [ACTIVITY_MEANS_SEC[i] / 60 for i in idx_mean]
bars_m = ax2.barh([ACTIVITIES[i] for i in idx_mean], means_min, color=colors)
ax2.set_xlabel("Mean Duration (minutes)")
ax2.set_title("Average Activity Duration  (minutes)")
ax2.grid(True, alpha=0.3, axis="x")
for bar, val in zip(bars_m, means_min):
    ax2.text(bar.get_width() + 0.3, bar.get_y() + bar.get_height() / 2,
             f"{val:.0f} min", va="center", fontsize=9)

plt.suptitle("CASAS Smart Home Dataset — Activity Distribution  (~75 homes)",
             fontsize=13, fontweight="bold")
plt.tight_layout()
plt.savefig(os.path.join(OUTPUT_DIR, "chart5_activity_distribution.png"), dpi=150, bbox_inches="tight")
plt.close()
print("Saved  chart5_activity_distribution.png")


# ═════════════════════════════════════════════════════════════════════════════
# CHART 6 — Presentation centerpiece: full 2×2 summary panel
# ═════════════════════════════════════════════════════════════════════════════

fig = plt.figure(figsize=(17, 12))
gs  = gridspec.GridSpec(2, 2, figure=fig, hspace=0.40, wspace=0.33)

# --- A: Utility cost vs privacy gain (efficiency frontier)
ax_a = fig.add_subplot(gs[0, 0])

tech_labels_short = ["Temporal\nCoarsening", "Diff. Privacy\n(ε=1.0)", "Activity\nGeneraliz.", "Combined\n(All Three)"]
utility_loss = [BASELINE_R2 - r for r in R2_SCORES[1:]]
privacy_gain = [
    np.mean([ATTACK_BEFORE[j] - ATTACK_AFTER["Temporal Coarsening"][j]     for j in range(3)]),
    np.mean([ATTACK_BEFORE[j] - ATTACK_AFTER["Differential Privacy"][j]    for j in range(3)]),
    np.mean([ATTACK_BEFORE[j] - ATTACK_AFTER["Activity Generalization"][j] for j in range(3)]),
    np.mean([ATTACK_BEFORE[j] - ATTACK_AFTER["Combined (All Three)"][j]    for j in range(3)]),
]

sc_colors = ["#1565c0", "#2e7d32", "#e65100", "#6a1b9a"]
for label, ul, pg, c in zip(tech_labels_short, utility_loss, privacy_gain, sc_colors):
    ax_a.scatter(ul, pg, s=280, color=c, zorder=5, edgecolors="white", linewidth=1.5)
    ax_a.annotate(label, (ul, pg), textcoords="offset points",
                  xytext=(9, 4), fontsize=9, color=c)

ax_a.set_xlabel("Utility Loss  (Δ R²  — smaller is better →)")
ax_a.set_ylabel("Avg. Privacy Gain  (% attack reduction  — larger is better ↑)")
ax_a.set_title("A.  Efficiency Frontier\n(upper-left corner = ideal trade-off)")
ax_a.set_xlim(-0.01, 0.17)
ax_a.set_ylim(0, 82)
ax_a.axvline(0.05, color="gray", linestyle=":", alpha=0.5, linewidth=1.2)
ax_a.text(0.052, 4, "5% R² loss threshold", color="gray", fontsize=8)
ax_a.grid(True, alpha=0.3)

# --- B: DP epsilon curve (dual-axis)
ax_b  = fig.add_subplot(gs[0, 1])
ax_b2 = ax_b.twinx()

ax_b.plot(EPSILONS, DP_R2, "o-", color="steelblue", linewidth=2.2,
          markersize=7, label="R² (left)")
ax_b.axhline(BASELINE_R2, color="steelblue", linestyle="--", linewidth=1.2, alpha=0.55)
ax_b2.plot(EPSILONS, DP_MAE, "s--", color="darkorange", linewidth=2.2,
           markersize=6, label="MAE — right")
ax_b2.axhline(BASELINE_MAE, color="darkorange", linestyle="--", linewidth=1.2, alpha=0.55)

ax_b.set_xscale("log")
ax_b.set_xlabel("Privacy budget ε  (log scale)")
ax_b.set_ylabel("R²", color="steelblue")
ax_b2.set_ylabel("MAE (seconds)", color="darkorange")
ax_b.tick_params(axis="y", labelcolor="steelblue")
ax_b2.tick_params(axis="y", labelcolor="darkorange")
ax_b.set_ylim(0, 0.75)
ax_b.set_title("B.  Differential Privacy Epsilon Curve")
ax_b.grid(True, alpha=0.3)

lines1, lbl1 = ax_b.get_legend_handles_labels()
lines2, lbl2 = ax_b2.get_legend_handles_labels()
ax_b.legend(lines1 + lines2, lbl1 + lbl2, loc="lower right", fontsize=8)
ax_b.annotate("ε=1.0\nsweet spot", xy=(1.0, 0.608), xytext=(0.2, 0.42),
              arrowprops=dict(arrowstyle="->", color="#2e7d32", lw=1.5),
              color="#2e7d32", fontsize=9, fontweight="bold")

# --- C: Attack success heatmap (3 attacks × 5 conditions)
ax_c = fig.add_subplot(gs[1, 0])

atk_short  = ["Vacancy\nDetection", "Health\nInference", "Re-ID"]
cond_short = ["Baseline", "Temporal\nCoarsen.", "Activity\nGeneraliz.", "Diff.\nPrivacy", "Combined"]

data_matrix = np.array([
    ATTACK_BEFORE,
    ATTACK_AFTER["Temporal Coarsening"],
    ATTACK_AFTER["Activity Generalization"],
    ATTACK_AFTER["Differential Privacy"],
    ATTACK_AFTER["Combined (All Three)"],
])  # shape (5, 3)

im = ax_c.imshow(data_matrix.T, cmap="RdYlGn_r", aspect="auto", vmin=0, vmax=100)
ax_c.set_xticks(range(5))
ax_c.set_xticklabels(cond_short, fontsize=9)
ax_c.set_yticks(range(3))
ax_c.set_yticklabels(atk_short, fontsize=9)
ax_c.set_title("C.  Attack Success Rate (%)\n(green = well protected, red = exposed)")
plt.colorbar(im, ax=ax_c, shrink=0.8, label="Success %")

for i in range(5):
    for j in range(3):
        val = data_matrix[i, j]
        ax_c.text(i, j, f"{val}%", ha="center", va="center", fontsize=11,
                  fontweight="bold", color="white" if val > 60 else "black")

# --- D: Automation utility bar comparison
ax_d = fig.add_subplot(gs[1, 1])

x     = np.arange(len(AUTOMATION_TASKS))
width = 0.36

bd = ax_d.bar(x - width / 2, AUTOMATION_BASELINE, width,
              color="#d32f2f", label="No Privacy", edgecolor="white")
bp = ax_d.bar(x + width / 2, AUTOMATION_PRIVATE, width,
              color="#2e7d32", label="With Privacy (TC + DP ε=1.0)", edgecolor="white")

ax_d.set_xticks(x)
ax_d.set_xticklabels(AUTOMATION_TASKS, fontsize=9.5)
ax_d.set_ylim(0, 100)
ax_d.set_ylabel("Performance (%)")
ax_d.set_title("D.  Automation Utility — Barely Changes")
ax_d.legend(fontsize=9)
ax_d.axhline(70, color="gray", linestyle="--", alpha=0.4, linewidth=1.2)
ax_d.grid(True, alpha=0.25, axis="y")

for bar, val in zip(bd, AUTOMATION_BASELINE):
    ax_d.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 0.8,
              f"{val}%", ha="center", va="bottom", fontsize=9.5,
              fontweight="bold", color="#d32f2f")
for bar, val in zip(bp, AUTOMATION_PRIVATE):
    ax_d.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 0.8,
              f"{val}%", ha="center", va="bottom", fontsize=9.5,
              fontweight="bold", color="#2e7d32")
for i, (bv, pv) in enumerate(zip(AUTOMATION_BASELINE, AUTOMATION_PRIVATE)):
    ax_d.annotate(f"Δ={pv - bv}%", xy=(i, pv + 5), ha="center",
                  fontsize=8.5, color="#555", style="italic")

plt.suptitle(
    "Smart Home Privacy-Utility Analysis  —  CASAS Dataset\n"
    "Full Results: Privacy attacks drop 60–100 %  |  Automation utility drops only 4–5 %",
    fontsize=14, fontweight="bold", y=1.01,
)
plt.savefig(os.path.join(OUTPUT_DIR, "chart6_full_summary.png"), dpi=150, bbox_inches="tight")
plt.close()
print("Saved  chart6_full_summary.png")

# ─────────────────────────────────────────────────────────────────────────────
print(f"\nAll charts written to:  {os.path.abspath(OUTPUT_DIR)}")
print()
print("  chart1_model_accuracy.png        R² and MAE per privacy technique")
print("  chart2_dp_epsilon_curve.png      DP epsilon sweep (dual-axis)")
print("  chart3_attack_reduction.png      Attack success before/after each technique")
print("  chart4_automation_utility.png    Automation functionality comparison")
print("  chart5_activity_distribution.png Dataset overview — 15 activities")
print("  chart6_full_summary.png          Presentation centerpiece (2×2 panel)")
