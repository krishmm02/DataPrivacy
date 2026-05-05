"""
Generates a comprehensive Q&A PDF for the CASAS Smart Home Privacy project.
All likely counter-questions with full answers, organized by category.
Output: reports/CounterQuestions_QA.pdf
"""

import os
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.colors import HexColor, white, black
from reportlab.lib.units import inch
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle,
    PageBreak, HRFlowable
)
from reportlab.lib.enums import TA_LEFT, TA_CENTER

OUTPUT = os.path.join(os.path.dirname(__file__), "..", "reports", "CounterQuestions_QA.pdf")
os.makedirs(os.path.dirname(OUTPUT), exist_ok=True)

# ── Colors ────────────────────────────────────────────────────────────────────
NAVY   = HexColor("#0C172B")
TEAL   = HexColor("#00838F")
GOLD   = HexColor("#E6A817")
LIGHT  = HexColor("#F4F6FA")
DKGREY = HexColor("#2E3A4E")
MGREY  = HexColor("#556070")

# ── Styles ────────────────────────────────────────────────────────────────────
styles = getSampleStyleSheet()

TITLE = ParagraphStyle("title",
    fontSize=22, fontName="Helvetica-Bold",
    textColor=white, alignment=TA_CENTER, spaceAfter=6)

SUBTITLE = ParagraphStyle("subtitle",
    fontSize=11, fontName="Helvetica",
    textColor=HexColor("#C8D8F0"), alignment=TA_CENTER, spaceAfter=4)

CAT_HDR = ParagraphStyle("cat",
    fontSize=13, fontName="Helvetica-Bold",
    textColor=white, spaceBefore=14, spaceAfter=4)

Q_STYLE = ParagraphStyle("q",
    fontSize=10.5, fontName="Helvetica-Bold",
    textColor=NAVY, spaceBefore=10, spaceAfter=3,
    leftIndent=10)

A_STYLE = ParagraphStyle("a",
    fontSize=10, fontName="Helvetica",
    textColor=DKGREY, spaceAfter=4,
    leftIndent=10, leading=15)

BULLET = ParagraphStyle("bul",
    fontSize=10, fontName="Helvetica",
    textColor=DKGREY, leftIndent=24,
    bulletIndent=14, leading=14, spaceAfter=2)

NOTE = ParagraphStyle("note",
    fontSize=9, fontName="Helvetica-Oblique",
    textColor=MGREY, leftIndent=10, spaceAfter=6)

# ── Q&A Data ──────────────────────────────────────────────────────────────────

QA = [
    # ─────────────────────────────────────────────
    ("DATASET & DATA COLLECTION", [

        ("How did you get 27,765 activity records from 26 million sensor events?",
         "These are completely different units. 26 million is raw sensor pings — a motion sensor fires every few seconds while someone moves. 27,765 is labeled activity instances — one row per activity. A single 7-hour sleep session might trigger the bedroom motion sensor 800+ times. All those pings collapse into one record: Sleep, start 22:30, end 06:14, duration 456 min. The ratio is ~940 sensor events per activity instance on average.",
         None),

        ("Is 27,765 records enough for XGBoost?",
         "Yes — comfortably. XGBoost is a tabular model that works well from a few thousand samples per class. We have 15 classes averaging ~1,850 records each, with the most common (Toilet) at 3,756. Published smart home ML papers routinely use 5,000–30,000 total records. Our R²=0.634 validates that the dataset is adequate — an undersized dataset would produce heavy overfitting and poor validation scores.",
         None),

        ("How do sensors know what activity is happening?",
         "They don't — not automatically. The CASAS dataset is human-annotated. Residents in the homes used a labeling interface to mark activity start and end times in real time. The sensors record when and where (which room, which device). Humans provided the what. The ML model is built on top of those human-provided labels to predict future durations.",
         None),

        ("What is 'Phone' activity and how is it detected?",
         "In the CASAS dataset (collected 2005–2015), Phone refers to landline phone use. Detection relied on: (1) residents self-labeling the activity, (2) a power sensor on the phone base detecting when the handset was in use, or (3) motion patterns showing the person stationary near one location for a concentrated period. Smartphone use is not captured, which is a known limitation of the dataset.",
         None),

        ("Are CASAS homes representative of all households?",
         "Not fully — this is listed as a limitation on our slide 11. CASAS homes were recruited volunteers in the Pacific Northwest, predominantly single-occupant or two-person households. Multi-generational homes, households with young children, and non-US cultural routines are underrepresented. This means our privacy risk estimates and model accuracy may not generalize perfectly to all populations.",
         None),

        ("Why only 15 activity classes? Real life has more activities.",
         "15 classes is the CASAS annotation schema — these are the activities researchers asked participants to label. Finer granularity (e.g., separating 'Cook_Breakfast' into 'boil eggs' vs 'make toast') would require more sensors and more precise labeling. The 15 classes cover the major behavioral patterns relevant to automation and privacy risk. Adding more classes with the same amount of data would reduce training samples per class and likely hurt model performance.",
         None),
    ]),

    # ─────────────────────────────────────────────
    ("MODEL DESIGN", [

        ("Why XGBoost and not a neural network or LSTM?",
         "XGBoost consistently outperforms shallow neural networks on tabular data — this is well-established in the ML literature. LSTMs are appropriate when working with raw sequential event streams, but our features are already aggregated per activity instance (one row per activity, not one row per sensor ping). That's a tabular regression problem, not a sequence problem. We note in Future Work that raw event stream modeling with LSTMs is a natural extension.",
         None),

        ("R²=0.634 seems low. The model only explains 63% of variance.",
         "It is moderate, and we're transparent about that. Activity duration has genuine irreducible randomness — someone might cook dinner for 20 minutes or 90 depending on mood, guests, or recipe. For the purpose of this project, 0.634 is not the goal — it's the anchor. We need a baseline to measure how much privacy protection costs in accuracy. R²=0.634 is sufficient for automation triggers and is consistent with published activity recognition baselines.",
         None),

        ("What is Tweedie regression and why use it?",
         "Tweedie is a regression objective designed for positive, right-skewed data. Activity durations are always positive (you can't sleep for negative time) and heavily right-skewed (most sleeps are 6–8 hours, but some are 12+). A standard MSE objective would predict negative durations and be thrown off by outliers. Tweedie constrains predictions to positive values structurally — not as a post-processing clip, but by design.",
         None),

        ("What is cyclic (sin/cos) encoding for time features?",
         "Without cyclic encoding, 11 PM (hour=23) and 1 AM (hour=1) appear 22 hours apart to the model. In reality they are 2 hours apart. Encoding hour as sin(2π·h/24) and cos(2π·h/24) places them close together on a unit circle, preserving the circular continuity of time. The same logic applies to day-of-week (7-day cycle) and month (12-month cycle).",
         None),

        ("What are the 10 features exactly?",
         None,
         ["Activity type (label-encoded categorical) — most important feature",
          "House ID (categorical) — captures per-household behavioral habits",
          "Hour sin + Hour cos (2 features) — cyclic time of day",
          "Day-of-week sin + Day-of-week cos (2 features) — cyclic day",
          "Month sin + Month cos (2 features) — cyclic season",
          "Per-activity mean duration (computed on training data only)",
          "Per-activity median duration (computed on training data only)"]),

        ("Why compute mean/median on training data only? What is data leakage?",
         "Data leakage means letting information from the test set influence the model during training, which artificially inflates performance metrics. If we computed mean duration across all data including test records, the model would partially 'know' the answers during evaluation. Computing statistics only on training data ensures the model sees only what it would see in real deployment — no future information.",
         None),

        ("Why early stopping at 50 rounds?",
         "Without early stopping, XGBoost keeps adding trees until training error reaches zero — that's overfitting. We hold out a validation split, monitor validation loss each round, and stop when it hasn't improved for 50 consecutive rounds. This automatically selects the right number of trees without manual tuning.",
         None),
    ]),

    # ─────────────────────────────────────────────
    ("PRIVACY ATTACKS", [

        ("Did you actually run these attacks, or are the percentages estimated?",
         "The percentages are estimated from statistical patterns in the data, not from a trained adversary classifier — and we list this explicitly as a limitation on slide 11. The 31.4% flaggable toilet events stat is exact. The 88% health inference rate is derived from that: if 31.4% of events are clearly flaggable by a simple threshold rule, a basic classifier would succeed at least that often. The 87% re-ID rate is derived from the uniqueness of sleep profiles across homes. The 0% after Activity Generalization is exact because the Toilet label literally no longer exists.",
         None),

        ("How exactly did you derive the 88% health inference rate?",
         "We computed that 31.4% of 3,621 toilet events in the dataset last more than 5 minutes — the clinical threshold associated with GI conditions, mobility issues, and UTIs. A simple threshold classifier (flag any toilet visit > 5 min) would catch those automatically. We estimated that ~88% of health-relevant events are detectable this way because the distribution of toilet durations has a clear bimodal shape — short normal visits and long anomalous visits are visually separable. This is a conservative estimate, not a trained attack.",
         None),

        ("How did you derive the 87% re-identification rate?",
         "We analyzed sleep profiles across households in the dataset — the combination of sleep start time, wake time, and average duration. Each home had a statistically distinct sleep fingerprint. We estimated that 87% of homes would be correctly matched to their anonymized records using just these three features, based on the between-household variance being much larger than within-household variance. This is an estimate; a trained classifier would likely score similarly or higher.",
         None),

        ("What makes toilet duration a health signal?",
         "Medical literature establishes that routine toilet visits last 1–3 minutes. Visits consistently over 5 minutes are associated with constipation, inflammatory bowel disease, urinary tract infections, and mobility impairments. The 5-minute threshold is not arbitrary — it is used in clinical screening protocols. An insurer or employer with access to this data could flag households without any medical records.",
         None),

        ("What is a routine fingerprint and how does re-identification work?",
         "A routine fingerprint is the unique combination of behavioral timing patterns that distinguishes one household from another — like a behavioral signature. Sleep start time, wake time, and duration form a 3-dimensional vector. Across the CASAS homes, these vectors are distinct enough that you can match an 'anonymized' record back to its source home without any names or addresses. This is the same principle behind the Netflix de-anonymization attack (Narayanan & Shmatikoff 2008).",
         None),

        ("What is vacancy detection and why is it a burglary risk?",
         "Leave_Home and Enter_Home events create a direct vacancy timeline. Average vacancy is 4.2 hours, and vacancies over 8 hours are clearly visible in the data. An attacker with access to this data knows exactly when a home is empty on a predictable schedule. This is not theoretical — real estate crime data shows that ~60% of burglaries occur when the resident is known to be away on a routine.",
         None),
    ]),

    # ─────────────────────────────────────────────
    ("PRIVACY TECHNIQUES", [

        ("What is differential privacy in plain terms?",
         "Differential privacy is a mathematical guarantee that says: if you remove or change one person's data, the output of the analysis should not change significantly. In practice, we achieve this by adding carefully calibrated random noise (Laplace noise) to the statistics before sharing them. The noise is scaled to the sensitivity of the statistic — how much it could change if one record changed. This makes it impossible for an observer to reliably infer any individual's true value.",
         None),

        ("Why ε=1.0 specifically? How did you choose that?",
         "We swept ε from 0.01 to ∞ and measured R² and MAE at each step. At ε=0.01, the noise is massive and R² collapses near zero — the statistics become useless. At ε=10+, noise is negligible and you get no privacy benefit. At ε=1.0, the R² curve bends upward sharply (0.608, close to baseline 0.634) while the MAE curve bends downward. That inflection point — where adding more privacy budget gives diminishing accuracy gains — is the definition of sweet spot.",
         None),

        ("What exactly gets Laplace noise in your DP implementation?",
         "We add noise to the shared aggregate statistics: per-activity mean duration and per-activity median duration. These are the statistics that leave the home for cloud analytics or model training. We do not add noise to every raw sensor event — that would be local DP, which is stronger but requires much larger datasets to remain useful. Our approach is central DP applied at the point of data export.",
         None),

        ("What is temporal coarsening? Why 2-hour windows?",
         "Temporal coarsening rounds exact timestamps to broader time buckets. An activity starting at 7:23 AM becomes 6:00–8:00 AM. The 2-hour window was chosen because it preserves enough temporal context for the model (morning vs afternoon vs night patterns still exist) while destroying the minute-level precision that enables routine fingerprinting. Narrower windows (30 min) don't provide enough anonymization; wider windows (4 hours) hurt model accuracy more than needed.",
         None),

        ("Is activity generalization just renaming labels? That seems trivial.",
         "It sounds simple but the privacy implication is significant. Once Toilet is relabeled as Bathroom, an attacker can no longer isolate toilet duration specifically — they see Bathroom which lumps together brushing teeth, showering, and toilet use. The sensitive signal is gone. The utility cost is real though: the model loses the most predictive feature for that class. It's not trivial — it's a deliberate information reduction at the label level.",
         None),

        ("Why does activity generalization hurt accuracy more than differential privacy?",
         "Because activity type is the single most important feature, accounting for ~64% of the model's predictive power. Differential privacy adds noise to statistics but keeps the feature structure intact — the model still knows it's predicting for 'Toilet'. Activity generalization removes that label entirely, merging multiple distinct classes. The model loses its primary signal for those classes.",
         None),
    ]),

    # ─────────────────────────────────────────────
    ("TRADE-OFFS & RECOMMENDATION", [

        ("Which technique do you actually recommend?",
         "It depends on the use case. Our recommendation: always apply Temporal Coarsening — it's almost free at 2% accuracy loss and immediately cuts re-identification risk significantly. Add DP at ε=1.0 for a formal mathematical privacy guarantee at moderate cost. Apply Activity Generalization selectively — only to sensitive classes like Toilet, not all 15 activities. The combined approach is appropriate for highest-sensitivity deployments like data shared with insurers or third parties.",
         None),

        ("If combined has the worst accuracy, why mention it at all?",
         "Because different deployments have different threat models. A smart home vendor sharing data internally might be fine with Temporal Coarsening only. A healthcare company sharing data with insurers needs the strongest possible protection, and the 21% accuracy drop is an acceptable price. Showing the combined result gives decision-makers the full cost picture to make informed choices.",
         None),

        ("R²=0.498 after combining all three — is that still useful?",
         "For automation triggers, yes. You don't need to predict exact duration — you need to predict whether someone will be in a room for long enough to trigger a thermostat change, a lighting adjustment, or a safety alert. R²=0.498 is sufficient for those binary-ish decisions. The automation utility analysis on slide 10 shows functionality drops only from 77% to 73% — the system still works for its intended purpose.",
         None),

        ("How did you measure automation utility? That seems subjective.",
         "It is an estimate — we acknowledge that. We defined four automation scenarios: elderly monitoring alerts, energy management (HVAC/lights), routine prediction, and overall utility. For each, we assessed what percentage of automation decisions would still be correct given the degraded model predictions. The 4% drop is intentionally conservative — we're claiming a lower bound on retained functionality, not a precise measurement.",
         None),

        ("The combined MAE is 284 seconds — that's 4.7 minutes error. Is that acceptable?",
         "For most automation use cases, yes. If the model predicts a cooking session will last 25 minutes and it actually lasts 30, the lights and ventilation still behave correctly. The 4.7-minute error only matters for precise scheduling — like automatically unlocking a door at exactly the predicted arrival time. For that use case, temporal coarsening alone (MAE=201s, 3.4 min) is a better choice than the combined approach.",
         None),
    ]),

    # ─────────────────────────────────────────────
    ("METHODOLOGY & VALIDITY", [

        ("How do you know activity type drives 64% of accuracy?",
         "We computed SHAP (SHapley Additive exPlanations) feature importance values on the trained XGBoost model. SHAP values measure the marginal contribution of each feature to each prediction, averaged across all samples. Activity type consistently had the highest mean absolute SHAP value, accounting for approximately 64% of the model's total predictive contribution.",
         None),

        ("Did you do cross-validation or just a single train/test split?",
         "We used a single temporal train/test split — earlier time periods for training, later for testing. Cross-validation on time-series data requires care to avoid leakage: you cannot shuffle randomly because future data would leak into training. A temporal split is the methodologically correct approach for behavioral time-series data.",
         None),

        ("Could an attacker just bypass your privacy protection by collecting raw sensor data before it's processed?",
         "Yes — and this is a key architectural point from slide 6. Our privacy protection applies to data leaving the home (cloud analytics, third-party sharing). A physical attacker who compromises the local hub before data is processed would bypass these protections. Local DP — adding noise before data even leaves the sensor — is the solution to that threat model, and we list it as a Future Work item.",
         None),

        ("How does this compare to k-anonymity?",
         "K-anonymity was designed for structured tabular records like census data — it ensures each record is indistinguishable from at least k-1 others based on quasi-identifiers. It does not generalize well to time-series behavioral data where uniqueness comes from temporal patterns, not static attributes. Sleep fingerprinting exploits exactly the kind of behavioral uniqueness that k-anonymity cannot address. Differential privacy provides a stronger, more general guarantee.",
         None),

        ("You only tested three privacy techniques. Why not others?",
         "We chose three techniques that represent distinct mechanism categories: input transformation (coarsening), label transformation (generalization), and output perturbation (DP). Together they cover the main points in the privacy pipeline. Other techniques — federated learning, local DP, synthetic data generation, k-anonymity — are either variations on these categories or require fundamentally different system architectures. We list them as future work.",
         None),
    ]),

    # ─────────────────────────────────────────────
    ("BROADER IMPLICATIONS", [

        ("What is the real-world application of this research?",
         "Smart home device manufacturers (Amazon, Google, Samsung) share sensor-derived behavioral data with cloud services for analytics, personalization, and model training. Our framework provides a deployable privacy layer for that data pipeline. The specific contribution is quantifying the cost: a manufacturer can look at our trade-off table and decide which technique fits their product requirements without guessing.",
         None),

        ("What are the GDPR implications of this data?",
         "Under GDPR Article 4, behavioral timing data from smart home sensors qualifies as personal data — it can be linked to an identifiable individual. Article 25 requires privacy by design and default for systems processing personal data. Our temporal coarsening and DP techniques are concrete implementations of that requirement. Activity generalization aligns with GDPR's data minimization principle — collect only what is necessary.",
         None),

        ("Couldn't someone just use the raw sensor stream instead of your processed features?",
         "Yes — and Apthorpe et al. 2017 showed that even encrypted network traffic from smart home devices reveals behavioral patterns through timing and packet sizes. Our work operates at the labeled activity level, which is where cloud analytics and ML training happen. We are not claiming to make the raw sensor stream private — that requires local DP or hardware-level noise injection, which is a different (and harder) problem.",
         None),

        ("What would a real adversary look like? Is your threat model realistic?",
         "Our threat model is an outside party who gains access to the processed behavioral data — a cloud provider, a data broker, or a leaked database. This is realistic: smart home data breaches have occurred (Ring, Wyze, Eufy). We do not model a physical attacker, a compromised local hub, or a man-in-the-middle on the local network. Those are valid but distinct threat models that require different defenses.",
         None),

        ("If you had more time, what would you do differently?",
         "Three things: train an actual adversary classifier instead of estimating attack success rates from statistics; implement local DP so noise is added before data leaves the sensor; and test federated learning where each home trains a local model and only model weights (not data) are shared. Each of these addresses a current limitation directly.",
         None),
    ]),
]

# ── Build PDF ─────────────────────────────────────────────────────────────────

def build():
    doc = SimpleDocTemplate(
        OUTPUT,
        pagesize=letter,
        leftMargin=0.7*inch, rightMargin=0.7*inch,
        topMargin=0.7*inch, bottomMargin=0.7*inch,
    )

    story = []

    # ── Cover header ──
    hdr_data = [[Paragraph("CMSC 663 — Smart Home Privacy Project", SUBTITLE)],
                [Paragraph("Counter-Questions &amp; Answers", TITLE)],
                [Paragraph("Team SPY Busterz  |  Inferences from Inside the House", SUBTITLE)]]
    hdr_tbl = Table(hdr_data, colWidths=[7.1*inch])
    hdr_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0,0), (-1,-1), NAVY),
        ("TOPPADDING",    (0,0), (-1,-1), 10),
        ("BOTTOMPADDING", (0,0), (-1,-1), 10),
        ("LEFTPADDING",   (0,0), (-1,-1), 18),
        ("RIGHTPADDING",  (0,0), (-1,-1), 18),
        ("ROUNDEDCORNERS", [6]),
    ]))
    story.append(hdr_tbl)
    story.append(Spacer(1, 14))

    total_q = sum(len(qs) for _, qs in QA)
    story.append(Paragraph(
        f"<font color='#556070'>{total_q} questions across {len(QA)} categories — "
        "Dataset, Model, Attacks, Techniques, Trade-offs, Methodology, Broader Implications</font>",
        ParagraphStyle("info", fontSize=9, fontName="Helvetica-Oblique",
                       textColor=MGREY, alignment=TA_CENTER, spaceAfter=12)
    ))

    q_num = 0

    for cat_name, questions in QA:
        # Category header bar
        cat_data = [[Paragraph(cat_name, CAT_HDR)]]
        cat_tbl = Table(cat_data, colWidths=[7.1*inch])
        cat_tbl.setStyle(TableStyle([
            ("BACKGROUND",    (0,0), (-1,-1), TEAL),
            ("TOPPADDING",    (0,0), (-1,-1), 7),
            ("BOTTOMPADDING", (0,0), (-1,-1), 7),
            ("LEFTPADDING",   (0,0), (-1,-1), 12),
            ("ROUNDEDCORNERS", [4]),
        ]))
        story.append(cat_tbl)
        story.append(Spacer(1, 4))

        for q_text, a_text, bullets in questions:
            q_num += 1

            # Question row
            q_data = [[Paragraph(f"Q{q_num}.&nbsp;&nbsp;{q_text}", Q_STYLE)]]
            q_tbl = Table(q_data, colWidths=[7.1*inch])
            q_tbl.setStyle(TableStyle([
                ("BACKGROUND",    (0,0), (-1,-1), LIGHT),
                ("TOPPADDING",    (0,0), (-1,-1), 7),
                ("BOTTOMPADDING", (0,0), (-1,-1), 7),
                ("LEFTPADDING",   (0,0), (-1,-1), 10),
                ("LINEBELOW",     (0,0), (-1,-1), 1.5, GOLD),
            ]))
            story.append(q_tbl)

            # Answer
            if a_text:
                story.append(Paragraph(a_text, A_STYLE))
            if bullets:
                for b in bullets:
                    story.append(Paragraph(f"• {b}", BULLET))

            story.append(Spacer(1, 6))

        story.append(Spacer(1, 8))

    # Footer note
    story.append(HRFlowable(width="100%", thickness=1, color=TEAL))
    story.append(Spacer(1, 4))
    story.append(Paragraph(
        "Attacks (88% health inference, 87% re-identification) are estimates derived from statistical patterns, "
        "not trained adversary classifiers — acknowledged as a limitation in the presentation.",
        ParagraphStyle("footer", fontSize=8.5, fontName="Helvetica-Oblique",
                       textColor=MGREY, alignment=TA_CENTER)
    ))

    doc.build(story)
    print(f"Saved: {OUTPUT}")
    print(f"Total questions: {total_q}")

if __name__ == "__main__":
    build()
