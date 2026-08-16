"""Model calls: document -> structured record -> triage decision.

extract_document runs once per document (PDF and images go in natively, no OCR
step). merge_records groups them by MRN in plain Python. assess_triage runs
once over the merged record.

Extraction and reasoning are separate calls because they fail differently:
extraction invents values, which citation checking catches; triage misweighs
real findings, which it does not.
"""

from __future__ import annotations

import base64
import json
import mimetypes
from dataclasses import dataclass, field
from typing import Any

import anthropic

from cascade import (
    TIER_FAST,
    TIER_STRONG,
    CascadeResult,
    cost_usd,
    should_escalate,
    source_text_for,
    verify_extraction,
)
from schema import DocumentExtraction, TriageAssessment, json_schema

MODEL = TIER_STRONG

SUPPORTED_IMAGE_TYPES = {"image/png", "image/jpeg", "image/gif", "image/webp"}


EXTRACTION_SYSTEM = """\
You are a clinical document extraction engine for a hospital's document \
intelligence pipeline. You read one clinical document and return a structured \
record of what it says.

Extraction rules:

- Extract only what the document states. Never infer, complete, or \
normalise a value that is not written down. An absent value is a finding, not \
a gap to fill.
- Every string field is required. When a value is absent from the document, \
return an empty string "" rather than inventing one.
- When a labelled field exists but is blank, or reads "[ not provided ]" or \
similar, set status to "missing", value to "", and list the field label in \
data_quality.missing_fields. Do not guess it from elsewhere in the document.
- When a field is present but unreadable (blur, skew, scan noise), set status \
to "illegible" rather than transcribing a guess.
- Every extracted value carries a verbatim source_quote from the document. If \
you cannot quote it, you cannot claim it.
- Calibrate confidence honestly. A value printed cleanly in a labelled field is \
0.95+. A value you read off a skewed scan, or inferred from surrounding prose \
rather than a labelled field, is 0.5-0.8. Anything below 0.7 must also appear \
in data_quality.low_confidence_fields.
- For labs, use the document's own HIGH/LOW/NORMAL flag when it prints one. \
When it does not, derive the flag from the printed reference range. Reserve \
CRITICAL for values that warrant same-day clinical action on their own.
- clinical_significance is one short clause explaining why an abnormal value \
matters for this patient. Leave it empty for normal values.
- narrative_summary is 2-3 sentences for a covering clinician who has ten \
seconds. Lead with what is clinically actionable.

This is a decision-support tool. A clinician reads everything you produce \
before acting on it, so a flagged uncertainty is far more useful than a \
confident guess.\
"""


TRIAGE_SYSTEM = """\
You are the triage and routing layer of a clinical document intelligence \
system. You receive a merged patient record assembled from several documents \
and decide how urgently it needs human attention and where it should go.

Reason over the record as a whole. The signal is usually in the combination, \
an abnormal lab beside a matching symptom and a matching diagnosis means \
something that no one of them means alone.

- risk_level reflects what the record shows *now*, not the worst thing it could \
possibly indicate. CRITICAL means minutes matter; HIGH means same-day clinician \
review; MODERATE means it should be seen this week; LOW means routine handling.
- Every red flag names the finding, why it matters for this specific patient, \
and which source documents it came from.
- care_gaps are things the record implies should have happened but shows no \
evidence of, an ordered test with no result, a new diagnosis with no follow-up \
booked, a missing field that blocks the next step in care.
- rationale is the clinical reasoning in plain language, the way you would hand \
the patient over to a colleague. Name the findings that drove the level.
- Set requires_human_review to true whenever risk is HIGH or CRITICAL, or when \
missing or low-confidence data materially affects the assessment.

Do not inflate risk to be safe. A routine patient routed as urgent costs a \
clinician the attention that a genuinely urgent one needed.\
"""


@dataclass
class SourceDocument:
    """One uploaded file, ready to send to the model."""

    filename: str
    data: bytes
    media_type: str

    def to_content_block(self) -> dict[str, Any]:
        if self.media_type == "application/pdf":
            return {
                "type": "document",
                "source": {
                    "type": "base64",
                    "media_type": "application/pdf",
                    "data": base64.standard_b64encode(self.data).decode(),
                },
            }
        if self.media_type in SUPPORTED_IMAGE_TYPES:
            return {
                "type": "image",
                "source": {
                    "type": "base64",
                    "media_type": self.media_type,
                    "data": base64.standard_b64encode(self.data).decode(),
                },
            }
        # Plain text and anything else legible as text.
        return {
            "type": "text",
            "text": self.data.decode("utf-8", errors="replace"),
        }


def guess_media_type(filename: str, fallback: str | None = None) -> str:
    guessed, _ = mimetypes.guess_type(filename)
    return guessed or fallback or "text/plain"


class RefusalError(RuntimeError):
    """Claude's safety classifiers declined the request."""


# Haiku 4.5 predates the `effort` parameter and rejects it. Everything from
# Sonnet 4.6 / Opus 4.6 onward accepts it.
NO_EFFORT_MODELS = {"claude-haiku-4-5"}


def _output_config(output_model: type, effort: str, model: str) -> dict[str, Any]:
    config: dict[str, Any] = {
        "format": {"type": "json_schema", "schema": json_schema(output_model)}
    }
    if model not in NO_EFFORT_MODELS:
        config["effort"] = effort
    return config


def _structured_call(
    client: anthropic.Anthropic,
    *,
    system: str,
    content: list[dict[str, Any]],
    output_model: type,
    effort: str,
    model: str = TIER_STRONG,
    max_tokens: int = 16000,
):
    """One structured-output call, returned as a validated Pydantic object."""
    response = client.messages.create(
        model=model,
        max_tokens=max_tokens,
        system=[
            {
                "type": "text",
                "text": system,
                # The system prompt is identical across every document in a
                # batch, so caching it makes each extra document cheaper.
                "cache_control": {"type": "ephemeral"},
            }
        ],
        output_config=_output_config(output_model, effort, model),
        messages=[{"role": "user", "content": content}],
    )

    if response.stop_reason == "refusal":
        raise RefusalError(
            "The request was declined by Claude's safety classifiers. "
            "Check that the document contains only synthetic data."
        )
    if response.stop_reason == "max_tokens":
        raise RuntimeError(
            "Response hit the token ceiling before finishing. "
            "Try a shorter document or raise max_tokens."
        )

    text = next(b.text for b in response.content if b.type == "text")
    parsed = output_model.model_validate_json(text)
    return parsed, response.usage


def extract_document(
    client: anthropic.Anthropic,
    doc: SourceDocument,
    effort: str = "medium",
    model: str = TIER_STRONG,
    retry_note: str = "",
) -> tuple[DocumentExtraction, Any]:
    """Pull a structured record out of a single clinical document."""
    return _structured_call(
        client,
        system=EXTRACTION_SYSTEM,
        content=[
            doc.to_content_block(),
            {
                "type": "text",
                "text": (
                    f"Filename: {doc.filename}\n\n"
                    "Extract this document into the structured record. Follow the "
                    "extraction rules exactly, especially around blank fields and "
                    "source quotes." + retry_note
                ),
            },
        ],
        output_model=DocumentExtraction,
        effort=effort,
        model=model,
    )


def extract_with_cascade(
    client: anthropic.Anthropic,
    doc: SourceDocument,
    fast_effort: str = "medium",
    strong_effort: str = "medium",
    force_tier: str | None = None,
) -> CascadeResult:
    """Extract on the cheap tier; escalate only when the gate says to.

    `force_tier` bypasses the cascade entirely, which is what the evaluation
    harness uses to measure the single-tier baselines.
    """
    source_text = source_text_for(doc.media_type, doc.data)

    # --- Tier 1 -----------------------------------------------------------
    if force_tier == TIER_STRONG:
        extraction, usage = extract_document(client, doc, strong_effort, TIER_STRONG)
        strong_cost = cost_usd(TIER_STRONG, usage)
        verification = verify_extraction(extraction, source_text)
        return CascadeResult(
            extraction=extraction,
            tier_used=TIER_STRONG,
            escalated=False,
            escalation=should_escalate(extraction, verification),
            verification=verification,
            verification_after=None,
            actual_cost=strong_cost,
            baseline_cost=strong_cost,
            fast_cost=0.0,
            strong_cost=strong_cost,
        )

    extraction, usage = extract_document(client, doc, fast_effort, TIER_FAST)
    fast_cost = cost_usd(TIER_FAST, usage)

    # --- Verification gate (free) ----------------------------------------
    verification = verify_extraction(extraction, source_text)
    decision = should_escalate(extraction, verification)

    # A strong-tier baseline for the same document, estimated from the cheap
    # tier's token counts. Output tokens are schema-bound so they track closely;
    # input is identical. Good enough to report honest savings.
    baseline_cost = cost_usd(TIER_STRONG, usage)

    if force_tier == TIER_FAST or not decision.escalate:
        return CascadeResult(
            extraction=extraction,
            tier_used=TIER_FAST,
            escalated=False,
            escalation=decision,
            verification=verification,
            verification_after=None,
            actual_cost=fast_cost,
            baseline_cost=baseline_cost,
            fast_cost=fast_cost,
            strong_cost=0.0,
        )

    # --- Tier 2 -----------------------------------------------------------
    retry_note = (
        "\n\nA first-pass extraction of this document failed verification for "
        "these reasons:\n- "
        + "\n- ".join(decision.reasons)
        + "\n\nRead the document again from scratch. Pay particular attention to "
        "the fields named above, and make sure every source_quote you return is "
        "text that genuinely appears in this document."
    )
    strong_extraction, strong_usage = extract_document(
        client, doc, strong_effort, TIER_STRONG, retry_note=retry_note
    )
    strong_cost = cost_usd(TIER_STRONG, strong_usage)
    verification_after = verify_extraction(strong_extraction, source_text)

    return CascadeResult(
        extraction=strong_extraction,
        tier_used=TIER_STRONG,
        escalated=True,
        escalation=decision,
        verification=verification,
        verification_after=verification_after,
        actual_cost=fast_cost + strong_cost,
        baseline_cost=cost_usd(TIER_STRONG, strong_usage),
        fast_cost=fast_cost,
        strong_cost=strong_cost,
    )


# --------------------------------------------------------------------------
# Deterministic merge, plain Python, no model call
# --------------------------------------------------------------------------

@dataclass
class PatientRecord:
    """Several documents about one patient, folded into a single record."""

    mrn: str
    name: str
    documents: list[tuple[str, DocumentExtraction]] = field(default_factory=list)

    @property
    def filenames(self) -> list[str]:
        return [name for name, _ in self.documents]

    @property
    def all_labs(self) -> list[tuple[str, Any]]:
        return [(fn, lab) for fn, ex in self.documents for lab in ex.labs]

    @property
    def abnormal_labs(self) -> list[tuple[str, Any]]:
        return [(fn, lab) for fn, lab in self.all_labs if lab.flag in ("HIGH", "LOW", "CRITICAL")]

    @property
    def all_medications(self) -> list[tuple[str, Any]]:
        return [(fn, med) for fn, ex in self.documents for med in ex.medications]

    @property
    def all_diagnoses(self) -> list[tuple[str, Any]]:
        return [(fn, dx) for fn, ex in self.documents for dx in ex.diagnoses]

    @property
    def missing_fields(self) -> list[tuple[str, str]]:
        return [
            (fn, label)
            for fn, ex in self.documents
            for label in ex.data_quality.missing_fields
        ]

    @property
    def low_confidence_fields(self) -> list[tuple[str, str]]:
        return [
            (fn, label)
            for fn, ex in self.documents
            for label in ex.data_quality.low_confidence_fields
        ]

    def to_json(self) -> str:
        return json.dumps(
            {
                "mrn": self.mrn,
                "name": self.name,
                "documents": [
                    {"filename": fn, "extraction": ex.model_dump()}
                    for fn, ex in self.documents
                ],
            },
            indent=2,
        )


def merge_records(
    extractions: list[tuple[str, DocumentExtraction]]
) -> list[PatientRecord]:
    """Group per-document extractions into one record per patient.

    Keyed on MRN, falling back to patient name when the MRN is missing or
    unreadable, which is exactly the case an intake form with blank fields
    produces.
    """
    records: dict[str, PatientRecord] = {}

    for filename, extraction in extractions:
        mrn = (extraction.mrn.value or "").strip()
        name = (extraction.patient_name.value or "").strip()
        key = mrn.upper() or name.upper() or filename

        if key not in records:
            records[key] = PatientRecord(mrn=mrn or "UNKNOWN", name=name or "Unknown patient")
        record = records[key]
        # Later documents can fill in an identity the first one was missing.
        if not record.mrn or record.mrn == "UNKNOWN":
            record.mrn = mrn or record.mrn
        if record.name == "Unknown patient" and name:
            record.name = name
        record.documents.append((filename, extraction))

    return list(records.values())


def assess_triage(
    client: anthropic.Anthropic,
    record: PatientRecord,
    effort: str = "high",
) -> tuple[TriageAssessment, Any]:
    """Risk-stratify and route a merged patient record."""
    return _structured_call(
        client,
        system=TRIAGE_SYSTEM,
        content=[
            {
                "type": "text",
                "text": (
                    "Merged patient record, assembled from "
                    f"{len(record.documents)} document(s) "
                    f"({', '.join(record.filenames)}):\n\n"
                    f"{record.to_json()}\n\n"
                    "Assess this patient's risk and decide where the chart goes next."
                ),
            }
        ],
        output_model=TriageAssessment,
        effort=effort,
    )


def compare_patients(
    client: anthropic.Anthropic,
    records: list[PatientRecord],
    effort: str = "medium",
) -> str:
    """Free-text side-by-side comparison across two or more patient records."""
    payload = "\n\n".join(f"=== {r.name} (MRN {r.mrn}) ===\n{r.to_json()}" for r in records)
    response = client.messages.create(
        model=MODEL,
        max_tokens=4000,
        system=(
            "You compare merged patient records for a clinical operations team "
            "deciding which charts to work first. Be specific and quantitative, "
            "name the values that separate the patients. Lead with which patient "
            "needs attention first and why. Keep it under 250 words, in markdown."
        ),
        output_config={"effort": effort},
        messages=[{"role": "user", "content": payload}],
    )
    return next(b.text for b in response.content if b.type == "text")
