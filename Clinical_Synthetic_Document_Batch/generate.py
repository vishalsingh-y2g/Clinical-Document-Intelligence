#!/usr/bin/env python3
"""
Generates a small batch of SYNTHETIC clinical documents (PDFs) for the
Clinical Document Intelligence Hub POC. Nothing here is real patient data --
names, MRNs, dates, and clinical details are all fabricated for testing.
"""

import os
from reportlab.lib.pagesizes import letter
from reportlab.lib.units import inch
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak, HRFlowable
)
from reportlab.lib.enums import TA_CENTER, TA_LEFT

OUT_DIR = os.path.join(os.path.dirname(__file__), "pdfs")
os.makedirs(OUT_DIR, exist_ok=True)

styles = getSampleStyleSheet()

banner_style = ParagraphStyle(
    "Banner", parent=styles["Normal"], textColor=colors.HexColor("#B00020"),
    fontSize=8, alignment=TA_CENTER, spaceAfter=10, fontName="Helvetica-Bold"
)
title_style = ParagraphStyle(
    "DocTitle", parent=styles["Title"], fontSize=16, spaceAfter=4, alignment=TA_LEFT
)
sub_style = ParagraphStyle(
    "SubTitle", parent=styles["Normal"], fontSize=10, textColor=colors.grey, spaceAfter=12
)
section_style = ParagraphStyle(
    "Section", parent=styles["Heading2"], fontSize=12, spaceBefore=12, spaceAfter=6,
    textColor=colors.HexColor("#1A365D")
)
label_style = ParagraphStyle(
    "Label", parent=styles["Normal"], fontSize=9, textColor=colors.grey
)
body_style = ParagraphStyle(
    "Body", parent=styles["Normal"], fontSize=10, leading=14
)
field_missing_style = ParagraphStyle(
    "Missing", parent=styles["Normal"], fontSize=10, textColor=colors.HexColor("#B00020"),
    fontName="Helvetica-Oblique"
)

SYNTH_BANNER = (
    "⚠ SYNTHETIC DATA — AI-GENERATED FOR PROTOTYPE / TESTING PURPOSES ONLY — "
    "NOT A REAL PATIENT, NOT REAL PHI"
)


def banner():
    return [Paragraph(SYNTH_BANNER, banner_style)]


def header(doc_title, subtitle):
    return [
        Paragraph(doc_title, title_style),
        Paragraph(subtitle, sub_style),
        HRFlowable(width="100%", thickness=1, color=colors.HexColor("#1A365D")),
        Spacer(1, 10),
    ]


def kv_table(rows, col_widths=None, missing_rows=None):
    """rows: list of (label, value) tuples. missing_rows: set of indices where value is blank/missing."""
    missing_rows = missing_rows or set()
    data = []
    for i, (k, v) in enumerate(rows):
        label = Paragraph(f"<b>{k}</b>", label_style)
        if i in missing_rows:
            val = Paragraph("[ not provided ]", field_missing_style)
        else:
            val = Paragraph(str(v), body_style)
        data.append([label, val])
    t = Table(data, colWidths=col_widths or [1.8 * inch, 4.4 * inch])
    t.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("LINEBELOW", (0, 0), (-1, -1), 0.4, colors.HexColor("#E2E8F0")),
    ]))
    return t


def lab_table(rows):
    """rows: list of [Test, Result, Reference Range, Flag] with header row included."""
    t = Table(rows, colWidths=[2.1 * inch, 1.3 * inch, 1.9 * inch, 0.9 * inch])
    style = [
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1A365D")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E0")),
    ]
    for i, row in enumerate(rows[1:], start=1):
        flag = row[3]
        if flag == "HIGH" or flag == "LOW":
            style.append(("TEXTCOLOR", (3, i), (3, i), colors.HexColor("#B00020")))
            style.append(("FONTNAME", (3, i), (3, i), "Helvetica-Bold"))
        elif flag == "NORMAL":
            style.append(("TEXTCOLOR", (3, i), (3, i), colors.HexColor("#2F855A")))
    t.setStyle(TableStyle(style))
    return t


def build_doc(filename, flowables):
    doc = SimpleDocTemplate(
        os.path.join(OUT_DIR, filename), pagesize=letter,
        topMargin=0.6 * inch, bottomMargin=0.6 * inch,
        leftMargin=0.7 * inch, rightMargin=0.7 * inch,
    )
    doc.build(flowables)
    print("Wrote", filename)


# ============================================================
# PATIENT A -- Margaret Ellen Whitfield  (ER / cardiac case, several abnormal + missing-field edge cases)
# ============================================================
PA = dict(name="Margaret Ellen Whitfield", dob="03/14/1958", mrn="SYN-100482",
          sex="Female", facility="Riverbend Community Medical Center")

# --- A1. Intake Form (with deliberately missing fields) ---
flow = []
flow += banner()
flow += header("Patient Intake Form", f"{PA['facility']} — Emergency Department")
flow.append(kv_table([
    ("Patient Name", PA["name"]),
    ("Date of Birth", PA["dob"]),
    ("MRN", PA["mrn"]),
    ("Sex", PA["sex"]),
    ("Date/Time of Intake", "07/22/2026 14:12"),
    ("Chief Complaint", "Crushing substernal chest pain radiating to left arm, onset ~45 minutes ago; "
                        "associated shortness of breath and diaphoresis."),
    ("Allergies", "NKDA (no known drug allergies)"),
    ("Current Medications", "Lisinopril 10mg daily, Atorvastatin 20mg daily"),
    ("Insurance Provider / ID", ""),
    ("Emergency Contact Name", "Robert Whitfield (spouse)"),
    ("Emergency Contact Phone", ""),
    ("Smoking Status", "Former smoker, quit 2015 (30 pack-year history)"),
    ("Triage Acuity (ESI)", "Level 2 — Emergent"),
], missing_rows={8, 10}))
flow.append(Spacer(1, 14))
flow.append(Paragraph(
    "<i>Intake notes: Patient self-presented via private vehicle accompanied by spouse. "
    "Insurance card not on person at time of intake -- to be collected on admission. "
    "Emergency contact phone number illegible on paper form, to be confirmed with patient.</i>",
    body_style
))
build_doc("A1_intake_form.pdf", flow)

# --- A2. Physician Note (SOAP, cardiology consult) ---
flow = []
flow += banner()
flow += header("Physician Progress Note", f"{PA['facility']} — Cardiology Consult")
flow.append(kv_table([
    ("Patient Name", PA["name"]),
    ("MRN", PA["mrn"]),
    ("Date/Time", "07/22/2026 15:40"),
    ("Author", "Dr. Anika Fernandes, MD — Cardiology"),
]))
flow.append(Paragraph("Subjective", section_style))
flow.append(Paragraph(
    "58-year-old female with history of hypertension and hyperlipidemia presenting with acute-onset "
    "substernal chest pressure radiating to the left arm, associated with diaphoresis and dyspnea. "
    "Pain rated 8/10, unrelieved by rest. No prior history of MI. Denies fever, cough, or recent travel.",
    body_style
))
flow.append(Paragraph("Objective", section_style))
flow.append(kv_table([
    ("Vitals", "BP 158/94, HR 104, RR 22, SpO2 95% RA, Temp 98.6°F"),
    ("EKG", "ST depression in leads V3-V6, no acute ST elevation"),
    ("Troponin I (initial)", "2.8 ng/mL (HIGH — see lab report)"),
    ("Cardiac Exam", "Regular rate, no murmurs/rubs/gallops. Mild bibasilar crackles."),
]))
flow.append(Paragraph("Assessment", section_style))
flow.append(Paragraph(
    "Non-ST elevation myocardial infarction (NSTEMI), TIMI risk score 4 (intermediate-high risk). "
    "Differential includes unstable angina, though elevated troponin favors NSTEMI.",
    body_style
))
flow.append(Paragraph("Plan", section_style))
flow.append(Paragraph(
    "1. Admit to telemetry / cardiac care unit.<br/>"
    "2. Start dual antiplatelet therapy (aspirin 325mg + ticagrelor loading dose).<br/>"
    "3. Initiate heparin drip per ACS protocol.<br/>"
    "4. Cardiac catheterization within 24 hours.<br/>"
    "5. Serial troponins q6h, repeat EKG.<br/>"
    "6. Cardiology and dietitian consults.",
    body_style
))
build_doc("A2_physician_note.pdf", flow)

# --- A3. Lab Report (several abnormal flagged values) ---
flow = []
flow += banner()
flow += header("Laboratory Report", f"{PA['facility']} — Clinical Laboratory")
flow.append(kv_table([
    ("Patient Name", PA["name"]),
    ("MRN", PA["mrn"]),
    ("Collected", "07/22/2026 14:30"),
    ("Ordering Provider", "Dr. Anika Fernandes, MD"),
]))
flow.append(Paragraph("Cardiac Panel", section_style))
flow.append(lab_table([
    ["Test", "Result", "Reference Range", "Flag"],
    ["Troponin I", "2.8 ng/mL", "0.00 - 0.04 ng/mL", "HIGH"],
    ["CK-MB", "18.4 ng/mL", "0.0 - 4.3 ng/mL", "HIGH"],
    ["BNP", "310 pg/mL", "< 100 pg/mL", "HIGH"],
]))
flow.append(Spacer(1, 10))
flow.append(Paragraph("Basic Metabolic Panel", section_style))
flow.append(lab_table([
    ["Test", "Result", "Reference Range", "Flag"],
    ["Glucose", "210 mg/dL", "70 - 99 mg/dL", "HIGH"],
    ["Sodium", "138 mmol/L", "136 - 145 mmol/L", "NORMAL"],
    ["Potassium", "4.1 mmol/L", "3.5 - 5.1 mmol/L", "NORMAL"],
    ["Creatinine", "1.3 mg/dL", "0.6 - 1.2 mg/dL", "HIGH"],
]))
flow.append(Spacer(1, 10))
flow.append(Paragraph("Complete Blood Count", section_style))
flow.append(lab_table([
    ["Test", "Result", "Reference Range", "Flag"],
    ["Hemoglobin", "10.2 g/dL", "12.0 - 15.5 g/dL", "LOW"],
    ["WBC", "11.8 K/uL", "4.5 - 11.0 K/uL", "HIGH"],
    ["Platelets", "245 K/uL", "150 - 400 K/uL", "NORMAL"],
]))
flow.append(Spacer(1, 10))
flow.append(Paragraph("Lipid Panel (fasting, from prior visit 06/02/2026)", section_style))
flow.append(lab_table([
    ["Test", "Result", "Reference Range", "Flag"],
    ["LDL Cholesterol", "165 mg/dL", "< 100 mg/dL", "HIGH"],
    ["HDL Cholesterol", "42 mg/dL", "> 40 mg/dL", "NORMAL"],
    ["Triglycerides", "190 mg/dL", "< 150 mg/dL", "HIGH"],
]))
build_doc("A3_lab_report.pdf", flow)

# --- A4. Discharge Summary (multi-page) ---
flow = []
flow += banner()
flow += header("Discharge Summary", f"{PA['facility']} — Cardiac Care Unit")
flow.append(kv_table([
    ("Patient Name", PA["name"]),
    ("MRN", PA["mrn"]),
    ("Admission Date", "07/22/2026"),
    ("Discharge Date", "07/26/2026"),
    ("Attending Physician", "Dr. Anika Fernandes, MD — Cardiology"),
]))
flow.append(Paragraph("Admission Diagnosis", section_style))
flow.append(Paragraph("Non-ST elevation myocardial infarction (NSTEMI).", body_style))
flow.append(Paragraph("Discharge Diagnosis", section_style))
flow.append(Paragraph(
    "1. NSTEMI, status post percutaneous coronary intervention (PCI) with drug-eluting stent to the "
    "left anterior descending artery.<br/>2. Type 2 diabetes mellitus, newly diagnosed.<br/>"
    "3. Hyperlipidemia, uncontrolled.<br/>4. Hypertension.",
    body_style
))
flow.append(Paragraph("Hospital Course", section_style))
flow.append(Paragraph(
    "Ms. Whitfield presented to the Emergency Department with acute substernal chest pain and was found to "
    "have elevated cardiac biomarkers consistent with NSTEMI. She was started on dual antiplatelet therapy "
    "and a heparin infusion per ACS protocol and admitted to the Cardiac Care Unit for monitoring. "
    "Cardiac catheterization on hospital day 2 revealed 90% stenosis of the proximal left anterior "
    "descending artery, which was treated with a drug-eluting stent with good angiographic result. "
    "Post-procedure course was uncomplicated. Fasting glucose on hospital day 2 was found to be elevated "
    "(210 mg/dL) with HbA1c of 7.8%, consistent with newly diagnosed type 2 diabetes; endocrinology and "
    "diabetes education were consulted. Lipid panel showed LDL of 165 mg/dL and atorvastatin was increased "
    "to 80mg daily. She remained hemodynamically stable throughout admission with no recurrent chest pain, "
    "arrhythmia, or heart failure symptoms. Physical therapy evaluated the patient and cleared her for "
    "discharge with a home exercise program.",
    body_style
))
flow.append(PageBreak())
flow += banner()
flow.append(Paragraph("Discharge Medications", section_style))
med_rows = [
    ["Medication", "Dose", "Frequency", "Notes"],
    ["Aspirin", "81 mg", "Daily", "Indefinite"],
    ["Ticagrelor", "90 mg", "Twice daily", "Continue 12 months post-PCI"],
    ["Atorvastatin", "80 mg", "Daily", "Increased from 20mg"],
    ["Metoprolol succinate", "50 mg", "Daily", "New"],
    ["Lisinopril", "10 mg", "Daily", "Continue prior dose"],
    ["Metformin", "500 mg", "Twice daily", "New — for T2DM"],
]
mt = Table(med_rows, colWidths=[1.7 * inch, 0.9 * inch, 1.3 * inch, 2.3 * inch])
mt.setStyle(TableStyle([
    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1A365D")),
    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
    ("FONTSIZE", (0, 0), (-1, -1), 9),
    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E0")),
    ("TOPPADDING", (0, 0), (-1, -1), 6),
    ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
]))
flow.append(mt)
flow.append(Spacer(1, 10))
flow.append(Paragraph("Follow-Up Plan", section_style))
flow.append(Paragraph(
    "1. Cardiology follow-up in 1 week for wound check and medication reconciliation.<br/>"
    "2. Endocrinology follow-up in 2 weeks for new diabetes diagnosis.<br/>"
    "3. Primary care follow-up in 1 week.<br/>"
    "4. Cardiac rehabilitation referral placed.<br/>"
    "5. Home glucose monitoring twice daily, diabetes education materials provided.",
    body_style
))
flow.append(Paragraph("Discharge Condition", section_style))
flow.append(Paragraph("Stable, ambulatory, tolerating oral intake, pain-free at rest.", body_style))
build_doc("A4_discharge_summary.pdf", flow)


# ============================================================
# PATIENT B -- David Alan Kimura  (routine outpatient case, mostly normal -- for contrast)
# ============================================================
PB = dict(name="David Alan Kimura", dob="11/02/1990", mrn="SYN-100483",
          sex="Male", facility="Riverbend Community Medical Center")

# --- B1. Intake Form (complete, routine) ---
flow = []
flow += banner()
flow += header("Patient Intake Form", f"{PB['facility']} — Primary Care Clinic")
flow.append(kv_table([
    ("Patient Name", PB["name"]),
    ("Date of Birth", PB["dob"]),
    ("MRN", PB["mrn"]),
    ("Sex", PB["sex"]),
    ("Date/Time of Intake", "07/20/2026 09:05"),
    ("Visit Type", "Annual physical examination"),
    ("Chief Complaint", "None — routine annual wellness visit"),
    ("Allergies", "Penicillin (rash)"),
    ("Current Medications", "Amlodipine 5mg daily"),
    ("Insurance Provider / ID", "Meridian Health Plan / MHP-7734129"),
    ("Emergency Contact Name", "Sara Kimura (spouse)"),
    ("Emergency Contact Phone", "(555) 019-2247"),
    ("Smoking Status", "Never smoker"),
]))
build_doc("B1_intake_form.pdf", flow)

# --- B2. Physician Note (routine follow-up, unremarkable) ---
flow = []
flow += banner()
flow += header("Physician Progress Note", f"{PB['facility']} — Primary Care Follow-Up")
flow.append(kv_table([
    ("Patient Name", PB["name"]),
    ("MRN", PB["mrn"]),
    ("Date/Time", "07/20/2026 09:30"),
    ("Author", "Dr. Priya Raghavan, MD — Family Medicine"),
]))
flow.append(Paragraph("Subjective", section_style))
flow.append(Paragraph(
    "35-year-old male, well-controlled hypertension on amlodipine, presents for routine annual physical. "
    "No new complaints. Reports regular exercise (3x/week), non-smoker, occasional alcohol use. "
    "No chest pain, dyspnea, or palpitations.",
    body_style
))
flow.append(Paragraph("Objective", section_style))
flow.append(kv_table([
    ("Vitals", "BP 124/78, HR 68, RR 14, SpO2 99% RA, Temp 98.4°F, BMI 24.1"),
    ("General Exam", "Well-appearing, no acute distress"),
    ("Cardiac Exam", "Regular rate and rhythm, no murmurs"),
    ("Lungs", "Clear to auscultation bilaterally"),
]))
flow.append(Paragraph("Assessment", section_style))
flow.append(Paragraph(
    "1. Essential hypertension — well controlled on current regimen.<br/>"
    "2. Routine health maintenance, up to date.",
    body_style
))
flow.append(Paragraph("Plan", section_style))
flow.append(Paragraph(
    "1. Continue amlodipine 5mg daily.<br/>"
    "2. Routine labs ordered (CBC, BMP, lipid panel).<br/>"
    "3. Continue current exercise regimen.<br/>"
    "4. Return to clinic in 12 months, or sooner if new symptoms arise.",
    body_style
))
build_doc("B2_physician_note.pdf", flow)

# --- B3. Lab Report (all within normal range) ---
flow = []
flow += banner()
flow += header("Laboratory Report", f"{PB['facility']} — Clinical Laboratory")
flow.append(kv_table([
    ("Patient Name", PB["name"]),
    ("MRN", PB["mrn"]),
    ("Collected", "07/20/2026 09:15"),
    ("Ordering Provider", "Dr. Priya Raghavan, MD"),
]))
flow.append(Paragraph("Basic Metabolic Panel", section_style))
flow.append(lab_table([
    ["Test", "Result", "Reference Range", "Flag"],
    ["Glucose", "89 mg/dL", "70 - 99 mg/dL", "NORMAL"],
    ["Sodium", "140 mmol/L", "136 - 145 mmol/L", "NORMAL"],
    ["Potassium", "4.3 mmol/L", "3.5 - 5.1 mmol/L", "NORMAL"],
    ["Creatinine", "0.9 mg/dL", "0.6 - 1.2 mg/dL", "NORMAL"],
]))
flow.append(Spacer(1, 10))
flow.append(Paragraph("Complete Blood Count", section_style))
flow.append(lab_table([
    ["Test", "Result", "Reference Range", "Flag"],
    ["Hemoglobin", "14.6 g/dL", "13.5 - 17.5 g/dL", "NORMAL"],
    ["WBC", "6.2 K/uL", "4.5 - 11.0 K/uL", "NORMAL"],
    ["Platelets", "265 K/uL", "150 - 400 K/uL", "NORMAL"],
]))
flow.append(Spacer(1, 10))
flow.append(Paragraph("Lipid Panel (fasting)", section_style))
flow.append(lab_table([
    ["Test", "Result", "Reference Range", "Flag"],
    ["LDL Cholesterol", "94 mg/dL", "< 100 mg/dL", "NORMAL"],
    ["HDL Cholesterol", "52 mg/dL", "> 40 mg/dL", "NORMAL"],
    ["Triglycerides", "110 mg/dL", "< 150 mg/dL", "NORMAL"],
]))
build_doc("B3_lab_report.pdf", flow)

# --- B4. Discharge Summary (short, routine outpatient procedure) ---
flow = []
flow += banner()
flow += header("Discharge Summary", f"{PB['facility']} — Ambulatory Procedure Unit")
flow.append(kv_table([
    ("Patient Name", PB["name"]),
    ("MRN", PB["mrn"]),
    ("Admission Date", "07/24/2026"),
    ("Discharge Date", "07/24/2026 (same day)"),
    ("Attending Physician", "Dr. Omar Nassar, MD — Gastroenterology"),
]))
flow.append(Paragraph("Procedure", section_style))
flow.append(Paragraph("Screening colonoscopy under moderate sedation.", body_style))
flow.append(Paragraph("Findings", section_style))
flow.append(Paragraph(
    "Two small (4mm and 6mm) sessile polyps identified in the sigmoid colon, both removed via cold "
    "snare polypectomy and sent for pathology. No other abnormalities noted. Bowel preparation was adequate.",
    body_style
))
flow.append(Paragraph("Hospital Course", section_style))
flow.append(Paragraph(
    "Patient tolerated the procedure well with no immediate complications. Recovered in the post-procedure "
    "area without incident and met discharge criteria within 90 minutes.",
    body_style
))
flow.append(Paragraph("Discharge Instructions", section_style))
flow.append(Paragraph(
    "1. Resume normal diet as tolerated.<br/>"
    "2. Pathology results to be communicated within 1 week.<br/>"
    "3. Watch for signs of bleeding, severe abdominal pain, or fever — return to ED if these occur.<br/>"
    "4. Follow-up colonoscopy interval to be determined by pathology results.<br/>"
    "5. Driver present, patient discharged in stable condition.",
    body_style
))
flow.append(Paragraph("Discharge Condition", section_style))
flow.append(Paragraph("Stable, ambulatory, no acute distress.", body_style))
build_doc("B4_discharge_summary.pdf", flow)

print("\nAll documents generated in:", OUT_DIR)
