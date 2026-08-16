# Clinical Document Intelligence Hub

Reads a patient's clinical documents — intake forms, physician notes, lab reports, discharge summaries — and returns one reviewable summary: what is wrong, what needs attention first, and what the record is missing.

```bash
cp .env.example .env          # add your ANTHROPIC_API_KEY
docker compose up --build     # → http://localhost:8501
```

Then **"…or load a synthetic sample batch"** → **Process documents**. (Local alternative: `pip install -r requirements.txt && streamlit run app.py`.)

## Approach

Three stages, and the model is deliberately kept out of two of them.

**1. Extract** — one call per document. Native PDF and image input, so a photographed page and a digital PDF take the same path with no OCR step. The schema forces every field to return as `{value, status, confidence, source_quote}`.

**2. Merge** — plain Python, grouping documents by MRN. Deterministic work belongs in code, where it is free and cannot hallucinate.

**3. Triage** — one call over the *merged* record: risk level, routing destination, red flags, care gaps.

Two ideas do the heavy lifting. **Citations are verified in code**: because every field carries a verbatim `source_quote`, we check it against the PDF's own text layer with string matching — catching fabricated citations for free, deterministically, with no second model call. And **extraction runs on a cheap model, escalating to a strong one only when that check fails** — measured at 68% cheaper than frontier-only at equal recall.

**Absence is a finding.** A blank field returns `status: "missing"` and is surfaced in the UI; an unreadable one returns `"illegible"`. Never a guess.

## AI models and tools

| | |
|---|---|
| Extraction | `claude-haiku-4-5` (Anthropic API), structured outputs via JSON Schema |
| Escalation + all triage reasoning | `claude-opus-5` |
| Verification | `pypdf` text layer + string matching (no model) |
| UI / validation / container | Streamlit · Pydantic · Docker |

Data: 8 synthetic demo PDFs; 219 real clinical notes with reference summaries ([augmented-clinical-notes](https://huggingface.co/datasets/AGBonnet/augmented-clinical-notes)) and 200 MTSamples transcriptions for evaluation.

## Assumptions

- **Decision support, not autonomy** — every output is framed for clinician review; nothing renders without its rationale and sources.
- **Synthetic and public de-identified data only.** Production would need BAA-covered infrastructure, audit logging, encryption at rest.
- **MRN is the patient key**, falling back to name when blank or unreadable.
- Reference ranges come from the document; ICD-10 hints are advisory, never billable.
- Citation verification needs a text layer, so scans auto-escalate rather than passing unverified.

## Example: input → output

**Input** — four PDFs for one patient (intake form, physician note, lab report, discharge summary).

**Output** — one merged record. Abbreviated:

```json
{
  "patient_name": { "value": "Margaret Ellen Whitfield", "status": "extracted",
                    "confidence": 0.95, "source_quote": "Patient Name  Margaret Ellen Whitfield" },
  "data_quality": { "missing_fields": ["Insurance Provider / ID", "Emergency Contact Phone"] },
  "risk_level": "HIGH",
  "routing_destination": "Cardiology post-discharge transition-of-care team — same-day chart review",
  "red_flags": [{
      "finding": "Normocytic anemia (Hgb 10.2 g/dL) in a patient discharged on dual antiplatelet therapy",
      "why_it_matters": "Bleeding risk — visible only when the lab report and discharge summary are read together",
      "severity": "HIGH" }],
  "care_gaps": ["Newly diagnosed T2DM with endocrinology follow-up recommended but no appointment evidenced"],
  "requires_human_review": true
}
```

The UI renders this as a risk banner, a summary card with per-field confidence and source quotes, an abnormal-labs table, and a data-quality panel listing the two blank intake fields. The contrasting patient (all labs normal) returns `LOW` and stays out of the urgent queue.

## More

- **[sample_output/](sample_output/)** — a full input → output run, as text and JSON
- **[ARCHITECTURE.md](ARCHITECTURE.md)** — design rationale, measured cost/quality results, the stress test, and what the evaluation broke
- **Clinical_Document_Intelligence_Hub_Deck.pptx** — the five-slide summary

> Prototype. Decision support only — not a medical device, not validated for clinical use.
