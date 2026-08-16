# Sample input and output

## Input

Four PDFs for one patient, from `Clinical_Synthetic_Document_Batch/pdfs/`:

| File | Document |
|---|---|
| `A1_intake_form.pdf` | intake form |
| `A2_physician_note.pdf` | physician note |
| `A3_lab_report.pdf` | lab report |
| `A4_discharge_summary.pdf` | discharge summary |

All synthetic — no real patient, no real PHI.

## Output

### Triage decision

**Risk: HIGH** — route to *Cardiology post-discharge transition-of-care clinic (with same-day clinical pharmacist medication-safety review); copy to primary care for the 1-week visit*

> Same-day clinician review of the post-PCI discharge package. Priority items: (1) confirm the 1-week cardiology/primary care and 2-week endocrinology appointments are actually booked and the patient has them; (2) pharmacist review of metformin 500 mg BID started with creatinine 1.3 mg/dL four days after iodinated-contrast PCI — verify a post-procedure renal panel and recheck creatinine/eGFR before continuing; (3) order repeat CBC within the next few days given Hgb 10.2 g/dL on newly started aspirin + ticagrelor, and document a plan to work up the anemia; (4) reconcile the demographic conflict (DOB 03/14/1958 / age 68 on intake vs '58-year-old' in the physician note) since age drives risk scores and renal dosing; (5) confirm an echocardiogram/LVEF was obtained given BNP 310 pg/mL, and propagate the intake allergy status (NKDA) into the discharge medication record.

Human review required: **True**

#### Clinical reasoning
This is a 68-year-old woman (age conflicting in the record) who presented 07/22/2026 with classic crushing substernal chest pain radiating to the left arm, diaphoresis and dyspnea, triaged ESI 2, with troponin I 2.8 ng/mL, CK-MB 18.4 ng/mL and ST depression V3–V6 — a confirmed NSTEMI. She was appropriately managed with DAPT and heparin and underwent PCI with a drug-eluting stent to the LAD on hospital day 2, then discharged 07/26 on a reasonable secondary-prevention regimen. The acute coronary event itself is treated and closed, so this is not a minutes-matter CRITICAL chart. What makes it HIGH rather than routine is the post-discharge medication-safety picture, which reads as internally inconsistent. She left on 12 months of aspirin plus ticagrelor with a hemoglobin of 10.2 g/dL that was never rechecked or explained, and she was started on metformin with a creatinine of 1.3 mg/dL four days after a contrast load, with no post-procedure renal function anywhere in the record. Either of those alone would warrant a call; together, in a patient whose age is documented two different ways, they need a clinician and a pharmacist looking at the chart today rather than at a 1-week visit that has not been confirmed as booked. Layered on top are a BNP of 310 with an LAD infarct and no echo or LVEF documented, LDL 165 far off post-MI target, and a brand-new diabetes diagnosis (HbA1c 7.8%) whose entire management plan depends on follow-up appointments that exist in the record only as recommendations. The clinical trajectory is genuinely favorable — successful revascularization, sensible discharge regimen, appropriate referrals identified — but the safety monitoring that regimen assumes is not documented as having been set up.

#### Red flags (6)
- **[HIGH] Anemia (Hemoglobin 10.2 g/dL, ref 12.0–15.5) in a patient discharged on dual antiplatelet therapy (aspirin 81 mg + ticagrelor 90 mg BID for 12 months) after drug-eluting stent placement**  
  Baseline anemia is both a marker of possible occult bleeding and a strong predictor of major bleeding on DAPT. There is no repeat hemoglobin after the admission lab, no documented source workup, and no bleeding-precaution or monitoring plan in the discharge summary — yet ticagrelor cannot simply be stopped 4 days after a DES without stent-thrombosis risk. This needs an active monitoring plan now, not at a future visit.  
  *source: A3_lab_report.pdf, A4_discharge_summary.pdf*
- **[HIGH] Metformin 500 mg BID newly started with creatinine 1.3 mg/dL (elevated) four days after iodinated contrast exposure for PCI, with no post-procedure renal function documented**  
  In a woman of this age an admission creatinine of 1.3 suggests eGFR in the 40s. Contrast-associated AKI after catheterization can push renal function lower, and metformin in that setting raises lactic-acidosis risk. No post-catheterization creatinine appears anywhere in the record, so the drug was started without a current renal number to dose against.  
  *source: A3_lab_report.pdf, A4_discharge_summary.pdf*
- **[MODERATE] Elevated BNP 310 pg/mL (ref <100) during an anterior-territory NSTEMI treated with LAD stenting, with no echocardiogram or ejection fraction anywhere in the record**  
  BNP elevation with an LAD-territory infarct raises concern for LV systolic dysfunction. Discharge medications include metoprolol and lisinopril but no documented LVEF means no one can judge whether guideline heart-failure therapy is adequate or whether device/ICD risk stratification is needed. Absence of the echo is a substantive gap, not a clerical one.  
  *source: A3_lab_report.pdf, A4_discharge_summary.pdf*
- **[MODERATE] Internal demographic conflict: intake records DOB 03/14/1958 and describes a 68-year-old with a 30 pack-year smoking history, while the cardiology note describes a '58-year-old female'; DOB is missing from all three subsequent documents**  
  A 10-year age discrepancy changes GRACE/CRUSADE risk scoring, expected renal clearance, and bleeding-risk estimates in a patient already flagged for anemia and elevated creatinine. It also creates an identity-verification problem for the transition-of-care handoff.  
  *source: A1_intake_form.pdf, A2_physician_note.pdf, A3_lab_report.pdf, A4_discharge_summary.pdf*
- **[MODERATE] Newly diagnosed type 2 diabetes (fasting glucose 210 mg/dL, HbA1c 7.8%) plus uncontrolled hyperlipidemia (LDL 165 mg/dL, triglycerides 190 mg/dL) in a patient 4 days post-MI**  
  Two previously unrecognised major atherosclerotic risk factors were uncovered during this admission. LDL 165 is far above the <70 (ideally <55) target after an acute coronary event; atorvastatin was raised to 80 mg but no repeat lipid panel or LDL-target checkpoint is documented, and the diabetes diagnosis rests on an endocrinology visit that is only listed as a plan.  
  *source: A3_lab_report.pdf, A4_discharge_summary.pdf*
- **[MODERATE] Unexplained leukocytosis (WBC 11.8 K/uL) at presentation with no documented interpretation or resolution**  
  Most likely a stress/infarct-related response, but nothing in the record confirms it resolved or excludes an infectious contributor before discharge on a heavy antithrombotic regimen. Low-cost to close out, but currently a loose end.  
  *source: A3_lab_report.pdf*

#### Care gaps (11)
- Serial troponins q6h and repeat EKG were ordered in the cardiology note; no serial troponin values or repeat EKG results appear in any document.
- No post-PCI renal panel or repeat creatinine after contrast exposure, despite an admission creatinine of 1.3 mg/dL and new metformin.
- No repeat CBC/hemoglobin after Hgb 10.2 g/dL, and no documented anemia etiology workup (iron studies, occult blood) despite starting DAPT.
- No echocardiogram or documented LVEF anywhere in the record despite BNP 310 pg/mL and LAD-territory infarct.
- Allergy status recorded only on the ED intake form (NKDA); the physician note, lab report, and discharge summary all leave allergies blank, so the discharge medication list was generated without allergy documentation attached.
- Date of birth absent from three of four documents and contradicted by the physician note's stated age — blocks reliable age-based dosing and risk scoring.
- Follow-up appointments (cardiology 1 week, endocrinology 2 weeks, primary care 1 week) are listed as recommendations with no evidence of confirmed dates, times, or patient acknowledgment.
- Cardiac rehabilitation described as 'referral placed' with no enrollment confirmation or program contact.
- No documented target LDL or scheduled repeat lipid panel after the atorvastatin increase to 80 mg.
- Intake form missing insurance provider/ID and has an illegible emergency contact phone — both impede scheduling the time-sensitive 1-week follow-ups and reaching the patient if labs return abnormal.
- Home glucose monitoring instructed twice daily but no glycemic targets, hypoglycemia instructions, or who reviews the readings before the 2-week endocrinology visit.

### Extracted fields, with provenance

| Field | Value | Confidence | Source wording |
|---|---|---|---|

| patient_name | Margaret Ellen Whitfield | 95% | Patient Name Margaret Ellen Whitfield |
| date_of_birth | 03/14/1958 | 95% | Date of Birth 03/14/1958 |
| mrn | SYN-100482 | 95% | MRN SYN-100482 |
| sex | Female | 95% | Sex Female |
| chief_complaint | Crushing substernal chest pain radiating to left arm, onset ~45 minutes ago; associated shortness of breath and diaphoresis. | 95% | Chief Complaint Crushing substernal chest pain radiating to left arm,  |
| allergies | NKDA (no known drug allergies) | 95% | Allergies NKDA (no known drug allergies) |


### Data quality — absence reported, not filled in

Missing fields detected: Insurance Provider / ID, Emergency Contact Phone, authoring_clinician

### Run metadata

- Extraction cost: **$0.04544** across 4 documents
- Wall clock: **91s**
- Full machine-readable output: `output_record.json`, `output_triage.json`
