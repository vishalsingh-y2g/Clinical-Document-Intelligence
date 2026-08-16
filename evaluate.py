"""
Evaluation harness: does the cascade actually hold quality while cutting cost?

Runs a sample of real clinical notes (corpus/clinical_notes.jsonl, 219 notes
from AGBonnet/augmented-clinical-notes, each with a reference structured
summary) through three routing modes and reports cost, citation verification,
and agreement against the reference.

    .venv/bin/python evaluate.py --n 20

These are not benchmark numbers. The question is narrower: when the cheap tier
keeps a document, is the result as good as the expensive tier would have given?
"""

from __future__ import annotations

import argparse
import json
import os
import re
import statistics
import sys
import time
from pathlib import Path

import anthropic

from cascade import TIER_FAST, TIER_STRONG
from extractor import SourceDocument, extract_with_cascade

CORPUS = Path(__file__).parent / "corpus" / "clinical_notes.jsonl"


# --------------------------------------------------------------------------
# Agreement scoring against the reference summaries
# --------------------------------------------------------------------------

def tokens(text: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9]+", (text or "").lower()) if len(t) > 3}


def recall(reference: str, produced: str) -> float:
    """How much of the reference's content words the extraction reproduced."""
    ref, got = tokens(reference), tokens(produced)
    if not ref:
        return float("nan")
    return len(ref & got) / len(ref)


def flatten(node) -> str:
    """Reference summaries nest dicts and lists, flatten to comparable text."""
    if isinstance(node, str):
        return "" if node.strip().lower() in ("none", "null", "") else node
    if isinstance(node, dict):
        return " ".join(flatten(v) for v in node.values())
    if isinstance(node, list):
        return " ".join(flatten(v) for v in node)
    return ""


def score(extraction, ground_truth: dict) -> dict[str, float]:
    """Field-level agreement. Recall-oriented: missing a finding is the
    failure mode that matters clinically, not adding an extra one."""
    gt_complaint = flatten(ground_truth.get("visit motivation", ""))
    gt_symptoms = flatten(ground_truth.get("symptoms", ""))
    gt_treatments = flatten(ground_truth.get("treatments", ""))
    gt_tests = flatten(ground_truth.get("diagnosis tests", ""))

    produced_complaint = extraction.chief_complaint.value or ""
    produced_dx = " ".join(d.description for d in extraction.diagnoses)
    produced_meds = " ".join(
        f"{m.name} {m.dose or ''} {m.frequency or ''}" for m in extraction.medications
    )
    produced_labs = " ".join(
        f"{l.test_name} {l.value}" for l in extraction.labs
    )

    return {
        "complaint_recall": recall(gt_complaint, produced_complaint + " " + produced_dx),
        "symptom_recall": recall(gt_symptoms, produced_complaint + " " + produced_dx),
        "treatment_recall": recall(gt_treatments, produced_meds + " " + produced_dx),
        "test_recall": recall(gt_tests, produced_labs + " " + produced_dx),
    }


def mean(values) -> float:
    clean = [v for v in values if v == v]  # drop NaN
    return statistics.mean(clean) if clean else float("nan")


# --------------------------------------------------------------------------
# Runner
# --------------------------------------------------------------------------

def run_mode(client, notes, mode_name: str, force_tier: str | None) -> dict:
    per_doc = []
    started = time.time()

    for i, note in enumerate(notes, 1):
        doc = SourceDocument(
            filename=f"note_{note['id']}.txt",
            data=note["note"].encode(),
            media_type="text/plain",
        )
        try:
            result = extract_with_cascade(client, doc, force_tier=force_tier)
        except Exception as e:  # keep the sweep alive; record the failure
            print(f"  [{i}/{len(notes)}] {note['id']}: FAILED, {type(e).__name__}: {e}")
            per_doc.append({"id": note["id"], "failed": True})
            continue

        scores = score(result.extraction, note["ground_truth"])
        per_doc.append(
            {
                "id": note["id"],
                "failed": False,
                "tier": result.tier_used,
                "escalated": result.escalated,
                "reasons": result.escalation.reasons,
                "cost": result.actual_cost,
                "baseline_cost": result.baseline_cost,
                "verify_rate": result.verification.rate,
                "verify_checks": result.verification.total,
                **scores,
            }
        )
        flag = "^ESC" if result.escalated else "    "
        print(
            f"  [{i}/{len(notes)}] {note['id']} {flag} {result.tier_used:<20} "
            f"${result.actual_cost:.5f}  verify={result.verification.rate:.0%}  "
            f"complaint_recall={scores['complaint_recall']:.2f}"
        )

    ok = [d for d in per_doc if not d["failed"]]
    if not ok:
        return {"mode": mode_name, "failed": True}

    return {
        "mode": mode_name,
        "n": len(ok),
        "failures": len(per_doc) - len(ok),
        "elapsed_s": time.time() - started,
        "total_cost": sum(d["cost"] for d in ok),
        "cost_per_doc": sum(d["cost"] for d in ok) / len(ok),
        "escalation_rate": sum(d["escalated"] for d in ok) / len(ok),
        "verify_rate": mean([d["verify_rate"] for d in ok]),
        "complaint_recall": mean([d["complaint_recall"] for d in ok]),
        "symptom_recall": mean([d["symptom_recall"] for d in ok]),
        "treatment_recall": mean([d["treatment_recall"] for d in ok]),
        "test_recall": mean([d["test_recall"] for d in ok]),
        "per_doc": ok,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=10, help="notes per mode")
    ap.add_argument("--offset", type=int, default=0)
    ap.add_argument(
        "--modes",
        default="fast,cascade,strong",
        help="comma-separated subset of fast,cascade,strong",
    )
    ap.add_argument("--out", default="results/eval_results.json")
    args = ap.parse_args()

    if not CORPUS.exists():
        print(f"Corpus not found at {CORPUS}. See README for how to rebuild it.")
        return 1

    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        print("Set ANTHROPIC_API_KEY first.")
        return 1

    notes = [json.loads(line) for line in CORPUS.open()]
    notes = notes[args.offset : args.offset + args.n]
    print(f"Evaluating {len(notes)} real clinical notes\n")

    client = anthropic.Anthropic(api_key=key)
    modes = {
        "fast": (f"always {TIER_FAST}", TIER_FAST),
        "cascade": ("cascade", None),
        "strong": (f"always {TIER_STRONG}", TIER_STRONG),
    }

    results = []
    for key_name in [m.strip() for m in args.modes.split(",")]:
        label, force = modes[key_name]
        print(f"-- {label} " + "-" * (60 - len(label)))
        results.append(run_mode(client, notes, label, force))
        print()

    # --- Report -----------------------------------------------------------
    header = (
        f"{'mode':<24}{'$/doc':>10}{'esc%':>7}{'verify':>8}"
        f"{'complaint':>11}{'symptom':>9}{'treatment':>11}{'test':>7}"
    )
    print("=" * len(header))
    print(header)
    print("=" * len(header))
    for r in results:
        if r.get("failed"):
            print(f"{r['mode']:<24}  all runs failed")
            continue
        print(
            f"{r['mode']:<24}{r['cost_per_doc']:>10.5f}"
            f"{r['escalation_rate'] * 100:>6.0f}%{r['verify_rate'] * 100:>7.0f}%"
            f"{r['complaint_recall']:>11.2f}{r['symptom_recall']:>9.2f}"
            f"{r['treatment_recall']:>11.2f}{r['test_recall']:>7.2f}"
        )
    print("=" * len(header))

    by_mode = {r["mode"]: r for r in results if not r.get("failed")}
    cascade = by_mode.get("cascade")
    strong = by_mode.get(f"always {TIER_STRONG}")
    if cascade and strong:
        saving = 1 - cascade["cost_per_doc"] / strong["cost_per_doc"]
        delta = cascade["complaint_recall"] - strong["complaint_recall"]
        print(
            f"\nCascade vs always-{TIER_STRONG}: "
            f"{saving:.0%} cheaper, complaint recall {delta:+.3f}"
        )

    Path(args.out).write_text(json.dumps(results, indent=2))
    print(f"\nWrote {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
