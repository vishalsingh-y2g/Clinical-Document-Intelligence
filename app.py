"""
Streamlit UI for the Clinical Document Intelligence Hub.

Upload clinical documents (PDF, image, or text), get a structured patient
summary card, confidence-scored field extraction, and a triage routing
decision.

Run with:  streamlit run app.py
"""

from __future__ import annotations

import os
import time
from pathlib import Path

import anthropic
import pandas as pd
import streamlit as st

from cascade import TIER_FAST, TIER_STRONG, cost_usd
from extractor import (
    PatientRecord,
    RefusalError,
    SourceDocument,
    assess_triage,
    compare_patients,
    extract_with_cascade,
    guess_media_type,
    merge_records,
)

SAMPLE_DIR = Path(__file__).parent / "Clinical_Synthetic_Document_Batch"

st.set_page_config(
    page_title="Clinical Document Intelligence Hub",
    page_icon="+",
    layout="wide",
)

st.markdown(
    """
    <style>
      .risk-banner {
        padding: 1rem 1.25rem; border-radius: 10px; margin-bottom: 1rem;
        border-left: 6px solid; font-size: 0.95rem;
      }
      .risk-CRITICAL { background:#3b0d10; border-color:#e5484d; color:#ffd7d9; }
      .risk-HIGH     { background:#3a1e0b; border-color:#f76b15; color:#ffe0c2; }
      .risk-MODERATE { background:#3a3208; border-color:#f5d90a; color:#fff5c2; }
      .risk-LOW      { background:#0d2818; border-color:#30a46c; color:#c8f0d8; }
      @media (prefers-color-scheme: light) {
        .risk-CRITICAL { background:#ffefef; color:#7a0d13; }
        .risk-HIGH     { background:#fff3e8; color:#7a3a06; }
        .risk-MODERATE { background:#fffbe0; color:#6b5900; }
        .risk-LOW      { background:#e9f7ef; color:#125c33; }
      }
      .risk-banner .lvl { font-weight:700; letter-spacing:.06em; font-size:.78rem; }
      .risk-banner .act { font-size:1.15rem; font-weight:600; margin:.25rem 0 .35rem; }
      .chip {
        display:inline-block; padding:.12rem .55rem; border-radius:999px;
        font-size:.72rem; font-weight:600; margin-right:.35rem;
      }
      .chip-HIGH, .chip-CRITICAL { background:#e5484d22; color:#e5484d; }
      .chip-LOW  { background:#f76b1522; color:#f76b15; }
      .chip-NORMAL { background:#30a46c22; color:#30a46c; }
      .chip-UNKNOWN { background:#8884; color:#888; }
      .quote {
        font-size:.8rem; opacity:.7; font-style:italic;
        border-left:2px solid #8886; padding-left:.6rem; margin-top:.2rem;
      }
    </style>
    """,
    unsafe_allow_html=True,
)


# --------------------------------------------------------------------------
# Sidebar
# --------------------------------------------------------------------------

with st.sidebar:
    st.markdown("### Clinical Document Intelligence Hub")
    st.caption("Document review support for clinical and administrative teams")

    api_key = st.text_input(
        "Anthropic API key",
        type="password",
        value=os.environ.get("ANTHROPIC_API_KEY", ""),
        help="Read from ANTHROPIC_API_KEY if set. Never stored.",
    )

    st.divider()
    st.caption(
        "**Decision support only.** Every output is for clinician review, "
        "not autonomous action. Demo data is fully synthetic."
    )

    # Engineering controls live behind a toggle. A clinician has no reason to
    # choose a model tier or a reasoning depth, those are our problem, not
    # theirs. Defaults below are what the clinical view always uses.
    st.divider()
    dev_mode = st.toggle(
        "Technical view",
        value=False,
        help="Model routing, processing cost, and per-document extraction audit. "
        "For the engineering team, not for clinical users.",
    )

    routing_mode, force_tier = "Cascade (recommended)", None
    extraction_effort, triage_effort = "medium", "high"

    if dev_mode:
        st.markdown("**Model routing**")
        routing_mode = st.radio(
            "Routing mode",
            options=[
                "Cascade (recommended)",
                f"Always {TIER_FAST}",
                f"Always {TIER_STRONG}",
            ],
            label_visibility="collapsed",
            help="Cascade extracts on the cheap tier, verifies citations against "
            "the document text in code, and escalates only what fails the gate. "
            "The 'Always' modes are the single-tier baselines it is measured against.",
        )
        force_tier = {
            f"Always {TIER_FAST}": TIER_FAST,
            f"Always {TIER_STRONG}": TIER_STRONG,
        }.get(routing_mode)

        extraction_effort = st.select_slider(
            "Extraction depth", options=["low", "medium", "high"], value="medium",
            help="Ignored on Haiku, which has no effort control.",
        )
        triage_effort = st.select_slider(
            "Triage reasoning depth", options=["medium", "high", "xhigh"], value="high",
        )


# --------------------------------------------------------------------------
# Rendering helpers
# --------------------------------------------------------------------------

def confidence_label(c: float) -> str:
    """Colour token for a confidence score, matching the CSS classes above."""
    if c >= 0.9:
        return "high"
    if c >= 0.7:
        return "medium"
    return "low"


def render_evidence(label: str, ev) -> None:
    """One extracted field with its confidence and source quote."""
    if ev.status == "missing":
        st.markdown(f"**{label}**  \n:red[- not provided in document -]")
        return
    if ev.status == "illegible":
        st.markdown(f"**{label}**  \n:orange[- present but illegible -]")
        return

    st.markdown(
        f"**{label}**  \n{ev.value}  "
        f"<span style='opacity:.6;font-size:.78rem'>"
        f"{ev.confidence:.0%} confidence ({confidence_label(ev.confidence)})</span>",
        unsafe_allow_html=True,
    )
    if ev.source_quote:
        st.markdown(
            f"<div class='quote'>&ldquo;{ev.source_quote}&rdquo;</div>",
            unsafe_allow_html=True,
        )


def record_to_csv(record: PatientRecord, triage) -> str:
    """Flatten a patient record into one spreadsheet-friendly table.

    The JSON export preserves structure for another system to consume. This is
    for the human who is going to open it in Excel, filter the Section column,
    and work down the abnormal labs, so everything lands in one flat sheet
    with a consistent shape rather than several nested ones.
    """
    rows: list[dict[str, str]] = []

    def add(section, item, value, detail="", confidence="", source=""):
        rows.append({
            "Section": section,
            "Item": item,
            "Value": value,
            "Detail": detail,
            "Confidence": confidence,
            "Source document": source,
        })

    add("Patient", "Name", record.name)
    add("Patient", "MRN", record.mrn)
    add("Patient", "Documents reviewed", str(len(record.documents)),
        ", ".join(record.filenames))

    add("Triage", "Risk level", triage.risk_level)
    add("Triage", "Route to", triage.routing_destination)
    add("Triage", "Recommended action", triage.recommended_action)
    add("Triage", "Requires human review", "yes" if triage.requires_human_review else "no")
    add("Triage", "Rationale", triage.rationale)

    for f in triage.red_flags:
        add("Red flag", f.finding, f.severity, f.why_it_matters,
            source=", ".join(f.source_documents))
    for gap in triage.care_gaps:
        add("Care gap", gap, "")

    for filename, ex in record.documents:
        for name, label in [
            ("patient_name", "Patient name"), ("date_of_birth", "Date of birth"),
            ("mrn", "MRN"), ("sex", "Sex"),
            ("chief_complaint", "Chief complaint"), ("allergies", "Allergies"),
        ]:
            ev = getattr(ex, name)
            value = ev.value if ev.status == "extracted" else f"[{ev.status}]"
            add("Extracted field", label, value, ev.source_quote,
                f"{ev.confidence:.0%}", filename)

        for lab in ex.labs:
            add("Lab", lab.test_name, f"{lab.value} {lab.unit}".strip(),
                f"{lab.flag} | ref {lab.reference_range or 'n/a'}"
                + (f" | {lab.clinical_significance}" if lab.clinical_significance else ""),
                f"{lab.confidence:.0%}", filename)

        for med in ex.medications:
            add("Medication", med.name, f"{med.dose} {med.frequency}".strip(),
                f"{med.change}" + (f" | {med.notes}" if med.notes else ""),
                source=filename)

        for dx in ex.diagnoses:
            add("Diagnosis", dx.description, dx.category, dx.icd10_hint,
                source=filename)

        for action in ex.follow_up_actions:
            add("Follow-up", action, "", source=filename)

        for missing in ex.data_quality.missing_fields:
            add("Data quality", missing, "MISSING",
                "Field present on the document but left blank", source=filename)
        for bad in ex.data_quality.illegible_fields:
            add("Data quality", bad, "ILLEGIBLE",
                "Present but not readable", source=filename)

    return pd.DataFrame(rows).to_csv(index=False)


def render_risk_banner(triage) -> None:
    flags = len(triage.red_flags)
    st.markdown(
        f"""
        <div class="risk-banner risk-{triage.risk_level}">
          <div class="lvl">RISK: {triage.risk_level}
            &nbsp;|&nbsp; {flags} red flag{'s' if flags != 1 else ''}
            &nbsp;|&nbsp; confidence {triage.confidence:.0%}</div>
          <div class="act">{triage.recommended_action}</div>
          <div>-> Route to: <strong>{triage.routing_destination}</strong>
          {'&nbsp;|&nbsp; <strong>human review required</strong>' if triage.requires_human_review else ''}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_labs(record: PatientRecord) -> None:
    labs = record.all_labs
    if not labs:
        st.caption("No lab results in this document set.")
        return

    rows = []
    for filename, lab in labs:
        rows.append(
            {
                "Flag": lab.flag,
                "Test": lab.test_name,
                "Result": f"{lab.value} {lab.unit or ''}".strip(),
                "Reference": lab.reference_range or "-",
                "Why it matters": lab.clinical_significance or "",
                "Source": filename,
            }
        )
    df = pd.DataFrame(rows)

    def highlight(row):
        colours = {
            "CRITICAL": "background-color: rgba(229,72,77,.22)",
            "HIGH": "background-color: rgba(229,72,77,.12)",
            "LOW": "background-color: rgba(247,107,21,.12)",
        }
        return [colours.get(row["Flag"], "")] * len(row)

    st.dataframe(
        df.style.apply(highlight, axis=1),
        use_container_width=True,
        hide_index=True,
    )


def render_patient(record: PatientRecord, triage) -> None:
    st.subheader(f"{record.name}")
    st.caption(
        f"MRN {record.mrn} | {len(record.documents)} document(s): "
        f"{', '.join(record.filenames)}"
    )

    render_risk_banner(triage)

    # --- Summary card ---------------------------------------------------
    identity_doc = record.documents[0][1]
    cols = st.columns(4)
    with cols[0]:
        render_evidence("Patient name", identity_doc.patient_name)
    with cols[1]:
        render_evidence("Date of birth", identity_doc.date_of_birth)
    with cols[2]:
        render_evidence("MRN", identity_doc.mrn)
    with cols[3]:
        render_evidence("Sex", identity_doc.sex)

    st.markdown("")
    c1, c2 = st.columns([3, 2])

    with c1:
        st.markdown("#### Clinical reasoning")
        st.markdown(triage.rationale)

        if triage.red_flags:
            st.markdown("#### Red flags")
            for rf in triage.red_flags:
                st.markdown(
                    f"<span class='chip chip-{rf.severity}'>{rf.severity}</span>"
                    f"**{rf.finding}**",
                    unsafe_allow_html=True,
                )
                st.markdown(
                    f"<div style='margin:-.4rem 0 .7rem 0;opacity:.8;font-size:.88rem'>"
                    f"{rf.why_it_matters}"
                    f"<br><span style='opacity:.6;font-size:.78rem'>"
                    f"source: {', '.join(rf.source_documents)}</span></div>",
                    unsafe_allow_html=True,
                )

        if triage.care_gaps:
            st.markdown("#### Care gaps")
            for gap in triage.care_gaps:
                st.markdown(f"- {gap}")

    with c2:
        st.markdown("#### Data quality")
        missing = record.missing_fields
        low_conf = record.low_confidence_fields
        if not missing and not low_conf:
            st.success("All expected fields captured with high confidence.")
        for filename, label in missing:
            st.warning(f"**Missing:** {label}  \n`{filename}`")
        for filename, label in low_conf:
            st.info(f"**Low confidence:** {label}  \n`{filename}`")

        st.markdown("#### Per-document summary")
        for filename, ex in record.documents:
            with st.expander(f"{ex.document_type.replace('_', ' ').title()}, {filename}"):
                st.caption(
                    f"{ex.document_date or 'undated'} | "
                    f"{ex.authoring_clinician or 'author not stated'}"
                )
                st.markdown(ex.narrative_summary)

    # --- Detail tabs ----------------------------------------------------
    st.markdown("")
    t1, t2, t3, t4 = st.tabs(["Labs", "Medications", "Diagnoses", "Follow-up"])

    with t1:
        abnormal = record.abnormal_labs
        if abnormal:
            st.caption(
                f"{len(abnormal)} of {len(record.all_labs)} results outside "
                "reference range."
            )
        render_labs(record)

    with t2:
        meds = record.all_medications
        if meds:
            st.dataframe(
                pd.DataFrame(
                    [
                        {
                            "Medication": m.name,
                            "Dose": m.dose or "-",
                            "Frequency": m.frequency or "-",
                            "Change": m.change,
                            "Notes": m.notes or "",
                            "Source": fn,
                        }
                        for fn, m in meds
                    ]
                ),
                use_container_width=True,
                hide_index=True,
            )
        else:
            st.caption("No medications recorded.")

    with t3:
        dxs = record.all_diagnoses
        if dxs:
            st.dataframe(
                pd.DataFrame(
                    [
                        {
                            "Diagnosis": d.description,
                            "Category": d.category,
                            "ICD-10 (advisory)": d.icd10_hint or "-",
                            "Source": fn,
                        }
                        for fn, d in dxs
                    ]
                ),
                use_container_width=True,
                hide_index=True,
            )
        else:
            st.caption("No diagnoses recorded.")

    with t4:
        actions = [
            (fn, a) for fn, ex in record.documents for a in ex.follow_up_actions
        ]
        if actions:
            for fn, a in actions:
                st.markdown(f"- {a}  <span style='opacity:.5;font-size:.75rem'>({fn})</span>",
                            unsafe_allow_html=True)
        else:
            st.caption("No follow-up actions recorded.")

    d1, d2, _ = st.columns([1.15, 1.15, 2.7])
    slug = (record.mrn or "record").replace("/", "-")
    d1.download_button(
        "Download as CSV (Excel)",
        data=record_to_csv(record, triage),
        file_name=f"{slug}_summary.csv",
        mime="text/csv",
        use_container_width=True,
        help="One flat sheet, patient, triage decision, red flags, labs, "
        "medications, diagnoses and data-quality gaps. Filter the Section column.",
        key=f"csv_{slug}_{id(record)}",
    )
    d2.download_button(
        "Download as JSON",
        data=record.to_json(),
        file_name=f"{slug}_structured.json",
        mime="application/json",
        use_container_width=True,
        help="Full nested record, for loading into another system.",
        key=f"json_{slug}_{id(record)}",
    )


# --------------------------------------------------------------------------
# Input
# --------------------------------------------------------------------------

st.title("Clinical Document Intelligence Hub")
st.markdown(
    "Upload a patient's documents to get a single reviewable summary: what is "
    "wrong, what needs attention first, and what the record is missing."
)

uploaded = st.file_uploader(
    "Clinical documents",
    type=["pdf", "png", "jpg", "jpeg", "txt", "md"],
    accept_multiple_files=True,
    help="Intake forms, physician notes, lab reports, discharge summaries. "
    "Scans and phone photographs work as well as digital PDFs. Upload every "
    "document for a patient together, findings that matter often only show up "
    "when two documents are read side by side.",
)

sample_files: list[Path] = []
if SAMPLE_DIR.exists():
    with st.expander("...or load a synthetic sample batch"):
        available = sorted(SAMPLE_DIR.glob("pdfs/*.pdf")) + sorted(
            SAMPLE_DIR.glob("images/*.png")
        )
        labels = {p.name: p for p in available}
        picked = st.multiselect(
            "Sample documents (100% synthetic, no real PHI)",
            options=list(labels),
            default=[
                n
                for n in labels
                if n.startswith("A") and not n.endswith("_SCANNED.png")
            ],
        )
        sample_files = [labels[n] for n in picked]

run = st.button("Process documents", type="primary", use_container_width=True)


# --------------------------------------------------------------------------
# Pipeline
# --------------------------------------------------------------------------

if run:
    docs: list[SourceDocument] = []
    for f in uploaded or []:
        docs.append(
            SourceDocument(
                filename=f.name,
                data=f.getvalue(),
                media_type=f.type or guess_media_type(f.name),
            )
        )
    for p in sample_files:
        docs.append(
            SourceDocument(
                filename=p.name, data=p.read_bytes(), media_type=guess_media_type(p.name)
            )
        )

    if not api_key:
        st.error("Add an Anthropic API key in the sidebar to run extraction.")
    elif not docs:
        st.error("Upload at least one document, or pick some from the sample batch.")
    else:
        client = anthropic.Anthropic(api_key=api_key)
        started = time.time()
        extractions = []
        cascade_results = {}
        triage_cost = 0.0

        progress = st.progress(0.0, text="Starting...")
        try:
            for i, doc in enumerate(docs):
                progress.progress(
                    i / (len(docs) + 1),
                    text=f"Reading {doc.filename}...",
                )
                result = extract_with_cascade(
                    client,
                    doc,
                    fast_effort=extraction_effort,
                    strong_effort=extraction_effort,
                    force_tier=force_tier,
                )
                if result.escalated:
                    progress.progress(
                        (i + 0.5) / (len(docs) + 1),
                        text=f"{doc.filename} is hard to read, taking a closer look...",
                    )
                extractions.append((doc.filename, result.extraction))
                cascade_results[doc.filename] = result

            progress.progress(
                len(docs) / (len(docs) + 1),
                text="Combining documents and assessing clinical risk...",
            )
            records = merge_records(extractions)

            results = []
            for record in records:
                triage, u = assess_triage(client, record, effort=triage_effort)
                triage_cost += cost_usd(TIER_STRONG, u)
                results.append((record, triage))

            progress.progress(1.0, text="Done")
            progress.empty()

            st.session_state["results"] = results
            st.session_state["cascade"] = cascade_results
            st.session_state["stats"] = {
                "elapsed": time.time() - started,
                "docs": len(docs),
                "extraction_cost": sum(r.actual_cost for r in cascade_results.values()),
                "baseline_cost": sum(r.baseline_cost for r in cascade_results.values()),
                "triage_cost": triage_cost,
                "escalated": sum(1 for r in cascade_results.values() if r.escalated),
                "mode": routing_mode,
            }

        except RefusalError as e:
            progress.empty()
            st.error(str(e))
        except anthropic.AuthenticationError:
            progress.empty()
            st.error("Invalid API key.")
        except anthropic.RateLimitError:
            progress.empty()
            st.error("Rate limited by the API. Wait a moment and try again.")
        except anthropic.APIError as e:
            progress.empty()
            st.error(f"API error: {e}")


# --------------------------------------------------------------------------
# Output
# --------------------------------------------------------------------------

results = st.session_state.get("results")

if results:
    stats = st.session_state.get("stats", {})
    cascade_results = st.session_state.get("cascade", {})

    # --- Clinical header: what a reviewer needs to know first --------------
    n_docs = stats.get("docs", 0)
    urgent = [t for _, t in results if t.risk_level in ("CRITICAL", "HIGH")]
    needs_review = [t for _, t in results if t.requires_human_review]
    flagged_fields = sum(len(r.missing_fields) for r, _ in results)

    st.success(
        f"Reviewed {n_docs} document(s) across {len(results)} patient record(s) "
        f"in {stats.get('elapsed', 0):.0f}s."
    )

    c1, c2, c3 = st.columns(3)
    c1.metric("Needing urgent attention", f"{len(urgent)} of {len(results)}")
    c2.metric("Flagged for clinician review", len(needs_review))
    c3.metric(
        "Incomplete fields found",
        flagged_fields,
        help="Fields the source documents left blank or unreadable.",
    )

    # Provenance, phrased as a trust statement rather than a metric.
    verified_docs = [
        r for r in cascade_results.values() if r.verification.text_layer_available
    ]
    total_checks = sum(r.verification.total for r in verified_docs)
    total_ok = sum(r.verification.verified_count for r in verified_docs)
    if total_checks and total_ok == total_checks:
        st.caption(
            "Every extracted field below was traced back to wording that "
            "appears in the source document. Nothing was inferred."
        )
    elif total_checks:
        st.warning(
            f"{total_checks - total_ok} extracted field(s) could not be traced to "
            "wording in the source document, verify these against the original "
            "before acting on them."
        )

    # --- Engineering detail: opt-in only -----------------------------------
    if dev_mode:
        actual = stats.get("extraction_cost", 0.0)
        baseline = stats.get("baseline_cost", 0.0)
        saving_pct = (baseline - actual) / baseline if baseline else 0.0
        with st.expander("Technical: model routing and processing cost", expanded=True):
            m1, m2, m3, m4 = st.columns(4)
            m1.metric("Extraction cost", f"${actual:.4f}")
            m2.metric(
                "vs strong tier only",
                f"${baseline:.4f}",
                delta=f"-{saving_pct:.0%}" if saving_pct > 0 else "0%",
                delta_color="inverse",
            )
            m3.metric("Escalated", f"{stats.get('escalated', 0)}/{n_docs or 1}")
            m4.metric("Triage cost", f"${stats.get('triage_cost', 0.0):.4f}")

            if total_checks:
                st.caption(
                    f"Citation verification: {total_ok}/{total_checks} quoted fields "
                    f"({total_ok / total_checks:.0%}) matched the source text layer, "
                    "checked in code, no model call."
                )

            for filename, r in cascade_results.items():
                badge = "fast tier" if not r.escalated else "ESCALATED"
                st.markdown(
                    f"**{filename}**, {badge} | `{r.tier_used}` | ${r.actual_cost:.4f}"
                )
                if r.verification.text_layer_available:
                    st.caption(
                        f"citations verified {r.verification.verified_count}"
                        f"/{r.verification.total} ({r.verification.rate:.0%})"
                    )
                else:
                    st.caption("no text layer to verify citations against")
                for reason in r.escalation.reasons:
                    st.markdown(f"&nbsp;&nbsp;-> _{reason}_", unsafe_allow_html=True)
                if r.escalation.review_only:
                    st.caption(
                        "flagged for human review (a stronger model cannot resolve "
                        f"these): {', '.join(r.escalation.review_only)}"
                    )

    # Highest risk first, this is a work queue, not a filing cabinet.
    order = {"CRITICAL": 0, "HIGH": 1, "MODERATE": 2, "LOW": 3}
    results = sorted(results, key=lambda r: order.get(r[1].risk_level, 9))

    if len(results) > 1:
        st.markdown("### Patient queue")
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "Risk": t.risk_level,
                        "Patient": r.name,
                        "MRN": r.mrn,
                        "Route to": t.routing_destination,
                        "Red flags": len(t.red_flags),
                        "Docs": len(r.documents),
                        "Review needed": "yes" if t.requires_human_review else "no",
                    }
                    for r, t in results
                ]
            ),
            use_container_width=True,
            hide_index=True,
        )

        if st.button("Compare these patients"):
            with st.spinner("Comparing..."):
                client = anthropic.Anthropic(api_key=api_key)
                st.session_state["comparison"] = compare_patients(
                    client, [r for r, _ in results], effort=extraction_effort
                )

        if st.session_state.get("comparison"):
            st.info(st.session_state["comparison"])

    st.divider()

    for record, triage in results:
        render_patient(record, triage)
        st.divider()
