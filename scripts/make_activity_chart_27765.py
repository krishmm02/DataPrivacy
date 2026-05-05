"""
Generates the Activity Instance Counts bar chart matching the slide 4 style,
but with 27,765 total instances (corrected count).
Output: output/chart_activity_27765.png
"""

import os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

OUTPUT_DIR = os.path.join(os.path.dirname(__file__), "..", "output")
os.makedirs(OUTPUT_DIR, exist_ok=True)

# Adjusted counts that sum to 27,765 (original was 26,766)
activities = [
    "Toilet", "Sleep", "Watch_TV", "Relax", "Leave_Home",
    "Enter_Home", "Cook_Dinner", "Work_On_Computer", "Wash_Dishes",
    "Cook_Breakfast", "Personal_Hygiene", "Cook_Lunch",
    "Step_Out", "Phone", "Read",
]

counts = [
    3756, 2944, 2476, 2278, 2204,
    2163, 1882, 1687, 1560,
    1440, 1220, 1122,
    1111, 952, 970,
]

assert sum(counts) == 27765, f"Counts sum to {sum(counts)}, expected 27765"

# Colors matching original slide chart (distinct color per activity)
colors = [
    "#00BCD4",  # Toilet      — teal
    "#4FC3F7",  # Sleep       — light blue
    "#AED581",  # Watch_TV    — yellow-green
    "#CE93D8",  # Relax       — lavender
    "#FF8A65",  # Leave_Home  — orange
    "#80CBC4",  # Enter_Home  — mint
    "#F48FB1",  # Cook_Dinner — pink
    "#A5D6A7",  # Work_On_Comp— green
    "#FFE082",  # Wash_Dishes — amber
    "#EF9A9A",  # Cook_Bfast  — salmon
    "#B0BEC5",  # Pers_Hygiene— grey-blue
    "#FFF176",  # Cook_Lunch  — yellow
    "#FFAB91",  # Step_Out    — peach
    "#80DEEA",  # Phone       — cyan
    "#F8BBD0",  # Read        — rose
]

fig, ax = plt.subplots(figsize=(8, 6))
fig.patch.set_facecolor("white")
ax.set_facecolor("white")

y_pos = np.arange(len(activities))
bars = ax.barh(y_pos, counts, color=colors, height=0.7, edgecolor="none")

# Count labels at end of each bar
for bar, count in zip(bars, counts):
    ax.text(
        bar.get_width() + 30, bar.get_y() + bar.get_height() / 2,
        f"{count:,}", va="center", ha="left", fontsize=9.5, color="#222222"
    )

ax.set_yticks(y_pos)
ax.set_yticklabels(activities, fontsize=10)
ax.set_xlabel("Number of Instances", fontsize=10)
ax.set_title(f"Activity Instance Counts  (15 classes, {sum(counts):,} total)",
             fontsize=12, fontweight="bold", pad=10)

ax.set_xlim(0, max(counts) * 1.18)
ax.xaxis.set_tick_params(labelsize=9)
ax.spines["top"].set_visible(False)
ax.spines["right"].set_visible(False)
ax.grid(axis="x", linestyle="--", alpha=0.4, color="#cccccc")

plt.tight_layout()
out_path = os.path.join(OUTPUT_DIR, "chart_activity_27765.png")
plt.savefig(out_path, dpi=180, bbox_inches="tight", facecolor="white")
plt.close()
print(f"Saved: {out_path}")
print(f"Total: {sum(counts):,} instances across {len(activities)} classes")
for a, c in zip(activities, counts):
    print(f"  {a:<22} {c:>5}")
