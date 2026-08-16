# Design Notes — Clinical Document Intelligence Hub

> Supporting document. The one-page deliverable is [README.md](README.md); this holds the full architecture rationale, measured results, and the engineering decisions behind them.

Ingests unstructured clinical documents — intake forms, physician notes, lab reports, discharge summaries — and produces a structured, citation-verified patient record plus a triage routing decision.

The interesting part is not that an LLM can read a discharge summary. It is doing it at a cost a hospital can actually absorb, without letting a cheap model hallucinate into a patient chart.

## Approach

### The problem with the obvious design

Send every page to a frontier model, get great extraction, and price yourself out of the job. A mid-size provider runs millions of pages a year and most of them are boring — a clean intake form does not need the most capable model in the world.

The published fix is a **model cascade**: cheap model first, escalate to the expensive one when the cheap answer is not good enough. [FrugalGPT](https://arxiv.org/pdf/2305.05176) reports up to 98% cost reduction, RouteLLM 85% at 95% of GPT-4 quality, and production teams typically land at [40–70%](https://tianpan.co/blog/2025-11-03-llm-routing-model-cascades).

But every published cascade escalates on **the cheap model's own self-reported confidence** — and self-reported confidence is precisely what a confidently-wrong model gets wrong. In clinical extraction that failure is unacceptable: a fabricated medication dose with `confidence: 0.95` sails straight through the gate and into the chart.

### What this does instead: verify the citations in code

The extraction schema forces a **verbatim `source_quote` on every field**. That turns hallucination detection into a string-matching problem:

```python
if normalise(quote) not in normalise(document_text):   # free, deterministic
    escalate()
```

The model reads the original PDF (native vision + text). Separately, Python pulls the PDF's own text layer and checks that every quote the model cited genuinely appears in it. A fabricated citation is caught **every time, at zero model cost**, by a check the model cannot talk its way past.

That gives escalation a signal independent of the model's opinion of itself.

```
                    PDF · image · text
                            │
                            ▼
              ┌──────────────────────────────┐
              │  TIER 1 — Haiku 4.5          │   $1 / $5 per MTok
              │  structured extraction       │   every document
              └──────────────┬───────────────┘
                             │
                ┌────────────▼─────────────┐
                │  VERIFICATION GATE       │   pure Python · $0
                │  · every source_quote    │
                │    present in the text?  │
                │  · any field < 0.70 conf?│
                │  · any illegible field?  │
                │  · any CRITICAL lab?     │
                └──────┬────────────┬──────┘
                 pass  │            │  fail
                       │            ▼
                       │  ┌──────────────────────────┐
                       │  │  TIER 2 — Opus 5         │   $5 / $25 per MTok
                       │  │  re-read, told exactly   │   only what failed
                       │  │  which fields failed     │
                       │  └────────────┬─────────────┘
                       │               │
                       └───────┬───────┘
                               ▼
                    MERGE (Python, by MRN)
                               ▼
              ┌──────────────────────────────┐
              │  TRIAGE — Opus 5             │   one call per patient
              │  risk · routing · red flags  │   always the strong tier
              └──────────────┬───────────────┘
                             ▼
                   Patient summary card
```

**Why triage never gets the cheap tier.** Extraction and reasoning fail differently. Extraction fails by inventing a value — catchable by citation checking. Risk stratification fails by weighing real findings wrongly, which no string match catches and which is the step where being wrong hurts a patient. So extraction is cost-optimised and triage is not.

**Why escalation is rule-based, not learned.** A clinical system has to answer *"why did this document get the expensive model?"* in an audit. Every trigger in [`cascade.py`](cascade.py) is a named, inspectable rule. "The router felt like it" is not an audit answer.

**Why the merge is plain Python.** Grouping documents by MRN is deterministic. Deterministic work belongs in code, where it is free, testable, and cannot hallucinate.

### Grounding, and why absence is a finding

The 2026 consensus for clinical extraction is a structured schema with **required confidence and sources fields, where empty sources trigger a refusal path in application code** — grounding cuts hallucination rates from [>60% to 0.7–1.5%](https://pmc.ncbi.nlm.nih.gov/articles/PMC12932350/). Every field returns as:

```json
{ "value": "...", "status": "extracted|missing|illegible", "confidence": 0.0-1.0, "source_quote": "..." }
```

A blank field returns `status: "missing"` and lands in `data_quality.missing_fields`; an unreadable one returns `"illegible"` — never a guess. On the sample intake form, the two deliberately-blank fields (insurance ID, emergency contact phone) surface as explicit warnings rather than quietly inventing plausible values.

---

## AI models and tools

| | |
|---|---|
| **Tier 1 (extraction)** | `claude-haiku-4-5` — $1/$5 per MTok |
| **Tier 2 (escalation + all triage)** | `claude-opus-5` — $5/$25 per MTok |
| **Structured output** | `output_config.format` with JSON Schema generated from Pydantic — the API constrains generation to the schema, so no JSON parsing, no regex extraction, no retry loop |
| **Document ingestion** | Native `document` (PDF) and `image` content blocks — the scanned-photo path and the digital-PDF path are the same code |
| **Verification** | `pypdf` text layer + normalised substring / token-overlap matching, in `cascade.py`. Used **only** to check citations — never sent to the model, so a bad text layer degrades verification but never degrades extraction |
| **Reasoning control** | Adaptive thinking with `effort` on Opus (Haiku 4.5 has no `effort` parameter and is called without it) |
| **Cost control** | Cascade routing + `cache_control` on the system prompt, so each extra document in a batch reads it from cache |
| **UI / validation** | Streamlit · Pydantic |

No OCR library, no vector store, no fine-tuning. Each would have been a place to silently lose information before the model ever saw the page.

---

## Data

| Source | Use |
|---|---|
| `Clinical_Synthetic_Document_Batch/` (8 PDFs + 1 scanned PNG) | Demo. Two contrasting patients — an ER/cardiac case with 7 abnormal labs and 2 deliberately blank fields, and a routine outpatient control |
| [`AGBonnet/augmented-clinical-notes`](https://huggingface.co/datasets/AGBonnet/augmented-clinical-notes) → `corpus/clinical_notes.jsonl` | **Evaluation. 219 real clinical case notes, each with a reference structured summary** across 10 sections (visit motivation, symptoms, treatments, diagnosis tests, discharge…) |

The second dataset is what makes the cascade claim testable rather than rhetorical: real clinical prose, with a reference structure to score against. MIMIC-III/IV was ruled out — PhysioNet credentialing takes days, and it was not needed for a routing question.

---

## Measured results

**Verified end-to-end run** — all 8 synthetic PDFs (both patients), then triage per patient:

| | |
|---|---|
| Extraction, 8 documents | **$0.076** |
| Same documents, all-Opus baseline | **$0.381** |
| **Cost reduction** | **80%** |
| Resolved on the cheap tier | **8/8** |
| Citation verification | **100%** (48/48 quoted fields matched the source text) |
| Escalated | 0/8 clean digital PDFs · **1/1 scanned image** |
| Triage (2 patients, Opus) | $0.239 |
| Total / wall clock | **$0.315 · 154s** |

The escalation gate fires in both directions, which is the thing worth checking: clean digital PDFs pass and stay cheap, while `A2_physician_note_SCANNED.png` — a skewed, grainy photocopy with no text layer — auto-escalated to Opus 5 and was read correctly at $0.096.

### What the triage layer actually caught

Not paraphrased — these are from the verified run:

- **Patient A → HIGH**, routed to *"Cardiology post-discharge transition-of-care team (with clinical pharmacist medication reconciliation) — same-day chart review."* It flagged **normocytic anemia (Hgb 10.2) in a patient discharged on dual antiplatelet therapy** — a bleeding-risk interaction that exists only in the *combination* of the lab report and the discharge summary, in neither document alone.
- It also caught that **three documents give three different ages for the same patient**, and made identity verification step (1) of its recommended action. That is a genuine internal inconsistency in the synthetic corpus that we had not noticed.
- **Patient B → LOW**, routed to the routine queue — but still surfaced two care gaps: **outstanding polypectomy pathology**, and a **penicillin allergy documented on the intake form but absent from the physician note and discharge summary**.

The routing logic fires on A and stays quiet on B, which is the whole point — a routine patient escalated as urgent costs a clinician the attention a genuinely urgent one needed.

### Quality evaluation on real clinical notes

```bash
.venv/bin/python evaluate.py --n 6 --modes fast,cascade,strong
```

Six real notes, all three routing modes, scored against the reference summaries:

| mode | $/doc | escalated | citations verified | complaint recall |
|---|---|---|---|---|
| always Haiku 4.5 | $0.0102 | 0% | 100% | 0.91 |
| **cascade** (after calibration) | **$0.0201** | **17%** | **100%** | **0.91** |
| always Opus 5 | $0.0629 | 0% | 100% | 0.88 |

**The cascade costs 68% less than all-Opus at equal or better recall.** Citation verification held at 100% in every mode — across ~30 extractions, not one fabricated quote.

Scoring is **recall-oriented on purpose**: clinically, missing a finding is the failure that hurts. The symptom/treatment/test recall figures (0.30–0.43) are uniformly low across *all three* models, which makes them a scoring artefact rather than a model result — the reference summaries are far more verbose than our extraction schema, so they penalise concision equally everywhere. `complaint_recall` is the metric doing real work.

### Stress test: does the router respond to document quality?

```bash
.venv/bin/python build_testset.py && .venv/bin/python stress_test.py --docs 3
```

The same clinical content at four descending quality tiers:

| tier | escalated | $/doc | patient name correct | MRN correct |
|---|---|---|---|---|
| **T0_clean** (PDF, text layer) | **0%** | $0.011 | 100% | 100% |
| **T1_scan** (light skew + grain) | 100% | $0.061 | 100% | 100% |
| **T2_poor** (blur, washed out) | 100% | $0.072 | **0%** ⚠️ | 67% |
| **T3_fax** (1-bit, speckled) | 100% | $0.064 | 100% | 100% |

The router is doing real work: clean documents stay on the cheap tier at a sixth of the cost, and every degraded document escalates. Two findings worth more than the headline:

**Binarisation helps.** T3_fax scored *better* than T2_poor despite looking worse to a human — 1-bit thresholding sharpens text that a washed-out blurry photocopy loses. The worst real-world input is not the ugliest one.

**⚠️ At T2, the system confidently returned the wrong patient name — and flagged nothing.** `review_only` was empty; the model did not report low confidence, and citation verification cannot run on an image with no text layer. This is a wrong-patient error, the most serious failure mode in clinical documentation, and neither guard caught it. It is the single most important thing this evaluation found, and it is why the roadmap below leads with cross-document identity consistency rather than more extraction features.

---

## Challenges and learnings

**The cheap tier and the strong tier disagreed about the schema — in the direction you would not predict.** Haiku 4.5 accepted the original Pydantic schema without complaint. Opus 5 rejected it: `400 — The compiled grammar is too large`. Structured outputs compile the JSON Schema into a constrained-decoding grammar, and every `Optional[str]` becomes an `anyOf` union that doubles a branch of that grammar. Fifteen optional fields was over the line. The fix was to drop `Optional` entirely and make empty string mean absent — `status` already carried that meaning for the fields where it mattered. That took the schema to zero unions and 4.5KB.

The lesson generalises past this project: **in a cascade, the schema has to satisfy the strictest model in the chain, and the strictest model is not necessarily the cheapest one.** Testing only on the tier that handles most of the traffic will pass right over it, because the failure only appears on the escalation path — which, by design, is the rare one.

**Haiku 4.5 rejects the `effort` parameter outright.** It predates adaptive thinking, so the cheap tier needs a different request shape, not just a different model string. Handled in `_output_config`.

**Self-reported confidence turned out to be a bad escalation trigger — we measured it, and removed it.** The first cascade escalated 33% of real notes, every one of them on `date_of_birth` confidence < 0.70. But MTSamples notes are de-identified: there is no date of birth to read. The gate was paying 5× to have Opus re-read a field that is not in the document.

The first fix — only escalate when the low-confidence field has a *verified* citation — made it worse (33% → 50%). The model cites an age phrase (*"a 23-year-old white female"*) as evidence for `date_of_birth`; that quote genuinely appears in the text, so it verified, and the field escalated anyway. Worse, one note escalated on one run and not the next: **self-reported confidence is not stable run to run.**

So confidence was removed from the gate entirely. Escalation now fires only on signals independent of the model's opinion of itself — unverified citations, no text layer, illegible fields, critical labs — and low confidence routes to a **human review flag** instead, which is where an uncertainty a bigger model cannot resolve actually belongs. Escalation fell to 17% with recall unchanged at 0.91.

This is the [documented hard part](https://arxiv.org/html/2605.06350) of cascade design, and the specific lesson is sharper than "calibrate your thresholds": **the published cascades gate on self-reported confidence, and on this workload that signal was both miscalibrated and non-deterministic.** A confidently-wrong model is confidently wrong about its own confidence. The gate has to rest on something the model does not get a vote in.

**The triage layer found a bug in the test data.** It reported that three documents give three different ages for the same patient and made identity verification its first recommended action. That inconsistency was in the synthetic corpus from the start and we had not spotted it. It is a small illustration of the argument for keeping reasoning on the strong tier: catching a contradiction *across* documents is not something a citation check or a cheap extraction pass will ever do.

---

## Assumptions

- **Decision support, not autonomy.** `requires_human_review` is set on any HIGH/CRITICAL risk or materially missing data, and no recommendation renders without its rationale and sources.
- **Synthetic and public de-identified data only.** No PHI processed, stored, or logged. Production would need BAA-covered infrastructure, audit logging, and encryption at rest — out of scope here.
- **MRN is the patient key**, falling back to patient name when blank or unreadable — exactly what a partially-filled intake form produces.
- **Baseline cost is estimated, not measured twice.** For an un-escalated document, the strong-tier baseline is computed from the cheap tier's token counts. Input tokens are identical and output is schema-bound, so it tracks closely — but it is an estimate, and `evaluate.py` measures both tiers properly.
- **Citation verification needs a text layer.** Photographs and flattened scans have none, so they auto-escalate rather than passing unverified. Conservative by design.
- **Reference ranges come from the document.** No external lab reference database.
- **ICD-10 hints are advisory.** Never bill from them.

---

## Beyond the core requirement

- **Verification-gated cascade** — cheap tier + deterministic citation checking + rule-based escalation, with per-document routing decisions shown in the UI.
- **Field-level confidence** with verbatim source quotes and a low-confidence review queue.
- **Multi-document merge** — several documents fold into one longitudinal record; triage reasons across all of them at once.
- **Triage routing** — risk level, destination, next action, red flags with source attribution, care-gap detection, queue sorted highest-risk-first.
- **Multi-patient comparison** for deciding which chart to work first.
- **Scanned-image ingestion** through the same path as clean PDFs.
- **Evaluation harness** against 219 real notes with reference summaries.

## Given more time

- **Cross-document identity consistency — the highest priority.** The T2 wrong-name failure is catchable: the merge step already groups by MRN, so a name that disagrees across documents in the same bundle is a detectable contradiction. Nothing should reach a summary card with an identity that only one degraded document supports. The triage layer already demonstrated this class of reasoning unprompted when it caught three different ages for one patient.
- **A confidence signal worth gating on.** Self-reported confidence failed (above). Options that do not depend on the model's self-assessment: token-level logprobs, sampling the cheap tier twice and escalating on disagreement, or a small verifier model scoring extraction against the page.
- Extend citation verification to labs and medications, not just the six identity/summary fields.
- A third tier — Sonnet 5 between Haiku and Opus — once the two-tier numbers justify the added routing complexity.
- Encounter-level grouping and a timeline view for longitudinal records.
- Human-in-the-loop correction that writes back, so reviewer edits become calibration data.
- FHIR resource output (`Patient`, `Observation`, `Condition`, `MedicationStatement`) for EHR interoperability.
- Batch API for overnight backlogs at half the token cost.

---

## Files

| | |
|---|---|
| `app.py` | Streamlit UI — upload, routing decisions, patient summary card, queue |
| `cascade.py` | Tiers, pricing, citation verification, escalation policy |
| `extractor.py` | Extraction call, deterministic merge, triage call |
| `schema.py` | Pydantic contracts + Pydantic→JSON Schema conversion |
| `evaluate.py` | Three-mode evaluation harness |
| `build_testset.py` | Generates the 4-tier document quality stress set |
| `stress_test.py` | Escalation rate vs document quality |
| `corpus/clinical_notes.jsonl` | 219 real clinical notes with reference summaries |
| `corpus/mtsamples.jsonl` | 200 real dictated transcriptions, 40 specialties |
| `Clinical_Synthetic_Document_Batch/` | Synthetic demo documents |
| `Dockerfile` · `docker-compose.yml` · `.dockerignore` | Containerised app + tools |

> **Prototype.** Decision support only — not a medical device, not validated for clinical use.

**Sources:** [FrugalGPT](https://arxiv.org/pdf/2305.05176) · [LLM routing & cascades](https://tianpan.co/blog/2025-11-03-llm-routing-model-cascades) · [Operationalizing LLMs for clinical data extraction](https://pmc.ncbi.nlm.nih.gov/articles/PMC12932350/) · [Is Escalation Worth It? A Decision-Theoretic Characterization of LLM Cascades](https://arxiv.org/html/2605.06350) · [augmented-clinical-notes](https://huggingface.co/datasets/AGBonnet/augmented-clinical-notes)
