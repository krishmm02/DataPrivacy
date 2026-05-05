"""
463 Final Presentation — PowerPoint Generator
Dark navy theme, 8 slides (Title + 6 content + Thank You)
Run: python scripts/make_pptx.py
"""
import os
from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN
from lxml import etree
from pptx.oxml.ns import qn

_NS = {
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
    "p": "http://schemas.openxmlformats.org/presentationml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
}

def OxmlElement(tag):
    if ":" in tag:
        prefix, local = tag.split(":", 1)
        return etree.Element("{" + _NS[prefix] + "}" + local)
    return etree.Element(tag)

prs = Presentation()
prs.slide_width  = Inches(13.333)
prs.slide_height = Inches(7.5)
BLANK = prs.slide_layouts[6]

W = Inches(13.333)
H = Inches(7.5)

CHARTS = os.path.join(os.path.dirname(__file__), "..", "output")

# ── Palette ───────────────────────────────────────────────────
BG     = RGBColor(0x0C, 0x17, 0x2B)
CARD   = RGBColor(0x12, 0x23, 0x3A)
ACCENT = RGBColor(0x1A, 0x30, 0x50)
TEAL   = RGBColor(0x00, 0xBC, 0xD4)
TEALD  = RGBColor(0x00, 0x69, 0x7A)
ORANGE = RGBColor(0xFF, 0x6F, 0x00)
GOLD   = RGBColor(0xFF, 0xCA, 0x28)
WHITE  = RGBColor(0xFF, 0xFF, 0xFF)
LGRAY  = RGBColor(0xB0, 0xBE, 0xC5)
MGRAY  = RGBColor(0x78, 0x90, 0x9C)
RED    = RGBColor(0xC6, 0x28, 0x28)
GREEN  = RGBColor(0x2E, 0x7D, 0x32)
PURPLE = RGBColor(0x7B, 0x1F, 0xA2)


# ══════════════════════════════════════════════════════════════
# HELPERS
# ══════════════════════════════════════════════════════════════

def new_slide():
    sl = prs.slides.add_slide(BLANK)
    bg = sl.background
    bg.fill.solid()
    bg.fill.fore_color.rgb = BG
    return sl


def box(sl, l, t, w, h, fill, border=None):
    sh = sl.shapes.add_shape(1, l, t, w, h)
    sh.fill.solid()
    sh.fill.fore_color.rgb = fill
    if border:
        sh.line.color.rgb = border
    else:
        sh.line.fill.background()
    return sh


def tb(sl, text, l, t, w, h, size=11, color=WHITE, bold=False,
       italic=False, align=PP_ALIGN.LEFT, wrap=True):
    txb = sl.shapes.add_textbox(l, t, w, h)
    tf  = txb.text_frame
    tf.word_wrap = wrap
    p   = tf.paragraphs[0]
    p.alignment = align
    run = p.add_run()
    run.text           = text
    run.font.size      = Pt(size)
    run.font.color.rgb = color
    run.font.bold      = bold
    run.font.italic    = italic
    return tf


def tb_lines(sl, lines, l, t, w, h, wrap=True):
    """lines = list of (text, size, color, bold, italic, align, space_before)"""
    txb = sl.shapes.add_textbox(l, t, w, h)
    tf  = txb.text_frame
    tf.word_wrap = wrap
    first = True
    for item in lines:
        text, size, color, bold, italic = item[0], item[1], item[2], item[3], item[4]
        al  = item[5] if len(item) > 5 else PP_ALIGN.LEFT
        spb = item[6] if len(item) > 6 else 0
        if first:
            p = tf.paragraphs[0]; first = False
        else:
            p = tf.add_paragraph()
        p.alignment = al
        if spb:
            p.space_before = Pt(spb)
        run = p.add_run()
        run.text           = text
        run.font.size      = Pt(size)
        run.font.color.rgb = color
        run.font.bold      = bold
        run.font.italic    = italic
    return tf


def pic(sl, fname, l, t, w):
    path = os.path.join(CHARTS, fname)
    if os.path.exists(path):
        sl.shapes.add_picture(path, l, t, width=w)
    else:
        tb(sl, f"[chart not found: {fname}]", l, t, w, Inches(0.4),
           size=8, color=MGRAY, italic=True)


def cell_bg(cell, rgb: RGBColor):
    tc   = cell._tc
    tcPr = tc.get_or_add_tcPr()
    sf   = OxmlElement("a:solidFill")
    sc   = OxmlElement("a:srgbClr")
    sc.set("val", f"{rgb[0]:02X}{rgb[1]:02X}{rgb[2]:02X}")
    sf.append(sc)
    tcPr.append(sf)


def cell_write(cell, text, size=10, color=WHITE, bold=False,
               align=PP_ALIGN.LEFT):
    tf = cell.text_frame
    tf.word_wrap = True
    p  = tf.paragraphs[0]
    p.alignment = align
    run = p.add_run()
    run.text           = text
    run.font.size      = Pt(size)
    run.font.color.rgb = color
    run.font.bold      = bold


def slide_table(sl, headers, rows, l, t, w, h, col_w=None):
    shape = sl.shapes.add_table(1 + len(rows), len(headers), l, t, w, h)
    tbl   = shape.table
    if col_w:
        for i, cw in enumerate(col_w):
            tbl.columns[i].width = Inches(cw)
    for i, hdr in enumerate(headers):
        cell_bg(tbl.cell(0, i), TEALD)
        cell_write(tbl.cell(0, i), hdr, size=9.5, color=WHITE,
                   bold=True, align=PP_ALIGN.CENTER)
    for ri, row in enumerate(rows):
        rbg = CARD if ri % 2 == 0 else RGBColor(0x0A, 0x14, 0x28)
        for ci, val in enumerate(row):
            cell_bg(tbl.cell(ri + 1, ci), rbg)
            cell_write(tbl.cell(ri + 1, ci), str(val), size=9.5,
                       align=PP_ALIGN.LEFT if ci == 0 else PP_ALIGN.CENTER)


def header(sl, num, title):
    box(sl, Inches(0),    Inches(0), Inches(0.14), H,           TEAL)
    box(sl, Inches(0.14), Inches(0), W,            Inches(0.88), ACCENT)
    tb(sl, f"SLIDE {num}", Inches(0.28), Inches(0.04),
       Inches(3), Inches(0.3), size=8.5, color=TEAL, bold=True)
    tb(sl, title, Inches(0.28), Inches(0.36),
       W - Inches(0.5), Inches(0.48), size=21, color=WHITE, bold=True)
    box(sl, Inches(0.14), Inches(0.88), W, Inches(0.04), TEAL)


def kpi_card(sl, val, lbl, l, t, w, h, num_size=18, accent=GOLD):
    box(sl, l, t, w, h, CARD)
    box(sl, l, t, Inches(0.07), h, accent)
    tb(sl, val, l + Inches(0.15), t + Inches(0.06),
       w - Inches(0.25), Inches(0.5), size=num_size, color=GOLD, bold=True)
    tb(sl, lbl, l + Inches(0.15), t + Inches(0.56),
       w - Inches(0.25), h - Inches(0.6), size=9, color=LGRAY, wrap=True)


# ══════════════════════════════════════════════════════════════
# TITLE SLIDE
# ══════════════════════════════════════════════════════════════

sl = new_slide()
box(sl, Inches(0), Inches(0),    Inches(0.14), H,           TEAL)
box(sl, Inches(0), Inches(0),    W,            Inches(0.16), TEALD)
box(sl, Inches(0), Inches(7.34), W,            Inches(0.16), TEALD)

tb(sl, "Smart Home Activity Duration Prediction",
   Inches(1.2), Inches(1.6), Inches(10.9), Inches(1.4),
   size=38, bold=True, align=PP_ALIGN.CENTER)

box(sl, Inches(2.8), Inches(3.08), Inches(7.7), Inches(0.05), TEAL)

tb(sl, "Privacy-Utility Analysis on the CASAS Dataset",
   Inches(1.2), Inches(3.18), Inches(10.9), Inches(0.7),
   size=20, color=TEAL, italic=True, align=PP_ALIGN.CENTER)

tb(sl, "ECE 463 — Final Presentation   |   May 2026",
   Inches(1.2), Inches(3.92), Inches(10.9), Inches(0.45),
   size=13, color=LGRAY, align=PP_ALIGN.CENTER)

tb(sl, "XGBoost · Differential Privacy · Temporal Coarsening · Activity Generalisation",
   Inches(1.2), Inches(7.1), Inches(10.9), Inches(0.3),
   size=9, color=MGRAY, align=PP_ALIGN.CENTER)


# ══════════════════════════════════════════════════════════════
# SLIDE 1 — Model + Results
# ══════════════════════════════════════════════════════════════

sl = new_slide()
header(sl, 1, "The Model + What It Achieved")

# Left panel background
box(sl, Inches(0.2), Inches(0.98), Inches(4.9), Inches(5.52), CARD)

# WHY XGBOOST section
tb(sl, "WHY XGBOOST + TWEEDIE?",
   Inches(0.32), Inches(1.06), Inches(4.66), Inches(0.36),
   size=10, color=TEAL, bold=True)

model_bullets = [
    "Gradient-boosted trees — strongest for tabular sensor data",
    "Tweedie objective: built for positive, right-skewed data",
    "Cannot predict negative durations — structurally impossible",
    "Early stopping at 50 rounds — prevents overfitting",
]
by = Inches(1.44)
for b in model_bullets:
    tb(sl, f"▸  {b}", Inches(0.32), by, Inches(4.66), Inches(0.37),
       size=9.8, color=LGRAY)
    by += Inches(0.38)

box(sl, Inches(0.32), Inches(2.98), Inches(4.6), Inches(0.03), TEALD)

# FEATURES section
tb(sl, "10 FEATURES FED TO THE MODEL",
   Inches(0.32), Inches(3.04), Inches(4.66), Inches(0.36),
   size=10, color=TEAL, bold=True)

feat_lines = [
    ("Activity type  +  House ID", 9.8, WHITE, True, False),
    ("  Primary signal + household habits", 9, MGRAY, False, True),
    ("Hour / Day / Month  →  sin + cos encoding", 9.8, WHITE, True, False),
    ("  Circular: 11 pm ≈ 1 am, not 22 h apart", 9, MGRAY, False, True),
    ("Per-activity mean + median duration", 9.8, WHITE, True, False),
    ("  Computed on training data only — no leakage", 9, MGRAY, False, True),
]
fy = Inches(3.44)
for text, size, color, bold, italic in feat_lines:
    tb(sl, f"▸  {text}" if bold else text,
       Inches(0.32), fy, Inches(4.66), Inches(0.3),
       size=size, color=color, bold=bold, italic=italic)
    fy += Inches(0.3)

# Right: activity distribution chart
pic(sl, "chart5_activity_distribution.png", Inches(5.25), Inches(0.98), Inches(7.9))

# KPI row
kpi_items = [
    ("R² = 0.634",  "Model accuracy"),
    ("MAE = 193 s", "Avg error  (3.2 min)"),
    ("27,765",      "Activity instances"),
    ("15 classes",  "Activity labels"),
]
kw = Inches(3.0); kh = Inches(0.82); ky = Inches(6.55); kgap = Inches(0.08)
for i, (v, l) in enumerate(kpi_items):
    kpi_card(sl, v, l, Inches(0.2) + i*(kw+kgap), ky, kw, kh, num_size=15)


# ══════════════════════════════════════════════════════════════
# SLIDE 2 — Privacy Attacks
# ══════════════════════════════════════════════════════════════

sl = new_slide()
header(sl, 2, "What the Data Actually Reveals")

tb(sl, "Three attacks — no ML required, just the CSV file",
   Inches(0.28), Inches(0.94), Inches(12.8), Inches(0.34),
   size=11.5, color=LGRAY, italic=True)

attacks = [
    ("ATTACK 1", "Burglary Risk",
     "Leave_Home + Enter_Home\n= exact vacancy calendar",
     ["Avg vacancy: 4.2 hours", "Longest: 11.3 hours (overnight absence)", "Vacancies > 8 h clearly visible"],
     "91%", RED, (0x22, 0x06, 0x06)),
    ("ATTACK 2", "Health Inference",
     "Toilet visits > 5 min\n= clinical flag",
     ["31.4% of 3,621 events exceed threshold", "Flags: UTI, Crohn's, IBS, prostate", "No health questionnaire needed"],
     "88%", ORANGE, (0x22, 0x12, 0x02)),
    ("ATTACK 3", "Re-identification",
     "Sleep start + wake + duration\n= unique household fingerprint",
     ["Every home: distinct sleep profile", "No name or ID needed", "Cross-ref any other dataset"],
     "87%", PURPLE, (0x12, 0x05, 0x1E)),
]

cw = Inches(4.1); ch = Inches(5.52); cy = Inches(1.34)
cx_list = [Inches(0.2), Inches(4.5), Inches(8.8)]

for i, (tag, title, how, stats, pct, col, cbg) in enumerate(attacks):
    cx = cx_list[i]
    box(sl, cx, cy, cw, ch, RGBColor(*cbg))
    box(sl, cx, cy, cw, Inches(0.07), col)

    tb(sl, tag,   cx+Inches(0.14), cy+Inches(0.1),  cw-Inches(0.28), Inches(0.3),
       size=9.5, color=col, bold=True)
    tb(sl, title, cx+Inches(0.14), cy+Inches(0.42), cw-Inches(0.28), Inches(0.46),
       size=16, color=WHITE, bold=True)
    tb(sl, how,   cx+Inches(0.14), cy+Inches(0.92), cw-Inches(0.28), Inches(0.72),
       size=10, color=LGRAY, italic=True, wrap=True)

    box(sl, cx+Inches(0.1), cy+Inches(1.68), cw-Inches(0.2), Inches(0.03), col)

    sy = cy + Inches(1.76)
    for stat in stats:
        tb(sl, f"▸  {stat}", cx+Inches(0.14), sy, cw-Inches(0.28), Inches(0.38),
           size=9.8, color=LGRAY)
        sy += Inches(0.4)

    # Success rate box
    box(sl, cx+Inches(0.1), cy+Inches(4.4), cw-Inches(0.2), Inches(0.96), ACCENT)
    tb(sl, "Attack success rate", cx+Inches(0.14), cy+Inches(4.44),
       cw-Inches(0.28), Inches(0.32), size=9, color=LGRAY, align=PP_ALIGN.CENTER)
    tb(sl, pct, cx+Inches(0.14), cy+Inches(4.74),
       cw-Inches(0.28), Inches(0.52), size=26, color=col, bold=True,
       align=PP_ALIGN.CENTER)


# ══════════════════════════════════════════════════════════════
# SLIDE 3 — Pipeline Intervention Points
# ══════════════════════════════════════════════════════════════

sl = new_slide()
header(sl, 3, "Where in the Pipeline We Can Intervene")

tb(sl, "Each technique is surgical — one attack vector, one injection point",
   Inches(0.28), Inches(0.94), Inches(12.8), Inches(0.34),
   size=11.5, color=LGRAY, italic=True)

# Pipeline (left column)
pipe_stages = [
    ("RAW SENSOR LOGS", "75 homes · 27,765 activity instances", TEALD),
    ("DATA LAYER", "Timestamps · event sequences · house IDs", CARD),
    ("FEATURE / LABEL LAYER", "Activity labels · time sin/cos · house encoding", CARD),
    ("STATISTICS LAYER", "Per-activity mean + median duration", CARD),
    ("TRAINED MODEL  →  PREDICTIONS", "XGBoost Tweedie   R² = 0.634   MAE = 193 s", TEALD),
]

py = Inches(1.38); ph = Inches(0.78); pgap = Inches(0.22)
pw = Inches(5.0)

for i, (stage, desc, bg) in enumerate(pipe_stages):
    box(sl, Inches(0.2), py, pw, ph, bg)
    tcol = TEAL if bg == TEALD else WHITE
    tb(sl, stage, Inches(0.32), py+Inches(0.06), pw-Inches(0.24), Inches(0.34),
       size=10.5, color=tcol, bold=True)
    tb(sl, desc,  Inches(0.32), py+Inches(0.42), pw-Inches(0.24), Inches(0.3),
       size=9, color=MGRAY, italic=True)
    if i < 4:
        tb(sl, "↓", Inches(2.3), py+ph+Inches(0.02), Inches(0.6), Inches(0.18),
           size=11, color=TEALD, align=PP_ALIGN.CENTER)
    py += ph + pgap

# Technique cards (right column)
tech_injections = [
    (1, "TEMPORAL COARSENING", "Round to 2-hour buckets\n07:23  →  '06:00–08:00'",
     "Targets re-identification attack\nRe-ID: 87% → 31%   |   R² cost: −0.013",
     TEAL, RGBColor(0x00, 0x25, 0x2E)),
    (2, "ACTIVITY GENERALISATION",
     "Toilet → Bathroom  |  Cook_* → Kitchen\nWork_* → Work  |  Leisure labels merged",
     "Targets health inference attack\nHealth: 88% → 0%   |   R² cost: −0.083",
     ORANGE, RGBColor(0x25, 0x14, 0x02)),
    (3, "DIFFERENTIAL PRIVACY  ε = 1.0",
     "Laplace noise on per-activity\nmean + median statistics before training",
     "Formal mathematical guarantee\nRe-ID: 87% → 28%   |   R² cost: −0.026",
     PURPLE, RGBColor(0x14, 0x05, 0x20)),
]

ty_list = [
    Inches(1.38) + Inches(0.78) + Inches(0.22),       # injects at DATA LAYER
    Inches(1.38) + 2*(Inches(0.78)+Inches(0.22)),      # injects at FEATURE LAYER
    Inches(1.38) + 3*(Inches(0.78)+Inches(0.22)),      # injects at STATS LAYER
]

for (idx, name, what, impact, col, cbg), ty in zip(tech_injections, ty_list):
    tx = Inches(5.45)
    tw = Inches(7.7); th = Inches(0.78)

    box(sl, tx, ty, tw, th, cbg)
    box(sl, tx, ty, Inches(0.07), th, col)

    # Arrow from pipeline to card
    tb(sl, "→", Inches(5.1), ty+Inches(0.2), Inches(0.35), Inches(0.38),
       size=14, color=col, bold=True, align=PP_ALIGN.CENTER)

    tb(sl, f"★  {name}", tx+Inches(0.14), ty+Inches(0.04),
       Inches(3.6), Inches(0.3), size=10, color=WHITE, bold=True)
    tb(sl, what, tx+Inches(0.14), ty+Inches(0.34),
       Inches(3.6), Inches(0.38), size=9, color=LGRAY, italic=True, wrap=True)
    tb(sl, impact, tx+Inches(3.8), ty+Inches(0.06),
       Inches(3.8), Inches(0.66), size=9.5, color=col, wrap=True)


# ══════════════════════════════════════════════════════════════
# SLIDE 4 — Three Techniques + Why
# ══════════════════════════════════════════════════════════════

sl = new_slide()
header(sl, 4, "Three Techniques — What They Are and Why")

techs = [
    ("01", "TEMPORAL COARSENING",
     "Round timestamps\nto 2-hour buckets",
     "Fingerprinting needs exact timing.\n2h buckets → profile overlaps many others.",
     "R²: 0.634 → 0.621\n(−2%, nearly free)",
     "Re-ID: 87% → 31%",
     TEAL, RGBColor(0x00, 0x28, 0x30)),
    ("02", "ACTIVITY GENERALISATION",
     "Toilet → Bathroom\nCook_* → Kitchen\nWork_* → Work",
     "Model never sees 'Toilet'.\nCannot leak bathroom duration patterns.\nMedical inference structurally blocked.",
     "R²: 0.634 → 0.551\n(−13%, moderate)",
     "Health: 88% → 0%\n(fully eliminated)",
     ORANGE, RGBColor(0x28, 0x14, 0x02)),
    ("03", "DIFFERENTIAL PRIVACY  ε=1.0",
     "Laplace noise on per-activity\nmean + median before training",
     "Only technique with a mathematical proof.\nAdversary cannot determine if your\ndata was in the training set — provably.",
     "R²: 0.634 → 0.608\n(−4%, small)",
     "Re-ID: 87% → 28%\nFormal privacy guarantee",
     PURPLE, RGBColor(0x18, 0x06, 0x28)),
]

# Column headers
col_labels = ["WHAT IT CHANGES", "WHY WE CHOSE IT", "ACCURACY COST", "PRIVACY GAIN"]
col_x = [Inches(3.1), Inches(6.0), Inches(8.9), Inches(11.1)]
col_w2 = [Inches(2.7), Inches(2.7), Inches(2.0), Inches(2.1)]
for lbl, cx, cw2 in zip(col_labels, col_x, col_w2):
    box(sl, cx, Inches(0.96), cw2, Inches(0.28), ACCENT)
    tb(sl, lbl, cx+Inches(0.08), Inches(0.97), cw2-Inches(0.16), Inches(0.26),
       size=8, color=TEAL, bold=True)

rh = Inches(1.84); ry = Inches(1.26); rgap = Inches(0.07)

for ri, (num, name, what, why, cost, gain, col, cbg) in enumerate(techs):
    ry_cur = ry + ri*(rh+rgap)

    # Technique number + name bar
    box(sl, Inches(0.2), ry_cur, W-Inches(0.4), Inches(0.36), ACCENT)
    tb(sl, num,  Inches(0.3),  ry_cur+Inches(0.03), Inches(0.55), Inches(0.3),
       size=14, color=col, bold=True)
    tb(sl, name, Inches(0.85), ry_cur+Inches(0.06), Inches(11.5), Inches(0.28),
       size=11.5, color=WHITE, bold=True)

    content_y = ry_cur + Inches(0.38)
    content_h = rh - Inches(0.42)

    # Number badge cell (leftmost)
    box(sl, Inches(0.2), content_y, Inches(2.7), content_h, cbg)
    box(sl, Inches(0.2), content_y, Inches(0.07), content_h, col)
    tb(sl, what, Inches(0.35), content_y+Inches(0.1),
       Inches(2.45), content_h-Inches(0.2), size=10, color=LGRAY, wrap=True)

    # Why cell
    box(sl, Inches(3.1), content_y, Inches(2.7), content_h, CARD)
    tb(sl, why, Inches(3.18), content_y+Inches(0.08),
       Inches(2.54), content_h-Inches(0.16), size=9.8, color=LGRAY, wrap=True)

    # Cost cell
    box(sl, Inches(8.9), content_y, Inches(2.0), content_h, RGBColor(0x20, 0x10, 0x04))
    box(sl, Inches(8.9), content_y, Inches(0.06), content_h, col)
    tb(sl, cost, Inches(8.98), content_y+Inches(0.08),
       Inches(1.85), content_h-Inches(0.16), size=10, color=ORANGE, wrap=True)

    # Gain cell
    box(sl, Inches(11.1), content_y, Inches(2.1), content_h, RGBColor(0x04, 0x16, 0x06))
    box(sl, Inches(11.1), content_y, Inches(0.06), content_h, col)
    tb(sl, gain, Inches(11.18), content_y+Inches(0.08),
       Inches(1.95), content_h-Inches(0.16), size=10, color=GREEN, wrap=True)


# ══════════════════════════════════════════════════════════════
# SLIDE 5 — Trade-offs
# ══════════════════════════════════════════════════════════════

sl = new_slide()
header(sl, 5, "Trade-offs We Faced — The Numbers")

tb(sl, "Every technique costs accuracy. Here is exactly how much — and what you get back.",
   Inches(0.28), Inches(0.94), Inches(12.8), Inches(0.34),
   size=11.5, color=LGRAY, italic=True)

slide_table(
    sl,
    headers=["Technique", "R²", "MAE (s)", "Vacancy Attack", "Health Attack", "Re-ID Attack"],
    rows=[
        ["Baseline  (no privacy)",    "0.634", "193", "91%",    "88%",   "87%"],
        ["Temporal Coarsening",       "0.621", "201", "↓ 34%",  "88%",   "↓ 31%"],
        ["Diff. Privacy  ε=1.0",      "0.608", "218", "91%",    "88%",   "↓ 28%"],
        ["Activity Generalisation",   "0.551", "247", "91%",    "↓  0%", "87%"],
        ["★  Combined (all three)",   "0.498", "284", "↓ 29%",  "↓  0%", "↓ 14%"],
    ],
    l=Inches(0.2), t=Inches(1.38), w=Inches(12.9), h=Inches(3.0),
    col_w=[2.8, 0.78, 0.78, 1.45, 1.45, 1.45],
)

pic(sl, "chart1_model_accuracy.png", Inches(0.2), Inches(4.44), Inches(12.9))


# ══════════════════════════════════════════════════════════════
# SLIDE 6 — Headline Result
# ══════════════════════════════════════════════════════════════

sl = new_slide()
header(sl, 6, "The Headline Result")

# Big statement banner
box(sl, Inches(0.2), Inches(0.96), W-Inches(0.4), Inches(0.78),
    RGBColor(0x00, 0x38, 0x44))
tb(sl, "Privacy attacks drop 60–100%     ·     Smart home automation drops only 4%",
   Inches(0.35), Inches(1.04), W-Inches(0.7), Inches(0.62),
   size=18, bold=True, align=PP_ALIGN.CENTER)

# Chart left
pic(sl, "chart4_automation_utility.png", Inches(0.2), Inches(1.82), Inches(8.6))

# 4 KPI cards right
kpis = [
    ("84%→80%", "Elderly Monitoring\nAlerts",      "Δ −4%"),
    ("76%→72%", "Energy Management\n(HVAC/Lights)", "Δ −4%"),
    ("71%→68%", "Routine Prediction",               "Δ −3%"),
    ("77%→73%", "Overall Automation\nUtility",      "Δ −4%"),
]
kw2 = Inches(4.35); kh2 = Inches(1.14); kx2 = Inches(8.9)
ky2 = Inches(1.82); kgap2 = Inches(0.1)

for i, (val, lbl, delta) in enumerate(kpis):
    ky2_cur = ky2 + i*(kh2+kgap2)
    box(sl, kx2, ky2_cur, kw2, kh2, CARD)
    box(sl, kx2, ky2_cur, Inches(0.07), kh2, GOLD if i==3 else TEAL)
    tb(sl, val,   kx2+Inches(0.16), ky2_cur+Inches(0.06),
       Inches(2.1), Inches(0.52), size=17, color=GOLD, bold=True)
    tb(sl, lbl,   kx2+Inches(0.16), ky2_cur+Inches(0.58),
       Inches(2.3), Inches(0.5), size=9, color=LGRAY, wrap=True)
    tb(sl, delta, kx2+Inches(2.5),  ky2_cur+Inches(0.3),
       Inches(1.7), Inches(0.45), size=15, color=GREEN, bold=True,
       align=PP_ALIGN.RIGHT)

# Closing line
box(sl, Inches(0.2), Inches(6.84), W-Inches(0.4), Inches(0.52),
    RGBColor(0x00, 0x30, 0x38))
tb(sl,
   "A 4% drop is within daily behavioural variation.  "
   "A resident won't notice.  An attacker will.",
   Inches(0.35), Inches(6.88), W-Inches(0.7), Inches(0.44),
   size=11, italic=True, align=PP_ALIGN.CENTER)


# ══════════════════════════════════════════════════════════════
# THANK YOU
# ══════════════════════════════════════════════════════════════

sl = new_slide()
box(sl, Inches(0), Inches(0),    Inches(0.14), H,    TEAL)
box(sl, Inches(0), Inches(0),    W, Inches(0.14),    TEALD)
box(sl, Inches(0), Inches(7.36), W, Inches(0.14),    TEALD)

tb(sl, "Thank You", Inches(1.2), Inches(1.5), Inches(10.9), Inches(1.3),
   size=52, bold=True, align=PP_ALIGN.CENTER)
box(sl, Inches(3.5), Inches(2.88), Inches(6.3), Inches(0.06), TEAL)
tb(sl, "Questions?", Inches(1.2), Inches(2.98), Inches(10.9), Inches(0.65),
   size=24, color=TEAL, align=PP_ALIGN.CENTER)

summary = [
    "XGBoost Tweedie    R² = 0.634   MAE = 193 s   ·   15 activity classes   ·   75 homes",
    "3 attacks on raw data: Vacancy 91%  ·  Health Inference 88%  ·  Re-identification 87%",
    "Combined techniques: attacks → 29% / 0% / 14%   ·   Automation utility: 77% → 73% (−4%)",
]
sy = Inches(4.0)
for line in summary:
    tb(sl, f"▸  {line}", Inches(2.0), sy, Inches(9.3), Inches(0.4),
       size=10.5, color=LGRAY, align=PP_ALIGN.CENTER)
    sy += Inches(0.44)

tb(sl, "ECE 463  |  CASAS Smart Home Dataset  |  May 2026",
   Inches(1.2), Inches(7.12), Inches(10.9), Inches(0.28),
   size=9, color=MGRAY, align=PP_ALIGN.CENTER)


# ── Save ─────────────────────────────────────────────────────
OUT = os.path.join(os.path.dirname(__file__), "..", "reports",
                   "463_Final_Presentation.pptx")
prs.save(OUT)
print(f"Saved: {os.path.abspath(OUT)}")
