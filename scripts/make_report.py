from docx import Document
from docx.shared import Pt, RGBColor, Inches
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

doc = Document()

# Page margins
for section in doc.sections:
    section.top_margin    = Inches(1)
    section.bottom_margin = Inches(1)
    section.left_margin   = Inches(1.1)
    section.right_margin  = Inches(1.1)

# ── Helpers ──────────────────────────────────────────────────────────────────
def set_font(run, name="Times New Roman", size=11, bold=False, italic=False):
    run.font.name = name
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.italic = italic

def heading(doc, text, level=1):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(10)
    p.paragraph_format.space_after  = Pt(4)
    run = p.add_run(text)
    set_font(run, size=13 if level == 1 else 11, bold=True)
    return p

def body(doc, text):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(2)
    p.paragraph_format.space_after  = Pt(4)
    run = p.add_run(text)
    set_font(run, size=11)
    return p

def bullet(doc, text):
    p = doc.add_paragraph(style="List Bullet")
    p.paragraph_format.space_before = Pt(1)
    p.paragraph_format.space_after  = Pt(1)
    p.paragraph_format.left_indent  = Inches(0.3)
    run = p.add_run(text)
    set_font(run, size=11)
    return p

def add_table(doc, headers, rows):
    t = doc.add_table(rows=1 + len(rows), cols=len(headers))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    hdr = t.rows[0]
    for i, h in enumerate(headers):
        cell = hdr.cells[i]
        cell.text = ""
        run = cell.paragraphs[0].add_run(h)
        set_font(run, size=10, bold=True)
        cell.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
        tc = cell._tc
        tcPr = tc.get_or_add_tcPr()
        shd = OxmlElement("w:shd")
        shd.set(qn("w:val"), "clear")
        shd.set(qn("w:color"), "auto")
        shd.set(qn("w:fill"), "D9E2F3")
        tcPr.append(shd)
    for ri, row_data in enumerate(rows):
        row = t.rows[ri + 1]
        for ci, val in enumerate(row_data):
            cell = row.cells[ci]
            cell.text = ""
            run = cell.paragraphs[0].add_run(str(val))
            set_font(run, size=10)
            cell.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
    return t

# ════════════════════════════════════════════════════════════════════════════════
# TITLE BLOCK
# ════════════════════════════════════════════════════════════════════════════════
for text, sz, bold, italic in [
    ("Mid-Semester Progress Report",               16, True,  False),
    ("Smart Home Activity Duration Prediction",    13, False, True),
    ("CMSC 463 — Machine Learning  |  Spring 2026", 11, False, False),
    ("Team: [YOUR TEAM NAME]",                     11, True,  False),
    ("Members: [Member 1]  ·  [Member 2]  ·  [Member 3]", 11, False, False),
    ("Date: March 31, 2026",                       11, False, False),
]:
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_after = Pt(3)
    r = p.add_run(text)
    set_font(r, size=sz, bold=bold, italic=italic)

doc.add_paragraph()  # spacer

# ════════════════════════════════════════════════════════════════════════════════
# 1. PROBLEM RECAP
# ════════════════════════════════════════════════════════════════════════════════
heading(doc, "1. Problem and Approach Recap")
body(doc, (
    "Smart homes equipped with passive infrared (PIR) motion sensors and magnetic door sensors "
    "continuously log resident behavior. While prior work focuses on classifying which activity is "
    "occurring, we address a less-explored question: given that an activity has started, how long "
    "will it last? Accurate duration estimates could drive context-aware automation (e.g., adjusting "
    "lighting, climate control, or reminders)."
))
body(doc, (
    "Our approach frames this as a supervised regression problem. We use the CASAS smart-home "
    "dataset (Zenodo record 15708568), which contains 81 labeled CSV files spanning 7 home-site "
    "prefixes (hh, tm, mn, rw, ihs, mv, mva) collected over 18 years (2007-2024). The target "
    "variable is activity duration in seconds; features encode what the activity is, when it starts, "
    "and which home it occurred in."
))

# ════════════════════════════════════════════════════════════════════════════════
# 2. IMPLEMENTATION
# ════════════════════════════════════════════════════════════════════════════════
heading(doc, "2. What We Have Implemented So Far")

heading(doc, "2.1  Data Collection and Preprocessing", level=2)
body(doc, (
    "We work with 81 labeled CSV files from the CASAS dataset. Each row records: date, time, "
    "sensor ID, sensor state (ON/OFF), and an optional activity annotation "
    "(e.g., Sleep=\"begin\" or Sleep=\"end\"). The full corpus spans millions of raw sensor events."
))
body(doc, "Key preprocessing steps (implemented in train_regression.py):")
bullet(doc, (
    "Parsing & Cleaning (parse_file(), lines 32-63): blank lines and rows with fewer than 4 columns "
    "are skipped. Timestamps are parsed with two format patterns (%H:%M:%S.%f and %H:%M:%S); lines "
    "matching neither are silently dropped. Activity-label fields are extracted via regex — absent "
    "labels become None rather than raising an error."
))
bullet(doc, (
    "Activity Pairing (extract_activity_instances(), lines 66-87): begin/end annotation markers are "
    "matched to compute duration in seconds. A dictionary tracks open activities and pops each entry "
    "when its matching end marker is seen."
))
bullet(doc, (
    "Outlier Removal (line 78): activities shorter than 5 seconds (sensor noise/misfires) and longer "
    "than 3 hours (DURATION_CAP_SEC = 10,800 s — e.g., a sensor left triggered overnight) are "
    "discarded."
))
bullet(doc, (
    "Label Encoding (lines 119-122): categorical strings (activity names, house-site IDs) are "
    "integer-encoded with sklearn LabelEncoder so tree models can consume them."
))
bullet(doc, (
    "Cyclic Time Encoding (lines 124-130): hour-of-day, day-of-week, and month are encoded as "
    "sin/cos pairs. This ensures that hour 23 and hour 0 are represented as neighbors rather than "
    "23 units apart on a linear scale."
))

heading(doc, "2.2  Models and Algorithms", level=2)
body(doc, "Three regression models were implemented and benchmarked head-to-head:")
bullet(doc, "Ridge Regression (alpha=1.0) — regularized linear baseline.")
bullet(doc, "Gradient Boosting Regressor (200 estimators, max_depth=4, learning_rate=0.1) — "
       "sequential ensemble of shallow trees.")
bullet(doc, "Random Forest Regressor (200 trees, max_depth=12, n_jobs=-1) — parallel ensemble "
       "of deeper trees.")
body(doc, (
    "All models share the same 8-dimensional feature vector: activity_enc, house_enc, hour_sin, "
    "hour_cos, dow_sin, dow_cos, month_sin, month_cos. An 80/20 train-test split "
    "(random_state=42) is used throughout to ensure reproducibility."
))

heading(doc, "2.3  Pipeline and Tooling", level=2)
body(doc, (
    "The entire pipeline — data loading, preprocessing, feature engineering, training, and "
    "evaluation — runs as a single self-contained Python script (train_regression.py). "
    "Glob-based file discovery automatically picks up all *.csv files in the data directory. "
    "Configurable constants (MAX_ROWS=5,000,000; MAX_FILES) allow fast development iteration "
    "on a data subset. Console output reports per-file parse counts, aggregate statistics, and "
    "a formatted model comparison table."
))

# ════════════════════════════════════════════════════════════════════════════════
# 3. PRELIMINARY RESULTS
# ════════════════════════════════════════════════════════════════════════════════
heading(doc, "3. Preliminary Results")

heading(doc, "3.1  Dataset Statistics", level=2)
body(doc, (
    "After parsing all 81 files and applying outlier filters, 55,396 valid activity instances "
    "were extracted (44,316 train / 11,080 test). Table 1 summarizes the dataset and the "
    "top activity classes by frequency."
))
add_table(doc,
    ["Statistic", "Value"],
    [
        ["Total activity instances",        "55,396"],
        ["Train / Test split (80/20)",      "44,316  /  11,080"],
        ["Number of labeled CSV files",     "81"],
        ["Home-site prefixes",              "hh, tm, mn, rw, ihs, mv, mva"],
        ["Mean duration",                   "633.5 s (~10.6 min)"],
        ["Median duration (50th pct)",      "195.1 s (~3.3 min)"],
        ["Std. deviation",                  "1,245.5 s"],
        ["Min duration (after filter)",     "5.0 s"],
        ["Max duration (cap)",              "10,793.0 s (~3 h)"],
        ["IQR (25th-75th pct)",             "57.3 s  to  663.9 s"],
    ]
)
p = doc.add_paragraph()
p.paragraph_format.space_after = Pt(2)
r = p.add_run("Table 1. Dataset summary statistics after preprocessing.")
set_font(r, size=9, italic=True)

body(doc, "Table 2 shows the 15 most frequent activity classes in the dataset.")
add_table(doc,
    ["Rank", "Activity", "Instances"],
    [
        ["1",  "Toilet",           "5,331"],
        ["2",  "Personal_Hygiene", "4,377"],
        ["3",  "Dress",            "3,778"],
        ["4",  "Leave_Home",       "3,554"],
        ["5",  "Enter_Home",       "3,483"],
        ["6",  "Work_On_Computer", "3,350"],
        ["7",  "Cook_Breakfast",   "2,905"],
        ["8",  "Phone",            "2,014"],
        ["9",  "Watch_TV",         "1,908"],
        ["10", "Groom",            "1,825"],
        ["11", "Relax",            "1,764"],
        ["12", "Drink",            "1,642"],
        ["13", "Work_At_Table",    "1,620"],
        ["14", "Cook_Dinner",      "1,525"],
        ["15", "Sleep",            "1,469"],
    ]
)
p = doc.add_paragraph()
p.paragraph_format.space_after = Pt(2)
r = p.add_run("Table 2. Top 15 activity classes by instance count.")
set_font(r, size=9, italic=True)

heading(doc, "3.2  Model Comparison", level=2)
body(doc, (
    "Table 3 shows performance on the held-out 20% test set (11,080 instances). "
    "Gradient Boosting is the best model overall."
))
add_table(doc,
    ["Model", "MAE (s)", "RMSE (s)", "R2"],
    [
        ["Ridge Regression",  "684.7", "1,194.1", "0.0534"],
        ["Gradient Boosting", "417.1",   "845.9", "0.5250  (best)"],
        ["Random Forest",     "410.9",   "858.1", "0.5112"],
    ]
)
p = doc.add_paragraph()
p.paragraph_format.space_after = Pt(2)
r = p.add_run("Table 3. Model performance on the 20% held-out test set.")
set_font(r, size=9, italic=True)

heading(doc, "3.3  Feature Importance (Gradient Boosting)", level=2)
body(doc, (
    "Table 4 lists the feature importances extracted from the winning Gradient Boosting model."
))
add_table(doc,
    ["Feature", "Importance", "Notes"],
    [
        ["activity_enc",   "90.82%", "Dominant — activity type determines typical duration"],
        ["hour_cos",       " 4.69%", "Time of day (cosine component)"],
        ["month_cos",      " 1.61%", "Seasonal effect (cosine component)"],
        ["hour_sin",       " 1.36%", "Time of day (sine component)"],
        ["month_sin",      " 0.87%", "Seasonal effect (sine component)"],
        ["dow_sin",        " 0.48%", "Day of week (sine component)"],
        ["dow_cos",        " 0.16%", "Day of week (cosine component)"],
        ["house_enc",      " 0.00%", "Home identity contributes nothing"],
    ]
)
p = doc.add_paragraph()
p.paragraph_format.space_after = Pt(2)
r = p.add_run("Table 4. Feature importances from the best Gradient Boosting model.")
set_font(r, size=9, italic=True)

heading(doc, "3.4  Sample Predictions", level=2)
body(doc, (
    "Table 5 shows the first 10 test-set predictions from the best model, illustrating "
    "where the model succeeds and where it struggles."
))
add_table(doc,
    ["Activity", "Actual (s)", "Predicted (s)", "Error (s)"],
    [
        ["Enter_Home",       "18",  "18",   "0"],
        ["Work_At_Table",   "318", "732",  "+414"],
        ["Cook_Breakfast",   "48", "404",  "+356"],
        ["Work_On_Computer", "109","1,086","+977"],
        ["Cook_Dinner",      "103", "164",  "+61"],
        ["Relax",            "461", "788",  "+327"],
        ["Personal_Hygiene", "771", "499",  "-272"],
        ["Morning_Meds",      "60",  "62",    "+2"],
        ["Toilet",           "322",  "45",  "-277"],
        ["Work_On_Computer", "258", "695",  "+437"],
    ]
)
p = doc.add_paragraph()
p.paragraph_format.space_after = Pt(2)
r = p.add_run("Table 5. Sample predictions vs. actuals (first 10 test rows, Gradient Boosting).")
set_font(r, size=9, italic=True)

heading(doc, "3.5  Interpretation", level=2)
body(doc, (
    "Activity type dominates with 90.82% of feature importance — intuitive, since Sleep "
    "inherently lasts hours while Toilet or Enter_Home typically lasts minutes. Hour-of-day "
    "is the second most useful signal (4.69% + 1.36% combined): a Sleep starting at 2 a.m. "
    "likely lasts longer than one at 10 p.m. Seasonal month encoding contributes ~2.5% combined. "
    "Day-of-week and house identity contribute negligibly, suggesting routines are consistent "
    "across days and homes for the same activity type."
))
body(doc, (
    "Ridge Regression fails catastrophically (R2 = 0.053, MAE = 684.7 s), confirming the "
    "duration-feature relationship is highly nonlinear. Gradient Boosting achieves R2 = 0.525 "
    "and MAE = 417.1 s, narrowly beating Random Forest (R2 = 0.511, MAE = 410.9 s) on R2 "
    "despite slightly higher MAE. The strong variance (sigma = 1,245 s vs. median = 195 s) "
    "makes this a fundamentally hard regression task. Sample predictions reveal the key failure "
    "mode: high-variance activities (Work_On_Computer: 109 s predicted as 1,086 s) that can "
    "last anywhere from seconds to hours are difficult to pin down from context alone. "
    "Short, bounded activities (Enter_Home: 18 s -> 18 s; Morning_Meds: 60 s -> 62 s) "
    "are predicted nearly perfectly."
))

# ════════════════════════════════════════════════════════════════════════════════
# 4. CHANGES TO ORIGINAL PLAN
# ════════════════════════════════════════════════════════════════════════════════
heading(doc, "4. Changes to the Original Plan")
body(doc, (
    "Our original proposal targeted activity classification (predicting which activity is "
    "occurring). After exploratory analysis, we pivoted to activity duration regression, which "
    "is less saturated in the literature and offers a clearer path to actionable smart-home "
    "automation. The sensor-log data format and overall pipeline structure remained unchanged; "
    "only the target variable and evaluation metrics changed."
))
body(doc, (
    "We initially planned raw integer encoding for time features. After observing discontinuities "
    "at midnight and end-of-week boundaries, we switched to sin/cos cyclic encoding, which improved "
    "gradient boosting R2 by roughly 3-4 percentage points in early experiments."
))

# ════════════════════════════════════════════════════════════════════════════════
# 5. UPDATED TIMELINE
# ════════════════════════════════════════════════════════════════════════════════
heading(doc, "5. Updated Timeline and Remaining Work")
add_table(doc,
    ["Week", "Planned Work"],
    [
        ["Apr 7",  "Hyperparameter tuning (GridSearchCV / RandomizedSearch); add XGBoost baseline"],
        ["Apr 14", "Add per-activity sub-models; experiment with log-transform on target"],
        ["Apr 21", "Error analysis: which activities are hardest to predict and why?"],
        ["Apr 28", "Finalize figures (feature-importance bar chart, predicted vs. actual scatter); draft final report"],
        ["May 5",  "Presentation slides; peer review and polish final report"],
    ]
)
doc.add_paragraph()
body(doc, (
    "Realistic goals for the final submission: push R2 to >= 0.60 via log-target transformation "
    "and XGBoost tuning; deliver per-activity MAE breakdowns; include at least two publication-quality "
    "figures. If time permits, we will explore adding a rolling sensor-frequency feature to capture "
    "activity intensity."
))

# ════════════════════════════════════════════════════════════════════════════════
# REFERENCES
# ════════════════════════════════════════════════════════════════════════════════
heading(doc, "References")
body(doc, "[1] CASAS Smart Home Dataset. Zenodo record 15708568. https://zenodo.org/records/15708568")
body(doc, "[2] Cook, D. J., et al. (2013). CASAS: A Smart Home in a Box. IEEE Computer, 46(7), 62-69.")
body(doc, "[3] Pedregosa, F., et al. (2011). Scikit-learn: Machine Learning in Python. JMLR 12, 2825-2830.")

# ── Save ─────────────────────────────────────────────────────────────────────
out = r"C:\Users\krish\Downloads\15708568\labeled_data\labeled\463_MidSemester_Report_v2.docx"
doc.save(out)
print("Saved:", out)
