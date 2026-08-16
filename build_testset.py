"""
Build a clinical test set that actually stresses the router.

The synthetic sample batch is eight machine-generated PDFs with clean text
layers. All of them pass the verification gate, which shows the gate does not
produce false escalations but says nothing about whether it catches real ones.

Real document flow includes faxes, photocopies, and phone captures. This
renders the same clinical content at four descending quality tiers:

    T0_clean   reportlab PDF, real text layer         , should stay on Haiku
    T1_scan    light skew + grain, no text layer      , should escalate
    T2_poor    heavy blur, noise, contrast loss       , should escalate
    T3_fax     1-bit threshold, dropouts, speckle     , should escalate, may fail

It also groups notes into multi-document patient bundles under a consistent
synthetic identity, so merge and triage run against real clinical prose.

    .venv/bin/python build_testset.py --patients 6 --docs-per-patient 3

Source: MTSamples (4,999 real de-identified dictated transcriptions, 40
specialties), genuine clinical register, SOAP-structured, no credentialing.
"""

from __future__ import annotations

import argparse
import json
import random
import textwrap
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import (
    HRFlowable,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from fetch_corpus import fetch_mtsamples

ROOT = Path(__file__).parent
TESTSET = ROOT / "testset"
CORPUS = ROOT / "corpus"

BANNER = (
    "SYNTHETIC / DE-IDENTIFIED SOURCE MATERIAL, PROTOTYPE TESTING ONLY, "
    "NOT A REAL PATIENT"
)

FIRST = ["Amara", "Nathan", "Priya", "Elena", "Marcus", "Jonah", "Rosa", "Tomas",
         "Yuki", "Farida", "Declan", "Ingrid"]
LAST = ["Okafor", "Whitfield", "Raghavan", "Moreau", "Delgado", "Lindqvist",
        "Bhatt", "Nakamura", "Osei", "Kowalski", "Ferreira", "Haddad"]

DOC_TITLES = {
    "intake": "Patient Intake Form",
    "note": "Physician Progress Note",
    "consult": "Specialty Consultation Note",
    "discharge": "Discharge Summary",
}


# --------------------------------------------------------------------------
# Source data
# --------------------------------------------------------------------------

# --------------------------------------------------------------------------
# T0, clean PDF with a real text layer
# --------------------------------------------------------------------------

styles = getSampleStyleSheet()
S_BANNER = ParagraphStyle("b", parent=styles["Normal"], fontSize=7,
                          textColor=colors.HexColor("#B00020"), spaceAfter=8)
S_TITLE = ParagraphStyle("t", parent=styles["Title"], fontSize=15, alignment=0,
                         spaceAfter=2)
S_SUB = ParagraphStyle("s", parent=styles["Normal"], fontSize=9,
                       textColor=colors.grey, spaceAfter=10)
S_SEC = ParagraphStyle("sec", parent=styles["Heading2"], fontSize=11,
                       spaceBefore=10, spaceAfter=4,
                       textColor=colors.HexColor("#1A365D"))
S_BODY = ParagraphStyle("bd", parent=styles["Normal"], fontSize=9.5, leading=13)


def split_sections(transcription: str) -> list[tuple[str, str]]:
    """MTSamples uses ALLCAPS headers like 'SUBJECTIVE:,', split on them."""
    import re

    parts = re.split(r"\n?([A-Z][A-Z /&\-']{3,60}):,?", transcription)
    if len(parts) < 3:
        return [("Clinical Note", transcription)]
    sections = []
    for i in range(1, len(parts) - 1, 2):
        head = parts[i].strip().title()
        body = parts[i + 1].strip().lstrip(",").strip()
        if body:
            sections.append((head, body))
    return sections or [("Clinical Note", transcription)]


def render_pdf(path: Path, patient: dict, doc_kind: str, note: dict, doc_date: str):
    doc = SimpleDocTemplate(
        str(path), pagesize=letter, topMargin=0.55 * inch, bottomMargin=0.55 * inch,
        leftMargin=0.7 * inch, rightMargin=0.7 * inch,
    )
    flow = [
        Paragraph(BANNER, S_BANNER),
        Paragraph(DOC_TITLES[doc_kind], S_TITLE),
        Paragraph(
            f"{patient['facility']}, {note['specialty'] or 'General Medicine'}", S_SUB
        ),
        HRFlowable(width="100%", thickness=1, color=colors.HexColor("#1A365D")),
        Spacer(1, 8),
    ]

    rows = [
        ["Patient Name", patient["name"]],
        ["Date of Birth", patient["dob"]],
        ["MRN", patient["mrn"]],
        ["Sex", patient["sex"]],
        ["Document Date", doc_date],
        ["Service", note["specialty"] or "General Medicine"],
    ]
    # Deliberately blank a field on some documents, the missing-data path
    # needs test coverage too.
    if patient.get("blank_field"):
        rows.append([patient["blank_field"], ""])

    t = Table(rows, colWidths=[1.6 * inch, 4.6 * inch])
    t.setStyle(TableStyle([
        ("FONTSIZE", (0, 0), (-1, -1), 8.5),
        ("TEXTCOLOR", (0, 0), (0, -1), colors.grey),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ("LINEBELOW", (0, 0), (-1, -1), 0.4, colors.HexColor("#E2E8F0")),
    ]))
    flow.append(t)

    for head, body in split_sections(note["transcription"]):
        flow.append(Paragraph(head, S_SEC))
        flow.append(Paragraph(body.replace("&", "&amp;").replace("<", "&lt;"), S_BODY))

    doc.build(flow)


# --------------------------------------------------------------------------
# T1-T3, degraded scans (no text layer)
# --------------------------------------------------------------------------

def _font(size: int):
    for candidate in (
        "/System/Library/Fonts/Supplemental/Times New Roman.ttf",
        "/System/Library/Fonts/Supplemental/Arial.ttf",
        "/Library/Fonts/Arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ):
        if Path(candidate).exists():
            try:
                return ImageFont.truetype(candidate, size)
            except Exception:
                pass
    return ImageFont.load_default()


def render_page_image(patient: dict, doc_kind: str, note: dict, doc_date: str) -> Image.Image:
    """Lay the same content out as a printed page, at 150 DPI-ish."""
    W, H = 1275, 1650
    img = Image.new("L", (W, H), 255)
    d = ImageDraw.Draw(img)
    f_title, f_head, f_body, f_small = _font(30), _font(19), _font(17), _font(14)

    y = 70
    d.text((90, y), BANNER[:78], font=f_small, fill=110); y += 34
    d.text((90, y), DOC_TITLES[doc_kind], font=f_title, fill=0); y += 42
    d.text((90, y), f"{patient['facility']}, {note['specialty'] or 'General Medicine'}",
           font=f_small, fill=90); y += 26
    d.line([(90, y), (W - 90, y)], fill=0, width=2); y += 22

    for label, value in [
        ("Patient Name", patient["name"]), ("Date of Birth", patient["dob"]),
        ("MRN", patient["mrn"]), ("Sex", patient["sex"]),
        ("Document Date", doc_date),
    ]:
        d.text((90, y), f"{label}:", font=f_small, fill=110)
        d.text((300, y), value, font=f_body, fill=0)
        y += 27

    y += 14
    for head, body in split_sections(note["transcription"]):
        if y > H - 130:
            break
        d.text((90, y), head.upper(), font=f_head, fill=0); y += 27
        for line in textwrap.wrap(body, width=88)[:14]:
            if y > H - 110:
                break
            d.text((90, y), line, font=f_body, fill=0); y += 23
        y += 12
    return img


def degrade(img: Image.Image, tier: str, rng: random.Random) -> Image.Image:
    """Simulate the journey from printer to fax to scanner to us."""
    import numpy as np

    if tier == "T1_scan":
        angle, blur, noise, contrast = rng.uniform(-1.4, 1.4), 0.6, 9, 0.94
    elif tier == "T2_poor":
        angle, blur, noise, contrast = rng.uniform(-3.5, 3.5), 1.5, 22, 0.78
    else:  # T3_fax
        angle, blur, noise, contrast = rng.uniform(-2.5, 2.5), 0.8, 14, 0.90

    img = img.rotate(angle, resample=Image.BICUBIC, expand=False, fillcolor=255)
    img = img.filter(ImageFilter.GaussianBlur(blur))

    # Low-res rescan happens *before* the fax threshold, a real fax machine
    # samples the page and then binarises, not the other way round. Doing it in
    # the wrong order thresholds crisp text and then blurs it into grey mush,
    # which produces an unreadable page rather than a badly-scanned one.
    if tier in ("T2_poor", "T3_fax"):
        scale = 0.62 if tier == "T2_poor" else 0.72
        small = img.resize((int(img.width * scale), int(img.height * scale)), Image.BILINEAR)
        img = small.resize((img.width, img.height), Image.BILINEAR)

    arr = np.asarray(img).astype(np.float32)
    arr = 255 - (255 - arr) * contrast                       # washed-out toner
    arr += np.random.normal(0, noise, arr.shape)             # sensor grain

    if tier == "T3_fax":
        arr = np.where(arr > 186, 255.0, 0.0)                # 1-bit threshold
        speckle = np.random.random(arr.shape)
        arr[speckle < 0.0025] = 0.0                          # dropout specks
        arr[speckle > 0.9985] = 255.0

    return Image.fromarray(np.clip(arr, 0, 255).astype("uint8"))


# --------------------------------------------------------------------------
# Assembly
# --------------------------------------------------------------------------

def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--patients", type=int, default=6)
    ap.add_argument("--docs-per-patient", type=int, default=3)
    ap.add_argument("--seed", type=int, default=7)
    args = ap.parse_args()

    rng = random.Random(args.seed)
    random_seed_np = args.seed
    import numpy as np

    np.random.seed(random_seed_np)

    need = args.patients * args.docs_per_patient
    cache = CORPUS / "mtsamples.jsonl"
    if cache.exists():
        notes = [json.loads(l) for l in cache.open()]
        print(f"loaded {len(notes)} MTSamples notes from cache")
    else:
        print("fetching MTSamples...")
        CORPUS.mkdir(exist_ok=True)
        count = fetch_mtsamples(max(need * 3, 200))
        notes = [json.loads(l) for l in cache.open()]
        print(f"fetched {count} notes -> {cache}")

    if len(notes) < need:
        print(f"only {len(notes)} notes available, need {need}")
        return 1

    rng.shuffle(notes)
    TESTSET.mkdir(exist_ok=True)
    tiers = ["T0_clean", "T1_scan", "T2_poor", "T3_fax"]
    for t in tiers:
        (TESTSET / t).mkdir(exist_ok=True)

    kinds = ["intake", "note", "consult", "discharge"]
    manifest, cursor = [], 0

    for p in range(args.patients):
        first, last = rng.choice(FIRST), rng.choice(LAST)
        patient = {
            "name": f"{first} {last}",
            "dob": f"{rng.randint(1,12):02d}/{rng.randint(1,28):02d}/{rng.randint(1945,2005)}",
            "mrn": f"SYN-2{rng.randint(10000,99999)}",
            "sex": rng.choice(["Female", "Male"]),
            "facility": "Riverbend Community Medical Center",
            # every third patient has a blank field, for the missing-data path
            "blank_field": "Emergency Contact Phone" if p % 3 == 0 else None,
        }

        for d in range(args.docs_per_patient):
            note = notes[cursor]; cursor += 1
            kind = kinds[d % len(kinds)]
            doc_date = f"{rng.randint(1,9):02d}/{rng.randint(1,28):02d}/2026"
            stem = f"{patient['mrn']}_{d+1}_{kind}"

            render_pdf(TESTSET / "T0_clean" / f"{stem}.pdf", patient, kind, note, doc_date)
            page = render_page_image(patient, kind, note, doc_date)
            for tier in tiers[1:]:
                degrade(page.copy(), tier, rng).save(
                    TESTSET / tier / f"{stem}.png", optimize=True
                )

            manifest.append({
                "stem": stem, "patient": patient, "doc_kind": kind,
                "doc_date": doc_date, "specialty": note["specialty"],
                "sample_name": note["sample_name"],
                "source_text": note["transcription"],
            })

    (TESTSET / "manifest.json").write_text(json.dumps(manifest, indent=2))

    print(f"\nbuilt {len(manifest)} documents x {len(tiers)} quality tiers "
          f"= {len(manifest) * len(tiers)} files")
    print(f"  {args.patients} patients x {args.docs_per_patient} docs")
    specialties = sorted({m['specialty'] for m in manifest if m['specialty']})
    print(f"  {len(specialties)} specialties: {', '.join(s.strip() for s in specialties[:8])}"
          + (" ..." if len(specialties) > 8 else ""))
    for t in tiers:
        files = list((TESTSET / t).glob("*"))
        size = sum(f.stat().st_size for f in files) / 1e6
        print(f"  {t:<10} {len(files):>3} files  {size:.1f} MB")
    print(f"\nmanifest -> {TESTSET / 'manifest.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
