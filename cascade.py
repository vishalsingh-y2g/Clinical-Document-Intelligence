"""Two-tier extraction with a verification gate between the tiers.

Tier 1 (Haiku) extracts every document. The gate then checks each cited
source_quote against the document's own text layer in plain Python; anything
that fails goes to tier 2 (Opus). Citation checking costs nothing and does not
depend on the model's self-assessment, unlike the confidence-based escalation
used in FrugalGPT and RouteLLM.

Cost per document is roughly 5x higher on tier 2, so the gate's job is to
escalate only where a stronger model can actually help.
"""

from __future__ import annotations

import io
import re
from dataclasses import dataclass, field
from typing import Any

from schema import DocumentExtraction

# --------------------------------------------------------------------------
# Model tiers
# --------------------------------------------------------------------------

TIER_FAST = "claude-haiku-4-5"
TIER_STRONG = "claude-opus-5"

# USD per million tokens (input, output), from the public price list.
PRICING: dict[str, tuple[float, float]] = {
    "claude-haiku-4-5": (1.00, 5.00),
    "claude-opus-5": (5.00, 25.00),
    "claude-sonnet-5": (3.00, 15.00),
}

CONFIDENCE_FLOOR = 0.70
"""Fields below this are treated as unreliable and trigger escalation."""

QUOTE_VERIFICATION_FLOOR = 0.85
"""If fewer than 85% of cited quotes are found in the source text, escalate."""


def cost_usd(model: str, usage) -> float:
    """Dollar cost of one API call. Cache reads bill at ~10% of input."""
    price_in, price_out = PRICING.get(model, (0.0, 0.0))
    cached = getattr(usage, "cache_read_input_tokens", 0) or 0
    written = getattr(usage, "cache_creation_input_tokens", 0) or 0
    fresh = usage.input_tokens
    return (
        fresh * price_in
        + cached * price_in * 0.10
        + written * price_in * 1.25
        + usage.output_tokens * price_out
    ) / 1_000_000


# --------------------------------------------------------------------------
# Deterministic citation verification
# --------------------------------------------------------------------------

def normalise(text: str) -> str:
    """Collapse whitespace and case so quotes survive PDF layout artefacts."""
    return re.sub(r"\s+", " ", text).strip().lower()


def token_overlap(quote: str, source: str) -> float:
    """Fraction of the quote's tokens present in the source.

    Fallback for when an exact substring match fails. PDF text layers reorder
    table cells and drop ligatures, so a real quote can miss an `in` test while
    still being present.
    """
    q_tokens = [t for t in re.findall(r"[a-z0-9]+", quote) if len(t) > 2]
    if not q_tokens:
        return 0.0
    src_tokens = set(re.findall(r"[a-z0-9]+", source))
    return sum(1 for t in q_tokens if t in src_tokens) / len(q_tokens)


@dataclass
class QuoteCheck:
    field_name: str
    quote: str
    verified: bool
    match_type: str  # "exact" | "fuzzy" | "unverified"
    score: float


@dataclass
class VerificationReport:
    checks: list[QuoteCheck] = field(default_factory=list)
    text_layer_available: bool = True

    @property
    def total(self) -> int:
        return len(self.checks)

    @property
    def verified_count(self) -> int:
        return sum(1 for c in self.checks if c.verified)

    @property
    def rate(self) -> float:
        if not self.checks:
            return 1.0
        return self.verified_count / self.total

    @property
    def unverified(self) -> list[QuoteCheck]:
        return [c for c in self.checks if not c.verified]


def collect_quotes(extraction: DocumentExtraction) -> list[tuple[str, str]]:
    """Every (field_name, source_quote) pair the model claimed."""
    pairs = []
    for name in ("patient_name", "date_of_birth", "mrn", "sex", "chief_complaint", "allergies"):
        ev = getattr(extraction, name)
        if ev.source_quote and ev.status == "extracted":
            pairs.append((name, ev.source_quote))
    return pairs


def verify_extraction(
    extraction: DocumentExtraction, source_text: str | None
) -> VerificationReport:
    """Check every cited quote against the document's own text.

    No model call. If the document has no extractable text layer (a photograph,
    a flattened scan) we cannot verify, and say so rather than assuming pass.
    """
    if not source_text or len(source_text.strip()) < 50:
        return VerificationReport(checks=[], text_layer_available=False)

    src = normalise(source_text)
    report = VerificationReport(text_layer_available=True)

    for name, quote in collect_quotes(extraction):
        nq = normalise(quote)
        if nq and nq in src:
            report.checks.append(QuoteCheck(name, quote, True, "exact", 1.0))
            continue
        score = token_overlap(nq, src)
        if score >= 0.8:
            report.checks.append(QuoteCheck(name, quote, True, "fuzzy", score))
        else:
            report.checks.append(QuoteCheck(name, quote, False, "unverified", score))

    return report


# --------------------------------------------------------------------------
# Escalation policy
# --------------------------------------------------------------------------

IDENTITY_FIELDS = (
    "patient_name", "date_of_birth", "mrn", "sex", "chief_complaint", "allergies",
)


@dataclass
class EscalationDecision:
    escalate: bool
    reasons: list[str] = field(default_factory=list)
    review_only: list[str] = field(default_factory=list)
    """Unreliable fields that a stronger model cannot rescue, because the
    information is not in the document. These go to a human, not to Opus."""

    def __bool__(self) -> bool:
        return self.escalate


def should_escalate(
    extraction: DocumentExtraction, verification: VerificationReport
) -> EscalationDecision:
    """Decide whether the cheap tier's output is good enough to keep.

    Every rule is deterministic and inspectable. A clinical system has to be
    able to answer "why did this document get the expensive model?" in an
    audit.
    """
    reasons: list[str] = []

    if verification.text_layer_available and verification.rate < QUOTE_VERIFICATION_FLOOR:
        bad = ", ".join(c.field_name for c in verification.unverified)
        reasons.append(
            f"Only {verification.rate:.0%} of citations verified against the "
            f"source text (unverified: {bad})"
        )

    if not verification.text_layer_available:
        reasons.append(
            "No text layer to verify citations against (scanned or photographed page)"
        )

    # Self-reported confidence does NOT gate escalation. Measured on real notes,
    # it failed twice over: it fired on fields the document simply does not
    # contain. The model cites "a 23-year-old white female" as evidence for
    # date_of_birth: the quote verifies, but the value is a derivation.
    # and it is not stable run to run, so the same document escalated on one
    # pass and not the next. Escalating on it cost 3x and bought no measurable
    # quality. That is the same trap the published cascades fall into: a
    # confidently-wrong model is confidently wrong about its own confidence.
    #
    # So low confidence routes to a *human*, which is where an uncertainty a
    # bigger model cannot resolve actually belongs. Escalation fires only on
    # signals independent of the model's opinion of itself.
    low_confidence = [
        name
        for name in IDENTITY_FIELDS
        if getattr(extraction, name).status == "extracted"
        and getattr(extraction, name).confidence < CONFIDENCE_FLOOR
    ]

    illegible = [
        name
        for name in IDENTITY_FIELDS
        if getattr(extraction, name).status == "illegible"
    ]
    if illegible:
        reasons.append(f"Illegible fields need a stronger reader: {', '.join(illegible)}")

    critical_labs = [l.test_name for l in extraction.labs if l.flag == "CRITICAL"]
    if critical_labs:
        reasons.append(
            f"Critical lab value present ({', '.join(critical_labs)}), "
            "re-reading on the strong tier because the stakes are high"
        )

    low_confidence += [
        f"lab:{l.test_name}" for l in extraction.labs if l.confidence < CONFIDENCE_FLOOR
    ]

    return EscalationDecision(
        escalate=bool(reasons), reasons=reasons, review_only=low_confidence
    )


# --------------------------------------------------------------------------
# Text layer extraction (for verification only, the model reads the original)
# --------------------------------------------------------------------------

def pdf_text_layer(data: bytes) -> str | None:
    """Pull the text layer out of a PDF, purely to verify citations against.

    The model still receives the original PDF, this text is never sent to it,
    so a bad text layer degrades verification but never degrades extraction.
    """
    try:
        from pypdf import PdfReader

        reader = PdfReader(io.BytesIO(data))
        return "\n".join(page.extract_text() or "" for page in reader.pages)
    except Exception:
        return None


def source_text_for(media_type: str, data: bytes) -> str | None:
    if media_type == "application/pdf":
        return pdf_text_layer(data)
    if media_type.startswith("text/") or media_type in ("", "application/octet-stream"):
        try:
            return data.decode("utf-8", errors="replace")
        except Exception:
            return None
    return None  # images have no text layer


# --------------------------------------------------------------------------
# Result container
# --------------------------------------------------------------------------

@dataclass
class CascadeResult:
    extraction: DocumentExtraction
    tier_used: str
    escalated: bool
    escalation: EscalationDecision
    verification: VerificationReport
    verification_after: VerificationReport | None
    actual_cost: float
    baseline_cost: float
    """What this document would have cost on the strong tier alone."""

    fast_cost: float
    strong_cost: float

    @property
    def saving(self) -> float:
        return self.baseline_cost - self.actual_cost

    @property
    def saving_pct(self) -> float:
        if self.baseline_cost <= 0:
            return 0.0
        return self.saving / self.baseline_cost
