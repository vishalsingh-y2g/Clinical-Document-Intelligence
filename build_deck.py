"""
Generates the five-slide summary deck required by the brief.

    .venv/bin/python build_deck.py

Output: Clinical_Document_Intelligence_Hub_Deck.pptx (16:9, fully editable -
the architecture diagram is native PowerPoint shapes, not a flattened image,
so boxes and arrows can be moved).

Slide titles and order are fixed by the brief and must not change.
"""

from __future__ import annotations

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Emu, Inches, Pt

NAVY = RGBColor(0x1A, 0x36, 0x5D)
INK = RGBColor(0x1A, 0x20, 0x2C)
GREY = RGBColor(0x5A, 0x67, 0x80)
LIGHT = RGBColor(0xE2, 0xE8, 0xF0)
GREEN = RGBColor(0x2F, 0x85, 0x5A)
RED = RGBColor(0xB0, 0x00, 0x20)
AMBER = RGBColor(0xB7, 0x62, 0x00)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
PAPER = RGBColor(0xF7, 0xF9, 0xFC)

W, H = Inches(13.333), Inches(7.5)


def blank(prs):
    return prs.slides.add_slide(prs.slide_layouts[6])


def textbox(slide, x, y, w, h, align=PP_ALIGN.LEFT):
    tb = slide.shapes.add_textbox(x, y, w, h)
    tf = tb.text_frame
    tf.word_wrap = True
    tf.paragraphs[0].alignment = align
    return tf


def para(tf, text, size=14, bold=False, color=INK, space_after=6, first=False,
         italic=False, font="Calibri"):
    p = tf.paragraphs[0] if first else tf.add_paragraph()
    p.space_after = Pt(space_after)
    run = p.add_run()
    run.text = text
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.italic = italic
    run.font.color.rgb = color
    run.font.name = font
    return p


def slide_header(slide, number, title, subtitle=""):
    """Navy band with the slide number and the brief's fixed title."""
    band = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, W, Inches(1.15))
    band.fill.solid()
    band.fill.fore_color.rgb = NAVY
    band.line.fill.background()
    band.shadow.inherit = False

    tf = textbox(slide, Inches(0.55), Inches(0.16), Inches(11.5), Inches(0.9))
    para(tf, f"{number}  |  {title}", size=23, bold=True, color=WHITE,
         space_after=2, first=True)
    if subtitle:
        para(tf, subtitle, size=12.5, color=RGBColor(0xBF, 0xD2, 0xE8), space_after=0)


def box(slide, x, y, w, h, text, fill, line=None, size=11.5, bold=False,
        color=INK, shape=MSO_SHAPE.ROUNDED_RECTANGLE):
    sh = slide.shapes.add_shape(shape, x, y, w, h)
    sh.fill.solid()
    sh.fill.fore_color.rgb = fill
    if line is None:
        sh.line.fill.background()
    else:
        sh.line.color.rgb = line
        sh.line.width = Pt(1.25)
    sh.shadow.inherit = False
    tf = sh.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    tf.margin_left = tf.margin_right = Inches(0.08)
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    for i, line_text in enumerate(text.split("\n")):
        if i:
            p = tf.add_paragraph()
            p.alignment = PP_ALIGN.CENTER
        r = p.add_run()
        r.text = line_text
        r.font.size = Pt(size if i == 0 else size - 1.5)
        r.font.bold = bold and i == 0
        r.font.color.rgb = color if i == 0 else GREY
        r.font.name = "Calibri"
    return sh


def arrow(slide, x1, y1, x2, y2, color=NAVY, width=2.0):
    """Straight connector with a real arrowhead on the far end."""
    c = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, x1, y1, x2, y2)
    c.line.color.rgb = color
    c.line.width = Pt(width)
    ln = c.line._get_or_add_ln()
    ln.append(ln.makeelement(qn("a:tailEnd"),
                             {"type": "triangle", "w": "med", "len": "med"}))
    return c


def plain_line(slide, x1, y1, x2, y2, color=NAVY, width=2.0):
    """Connector with no arrowhead, for the first leg of an L-shaped route."""
    c = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, x1, y1, x2, y2)
    c.line.color.rgb = color
    c.line.width = Pt(width)
    return c


def stat(slide, x, y, w, value, label, color=NAVY):
    tf = textbox(slide, x, y, w, Inches(1.0), align=PP_ALIGN.CENTER)
    para(tf, value, size=30, bold=True, color=color, space_after=0,
         first=True).alignment = PP_ALIGN.CENTER
    para(tf, label, size=11, color=GREY, space_after=0).alignment = PP_ALIGN.CENTER


def footer(slide, text):
    tf = textbox(slide, Inches(0.55), Inches(6.95), Inches(12.2), Inches(0.4))
    para(tf, text, size=9.5, color=GREY, space_after=0, first=True, italic=True)


# ==========================================================================
# Slide 1, Problem understanding and objective
# ==========================================================================

def slide1(prs):
    s = blank(prs)
    slide_header(s, "1", "PROBLEM UNDERSTANDING AND OBJECTIVE",
                 "Clinical Document Intelligence Hub")

    tf = textbox(s, Inches(0.55), Inches(1.45), Inches(6.1), Inches(4.6))
    para(tf, "The problem", size=16, bold=True, color=NAVY, space_after=8, first=True)
    para(tf, "Clinical and administrative staff at a mid-size provider read "
             "intake forms, physician notes, lab reports and discharge summaries "
             "by hand to pull out the same handful of facts. It is slow, it is "
             "inconsistent between reviewers, and it is where errors enter the "
             "record.", size=13, color=INK, space_after=14)

    para(tf, "What actually makes it hard", size=16, bold=True, color=NAVY,
         space_after=8)
    for head, body in [
        ("The signal is between documents.",
         " An abnormal lab means little until you read it beside the discharge "
         "medication list."),
        ("A blank field is a clinical finding.",
         " A missing emergency contact is not noise to be filled in. It is a "
         "gap that blocks care."),
        ("Unverifiable output is unusable.",
         " A clinician who cannot check a value against the source will not act "
         "on it, so accuracy alone is not enough."),
    ]:
        p = tf.add_paragraph()
        p.space_after = Pt(7)
        r = p.add_run(); r.text = "- " + head
        r.font.size = Pt(13); r.font.bold = True; r.font.color.rgb = INK
        r.font.name = "Calibri"
        r2 = p.add_run(); r2.text = body
        r2.font.size = Pt(13); r2.font.color.rgb = GREY; r2.font.name = "Calibri"

    panel = box(s, Inches(7.0), Inches(1.45), Inches(5.78), Inches(2.55), "",
                PAPER, line=LIGHT)
    tf2 = panel.text_frame
    tf2.margin_left = tf2.margin_top = Inches(0.22)
    tf2.vertical_anchor = MSO_ANCHOR.TOP
    para(tf2, "Objective", size=16, bold=True, color=NAVY, space_after=8,
         first=True).alignment = PP_ALIGN.LEFT
    p = para(tf2, "Turn a patient's fragmented documents into one decision-ready "
                  "summary: structured data, a risk flag, and a routed next "
                  "step that a clinician can verify in seconds and act on.",
             size=13, color=INK, space_after=10)
    p.alignment = PP_ALIGN.LEFT
    p = para(tf2, "Decision support, not autonomy. Every output is built to be "
                  "reviewed, never to act on its own.",
             size=12, color=GREEN, space_after=0, bold=True)
    p.alignment = PP_ALIGN.LEFT

    tf3 = textbox(s, Inches(7.0), Inches(4.25), Inches(5.78), Inches(2.4))
    para(tf3, "Success criteria we set", size=16, bold=True, color=NAVY,
         space_after=8, first=True)
    for t in [
        "Every extracted value traceable to its source wording",
        "Missing and unreadable fields surfaced, never guessed",
        "Findings that span documents, not just per-document facts",
        "A per-page cost a hospital could absorb at real volume",
    ]:
        para(tf3, "- " + t, size=12.5, color=INK, space_after=6)

    footer(s, "Prototype. Decision support only. Not a medical device; not validated for clinical use.")


# ==========================================================================
# Slide 2, Solution architecture and design flow
# ==========================================================================

def slide2(prs):
    s = blank(prs)
    slide_header(s, "2", "SOLUTION ARCHITECTURE AND DESIGN FLOW",
                 "One left-to-right path. Only documents that fail the gate take "
                 "the lower branch.")

    # Main path -------------------------------------------------------------
    y = Inches(1.95)
    bh = Inches(0.95)
    mid = y + Inches(0.475)

    box(s, Inches(0.45), y, Inches(1.40), bh,
        "DOCUMENTS\nPDF | image | text", PAPER, line=LIGHT, bold=True, size=10.5)
    box(s, Inches(2.05), y, Inches(1.95), bh,
        "1. EXTRACT\nHaiku 4.5 | $1/$5 per MTok", RGBColor(0xE6, 0xF2, 0xEA),
        line=GREEN, bold=True, size=10.5)
    box(s, Inches(4.20), y, Inches(2.05), bh,
        "2. VERIFY\nplain Python | no model | $0", RGBColor(0xFF, 0xF4, 0xE0),
        line=AMBER, bold=True, size=10.5)
    box(s, Inches(7.45), y, Inches(1.55), bh,
        "3. MERGE\nPython | by MRN", PAPER, line=LIGHT, bold=True, size=10.5)
    box(s, Inches(9.20), y, Inches(1.85), bh,
        "4. TRIAGE\nOpus 5 | always", RGBColor(0xFC, 0xE8, 0xEA),
        line=RED, bold=True, size=10.5)
    box(s, Inches(11.25), y, Inches(1.65), bh,
        "SUMMARY CARD\nclinician reviews", PAPER, line=NAVY, bold=True, size=10.5)

    arrow(s, Inches(1.85), mid, Inches(2.05), mid)
    arrow(s, Inches(4.00), mid, Inches(4.20), mid)
    arrow(s, Inches(6.25), mid, Inches(7.45), mid, GREEN, 2.5)   # pass
    arrow(s, Inches(9.00), mid, Inches(9.20), mid)
    arrow(s, Inches(11.05), mid, Inches(11.25), mid)

    tf = textbox(s, Inches(6.25), y - Inches(0.44), Inches(1.20), Inches(0.42),
                 align=PP_ALIGN.CENTER)
    para(tf, "PASS", size=11, bold=True, color=GREEN, space_after=0,
         first=True).alignment = PP_ALIGN.CENTER
    para(tf, "83% of docs", size=9, color=GREEN, space_after=0
         ).alignment = PP_ALIGN.CENTER

    # Escalation branch -----------------------------------------------------
    by = Inches(3.85)
    bmid = by + Inches(0.425)
    box(s, Inches(4.10), by, Inches(2.30), Inches(0.85),
        "ESCALATE\nOpus 5 | $5/$25 per MTok", RGBColor(0xFC, 0xE8, 0xEA),
        line=RED, bold=True, size=10.5)

    arrow(s, Inches(5.22), y + bh, Inches(5.22), by, RED, 2.5)   # gate -> escalate
    tf = textbox(s, Inches(5.32), y + bh + Inches(0.06), Inches(0.95), Inches(0.5))
    para(tf, "FAIL", size=11, bold=True, color=RED, space_after=0, first=True)
    para(tf, "17% of docs", size=9, color=RED, space_after=0)

    # rejoin: right out of ESCALATE, then up into MERGE
    plain_line(s, Inches(6.40), bmid, Inches(8.22), bmid, RED, 2.5)
    arrow(s, Inches(8.22), bmid, Inches(8.22), y + bh, RED, 2.5)

    tf = textbox(s, Inches(6.50), bmid + Inches(0.04), Inches(1.85), Inches(0.32))
    para(tf, "re-read, then rejoins", size=9, italic=True, color=RED,
         space_after=0, first=True)

    # Notes -----------------------------------------------------------------
    tf = textbox(s, Inches(0.45), Inches(5.15), Inches(6.1), Inches(1.75))
    para(tf, "What step 2 checks (no model call)", size=13, bold=True,
         color=NAVY, space_after=6, first=True)
    for t in ["Does every source_quote appear in the document's text layer?",
              "Is this a scan with no text layer to check against?",
              "Any field marked illegible, or any CRITICAL lab value?"]:
        para(tf, "-  " + t, size=11.5, color=INK, space_after=3)
    para(tf, "Every rule is deterministic, so an audit can always answer why a "
             "document was escalated.", size=10.5, italic=True, color=GREY,
         space_after=0)

    tf = textbox(s, Inches(6.95), Inches(5.15), Inches(5.95), Inches(1.75))
    para(tf, "Why step 4 never uses the cheap tier", size=13, bold=True,
         color=NAVY, space_after=6, first=True)
    para(tf, "Extraction fails by inventing a value, which citation checking "
             "catches. Triage fails by weighing real findings wrongly, which no "
             "string match catches and which is where being wrong reaches the "
             "patient. So extraction is cost-optimised and triage is not.",
         size=11.5, color=GREY, space_after=0)


# ==========================================================================
# Slide 3, Implementation highlights
# ==========================================================================

def slide3(prs):
    s = blank(prs)
    slide_header(s, "3", "IMPLEMENTATION HIGHLIGHTS",
                 "Hallucination detection as a string-matching problem")

    tf = textbox(s, Inches(0.55), Inches(1.4), Inches(6.35), Inches(1.5))
    para(tf, "The schema forces a verbatim citation on every field",
         size=15, bold=True, color=NAVY, space_after=6, first=True)
    para(tf, "Structured outputs constrain generation to a JSON Schema, so there "
             "is no parsing, no regex, no retry loop. Requiring a source_quote on "
             "every field turns hallucination detection into something code can "
             "check, for free, deterministically, with no second model call.",
         size=12.5, color=INK, space_after=0)

    code = box(s, Inches(0.55), Inches(2.95), Inches(6.35), Inches(1.75), "",
               RGBColor(0x1A, 0x20, 0x2C))
    ctf = code.text_frame
    ctf.margin_left = ctf.margin_top = Inches(0.2)
    ctf.vertical_anchor = MSO_ANCHOR.TOP
    lines = [
        ("# every field carries a verbatim quote", RGBColor(0x7A, 0x8A, 0xA0)),
        ('if normalise(quote) not in normalise(pdf_text):', RGBColor(0xE8, 0xEE, 0xF6)),
        ('    escalate()   # citation is fabricated', RGBColor(0x7E, 0xD9, 0xA7)),
        ("", INK),
        ("# $0 | deterministic | model gets no vote", RGBColor(0x7A, 0x8A, 0xA0)),
    ]
    for i, (txt, col) in enumerate(lines):
        p = ctf.paragraphs[0] if i == 0 else ctf.add_paragraph()
        p.space_after = Pt(2)
        r = p.add_run(); r.text = txt
        r.font.size = Pt(11.5); r.font.name = "Consolas"; r.font.color.rgb = col

    tf = textbox(s, Inches(0.55), Inches(4.9), Inches(6.35), Inches(1.9))
    para(tf, "Why not self-reported confidence?", size=15, bold=True, color=NAVY,
         space_after=6, first=True)
    para(tf, "Published cascades (FrugalGPT, RouteLLM) escalate on the cheap "
             "model's own confidence. A confidently-wrong model is confidently "
             "wrong about its confidence, and we measured exactly that "
             "(slide 4). The gate has to rest on something the model does not "
             "get a vote in.", size=12.5, color=INK, space_after=0)

    # Right column, measured results
    panel = box(s, Inches(7.2), Inches(1.4), Inches(5.6), Inches(2.35), "",
                PAPER, line=LIGHT)
    ptf = panel.text_frame
    ptf.margin_left = ptf.margin_top = Inches(0.22)
    ptf.vertical_anchor = MSO_ANCHOR.TOP
    para(ptf, "Measured, 6 real clinical notes, 3 routing modes",
         size=13.5, bold=True, color=NAVY, space_after=8,
         first=True).alignment = PP_ALIGN.LEFT
    for label, cost, rec, col in [
        ("Haiku only", "$0.0102", "0.91", GREY),
        ("Cascade", "$0.0201", "0.91", GREEN),
        ("Opus only", "$0.0629", "0.88", GREY),
    ]:
        p = ptf.add_paragraph(); p.space_after = Pt(5)
        r = p.add_run(); r.text = f"{label:<14}"
        r.font.size = Pt(12.5); r.font.name = "Consolas"; r.font.color.rgb = col
        r.font.bold = col == GREEN
        r2 = p.add_run(); r2.text = f"{cost}/doc     recall {rec}"
        r2.font.size = Pt(12.5); r2.font.name = "Consolas"; r2.font.color.rgb = col
        r2.font.bold = col == GREEN
    p = ptf.add_paragraph(); p.space_after = Pt(0)
    r = p.add_run()
    r.text = "68% cheaper than frontier-only, at equal recall."
    r.font.size = Pt(12.5); r.font.bold = True; r.font.color.rgb = GREEN
    r.font.name = "Calibri"

    stat(s, Inches(7.2), Inches(4.0), Inches(1.75), "100%", "citations verified\n(~30 extractions)")
    stat(s, Inches(9.15), Inches(4.0), Inches(1.75), "17%", "escalation rate\nafter calibration")
    stat(s, Inches(11.05), Inches(4.0), Inches(1.75), "0", "fabricated quotes\nfound", GREEN)

    tf = textbox(s, Inches(7.2), Inches(5.35), Inches(5.6), Inches(1.5))
    para(tf, "Also built", size=13.5, bold=True, color=NAVY, space_after=5,
         first=True)
    for t in ["Native PDF + vision, a phone photo and a digital PDF take one path",
              "Multi-document merge, then triage reasons across the whole record",
              "4-tier document-quality stress set + 3-mode evaluation harness",
              "Dockerised; key never enters the image"]:
        para(tf, "-  " + t, size=11.5, color=INK, space_after=3)


# ==========================================================================
# Slide 4, Challenges and learnings
# ==========================================================================

def slide4(prs):
    s = blank(prs)
    slide_header(s, "4", "CHALLENGES AND LEARNINGS",
                 "Three things the build got wrong, and what measuring them changed")

    cards = [
        (Inches(0.5), "The strictest model is not the biggest bill", AMBER,
         'Opus 5 rejected a schema Haiku 4.5 accepted: compiled grammar is too '
         'large. Structured outputs compile the schema into a decoding grammar, '
         "and every Optional field doubles a branch.",
         "In a cascade the schema must satisfy the strictest model in the chain. "
         "Testing on the tier that handles most traffic walks straight past it, "
         "because the failure lives on the rare escalation path."),
        (Inches(4.6), "Self-reported confidence is a broken gate", RED,
         "The cascade escalated 33% of notes, every one on date_of_birth "
         "confidence, but those notes are de-identified and contain no DOB. It "
         "paid 5x for Opus to re-read a field that is not there.",
         'First fix made it worse (33% to 50%): the model cites \'a 23-year-old '
         'white female\' as DOB evidence, which verifies. One note escalated on '
         "one run and not the next. We removed confidence from the gate: 17%, "
         "recall unchanged."),
        (Inches(8.7), "A wrong-patient error neither guard caught", RED,
         "On a blurred photocopy the system returned the wrong patient name and "
         "flagged nothing, no low-confidence signal, and citation checking "
         "cannot run on an image with no text layer.",
         "The most serious failure mode in clinical documentation, found only "
         "because we built degraded documents to test with. It is why the "
         "roadmap leads with cross-document identity checks rather than more "
         "extraction features."),
    ]

    for x, title, accent, problem, lesson in cards:
        card = box(s, x, Inches(1.45), Inches(4.0), Inches(4.55), "", PAPER,
                   line=LIGHT)
        tf = card.text_frame
        tf.margin_left = tf.margin_right = tf.margin_top = Inches(0.22)
        tf.vertical_anchor = MSO_ANCHOR.TOP
        para(tf, title, size=14, bold=True, color=accent, space_after=9,
             first=True).alignment = PP_ALIGN.LEFT
        para(tf, problem, size=11.5, color=INK, space_after=10).alignment = PP_ALIGN.LEFT
        p = para(tf, "What it taught us", size=11, bold=True, color=NAVY, space_after=4)
        p.alignment = PP_ALIGN.LEFT
        para(tf, lesson, size=11.5, color=GREY, space_after=0).alignment = PP_ALIGN.LEFT

    band = box(s, Inches(0.5), Inches(6.2), Inches(12.2), Inches(0.72), "",
               RGBColor(0xE9, 0xF2, 0xEC), line=GREEN)
    tf = band.text_frame
    tf.margin_left = Inches(0.25)
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    p = tf.paragraphs[0]; p.alignment = PP_ALIGN.LEFT
    r = p.add_run()
    r.text = ("The through-line: every one of these was invisible until we built "
              "harder test data and measured. Clean sample documents told us the "
              "system worked; degraded documents and real notes told us how it fails.")
    r.font.size = Pt(12.5); r.font.bold = True; r.font.color.rgb = RGBColor(0x1B, 0x5E, 0x3F)
    r.font.name = "Calibri"


# ==========================================================================
# Slide 5, Demo summary and next steps
# ==========================================================================

def slide5(prs):
    s = blank(prs)
    slide_header(s, "5", "DEMO SUMMARY AND NEXT STEPS",
                 "What was built, what it costs, and where it goes next")

    tf = textbox(s, Inches(0.55), Inches(1.4), Inches(6.3), Inches(2.6))
    para(tf, "What the demo shows", size=15, bold=True, color=NAVY,
         space_after=7, first=True)
    for t in [
        "Four documents for one patient in, one summary card out",
        "Risk banner, routed destination, and the single next action",
        "Every field with its confidence and the wording it came from",
        "Blank intake fields surfaced as findings, not filled in",
        "A contrasting routine patient that correctly stays quiet",
    ]:
        para(tf, "-  " + t, size=12.5, color=INK, space_after=5)

    panel = box(s, Inches(0.55), Inches(4.15), Inches(6.3), Inches(2.1), "",
                PAPER, line=LIGHT)
    ptf = panel.text_frame
    ptf.margin_left = ptf.margin_top = Inches(0.22)
    ptf.vertical_anchor = MSO_ANCHOR.TOP
    para(ptf, "Verified end-to-end run, 8 documents, 2 patients",
         size=13.5, bold=True, color=NAVY, space_after=7,
         first=True).alignment = PP_ALIGN.LEFT
    for k, v in [
        ("Extraction cost", "$0.076   (vs $0.381 frontier-only, 80% less)"),
        ("Citations verified", "48 / 48"),
        ("Clinical finding", "anemia + dual antiplatelet, only visible across two documents"),
        ("Wall clock", "154 s, including triage for both patients"),
    ]:
        p = ptf.add_paragraph(); p.space_after = Pt(4); p.alignment = PP_ALIGN.LEFT
        r = p.add_run(); r.text = f"{k}:  "
        r.font.size = Pt(11.5); r.font.bold = True; r.font.color.rgb = INK
        r.font.name = "Calibri"
        r2 = p.add_run(); r2.text = v
        r2.font.size = Pt(11.5); r2.font.color.rgb = GREY; r2.font.name = "Calibri"

    tf = textbox(s, Inches(7.15), Inches(1.4), Inches(5.65), Inches(3.4))
    para(tf, "Given more time", size=15, bold=True, color=NAVY, space_after=7,
         first=True)
    for head, body in [
        ("Cross-document identity checks",
         ", the merge already groups by MRN, so a name that disagrees across a "
         "patient's documents is a detectable contradiction. Highest priority."),
        ("A confidence signal worth gating on",
         ", logprobs, or sampling the cheap tier twice and escalating on "
         "disagreement, instead of the model's self-assessment."),
        ("Threshold calibration",
         ", tune the gate against the eval set rather than by judgement."),
        ("FHIR resource output",
         ", Patient, Observation, Condition, MedicationStatement for EHR "
         "interoperability."),
        ("Batch API for overnight backlogs",
         ", half the token cost again on non-urgent volume."),
    ]:
        p = tf.add_paragraph(); p.space_after = Pt(6)
        r = p.add_run(); r.text = "-  " + head
        r.font.size = Pt(12); r.font.bold = True; r.font.color.rgb = INK
        r.font.name = "Calibri"
        r2 = p.add_run(); r2.text = body
        r2.font.size = Pt(12); r2.font.color.rgb = GREY; r2.font.name = "Calibri"

    links = box(s, Inches(7.15), Inches(4.95), Inches(5.65), Inches(1.3), "",
                RGBColor(0xE9, 0xEF, 0xF7), line=NAVY)
    ltf = links.text_frame
    ltf.margin_left = ltf.margin_top = Inches(0.22)
    ltf.vertical_anchor = MSO_ANCHOR.TOP
    para(ltf, "Links", size=13, bold=True, color=NAVY, space_after=5,
         first=True).alignment = PP_ALIGN.LEFT
    for t in ["Demo recording:  [add link]",
              "Repository:  [add link]",
              "Run locally:  docker compose up --build  ->  localhost:8501"]:
        para(ltf, t, size=11.5, color=INK, space_after=3).alignment = PP_ALIGN.LEFT

    footer(s, "Prototype. Decision support only. Not a medical device; not validated for clinical use. "
              "All demo data synthetic or public de-identified.")


def main() -> None:
    prs = Presentation()
    prs.slide_width, prs.slide_height = W, H
    for fn in (slide1, slide2, slide3, slide4, slide5):
        fn(prs)
    out = "Clinical_Document_Intelligence_Hub_Deck.pptx"
    prs.save(out)
    print(f"wrote {out}, {len(prs.slides.__iter__.__self__._sldIdLst)} slides, 16:9")


if __name__ == "__main__":
    main()
