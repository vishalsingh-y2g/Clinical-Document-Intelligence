"""Pydantic models defining the structured-output contract.

Extracted values are wrapped in Evidence so each one carries its source quote
and confidence. json_schema() converts a model to the JSON Schema the API
accepts.
"""

from typing import Literal

from pydantic import BaseModel

DocumentType = Literal[
    "intake_form",
    "physician_note",
    "lab_report",
    "discharge_summary",
    "referral",
    "imaging_report",
    "other",
]

FieldStatus = Literal["extracted", "missing", "illegible"]

LabFlag = Literal["CRITICAL", "HIGH", "LOW", "NORMAL", "UNKNOWN"]

RiskLevel = Literal["CRITICAL", "HIGH", "MODERATE", "LOW"]


class Evidence(BaseModel):
    """A single extracted field, with provenance."""

    value: str
    """The extracted value. Empty string when the field is absent, `status` says why."""

    status: FieldStatus
    """'missing' when the document leaves the field blank; 'illegible' when it is
    present but unreadable (common on scanned/photographed pages)."""

    confidence: float
    """0.0-1.0. Below 0.7 means a human should verify before acting on it."""

    source_quote: str
    """Verbatim text from the document supporting the value. Empty when missing."""


class VitalSign(BaseModel):
    name: str
    value: str
    unit: str
    is_abnormal: bool


class LabResult(BaseModel):
    test_name: str
    value: str
    unit: str
    reference_range: str
    flag: LabFlag
    """Use the document's own flag when present; otherwise derive it from the
    reference range. CRITICAL is reserved for values needing same-day action."""

    clinical_significance: str
    """One short clause on why an abnormal value matters. Empty when NORMAL."""

    confidence: float


class Medication(BaseModel):
    name: str
    dose: str
    frequency: str
    change: Literal["new", "continued", "increased", "decreased", "stopped", "unknown"]
    notes: str


class Diagnosis(BaseModel):
    description: str
    category: Literal["admission", "discharge", "working", "history", "unknown"]
    icd10_hint: str
    """Best-guess ICD-10 code, or empty. Advisory only, never billed from directly."""


class DataQuality(BaseModel):
    missing_fields: list[str]
    """Field labels present on the form but left blank."""

    illegible_fields: list[str]
    low_confidence_fields: list[str]
    """Fields extracted at confidence < 0.7 that warrant human review."""

    notes: str


class DocumentExtraction(BaseModel):
    """Everything pulled out of one clinical document."""

    document_type: DocumentType
    document_date: str
    facility: str
    authoring_clinician: str

    patient_name: Evidence
    date_of_birth: Evidence
    mrn: Evidence
    sex: Evidence

    chief_complaint: Evidence
    allergies: Evidence

    vitals: list[VitalSign]
    labs: list[LabResult]
    medications: list[Medication]
    diagnoses: list[Diagnosis]
    follow_up_actions: list[str]

    narrative_summary: str
    """2-3 sentences a covering clinician could read in ten seconds."""

    data_quality: DataQuality


class RedFlag(BaseModel):
    finding: str
    why_it_matters: str
    severity: Literal["CRITICAL", "HIGH", "MODERATE"]
    source_documents: list[str]
    """Which document(s) this was drawn from, by filename."""


class TriageAssessment(BaseModel):
    """Routing decision over the merged, multi-document patient record."""

    risk_level: RiskLevel
    routing_destination: str
    """Where this patient's chart should go next, e.g. 'Cardiology, same-day review'."""

    recommended_action: str
    """The single next step, phrased as an instruction."""

    red_flags: list[RedFlag]
    care_gaps: list[str]
    """Things the record implies should have happened but has no evidence of."""

    rationale: str
    """The clinical reasoning behind the risk level, in plain language."""

    confidence: float

    requires_human_review: bool
    """True whenever risk is HIGH/CRITICAL or key data was missing or low-confidence."""


# --------------------------------------------------------------------------
# JSON Schema helpers
# --------------------------------------------------------------------------

def json_schema(model: type[BaseModel]) -> dict:
    """Pydantic -> a JSON Schema the structured-outputs API accepts.

    The API requires `additionalProperties: false` on every object, which
    Pydantic does not emit by default.
    """
    schema = model.model_json_schema()
    _close_objects(schema)
    return schema


def _close_objects(node) -> None:
    if isinstance(node, dict):
        if node.get("type") == "object" or "properties" in node:
            node["additionalProperties"] = False
        for value in node.values():
            _close_objects(value)
    elif isinstance(node, list):
        for item in node:
            _close_objects(item)
