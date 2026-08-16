"""
Does the router actually respond to document quality?

Runs the same clinical content at four descending quality tiers and reports
escalation rate per tier. If the gate works, escalation should rise as page
quality falls.

    .venv/bin/python stress_test.py --docs 3
"""

from __future__ import annotations

import argparse
import json
import os
import time
from pathlib import Path

import anthropic

from extractor import SourceDocument, extract_with_cascade, guess_media_type

TESTSET = Path(__file__).parent / "testset"
TIERS = ["T0_clean", "T1_scan", "T2_poor", "T3_fax"]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--docs", type=int, default=3)
    ap.add_argument("--out", default="results/stress_results.json")
    args = ap.parse_args()

    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        print("Set ANTHROPIC_API_KEY first.")
        return 1
    if not (TESTSET / "manifest.json").exists():
        print("No test set. Run: .venv/bin/python build_testset.py")
        return 1

    manifest = json.loads((TESTSET / "manifest.json").read_text())[: args.docs]
    client = anthropic.Anthropic(api_key=key)
    rows = []

    for tier in TIERS:
        ext = "pdf" if tier == "T0_clean" else "png"
        print(f"-- {tier} " + "-" * (58 - len(tier)))
        for m in manifest:
            path = TESTSET / tier / f"{m['stem']}.{ext}"
            if not path.exists():
                continue
            doc = SourceDocument(path.name, path.read_bytes(), guess_media_type(path.name))
            t = time.time()
            try:
                r = extract_with_cascade(client, doc)
            except Exception as e:
                print(f"  {m['stem']:<26} FAILED {type(e).__name__}")
                rows.append({"tier": tier, "stem": m["stem"], "failed": True})
                continue

            name_ok = (
                m["patient"]["name"].lower() in (r.extraction.patient_name.value or "").lower()
            )
            mrn_ok = (
                m["patient"]["mrn"].lower() in (r.extraction.mrn.value or "").lower()
            )
            rows.append({
                "tier": tier, "stem": m["stem"], "failed": False,
                "tier_used": r.tier_used, "escalated": r.escalated,
                "reasons": r.escalation.reasons, "review_only": r.escalation.review_only,
                "cost": r.actual_cost, "verify_rate": r.verification.rate,
                "text_layer": r.verification.text_layer_available,
                "name_ok": name_ok, "mrn_ok": mrn_ok,
                "secs": time.time() - t,
            })
            print(
                f"  {m['stem']:<26} {'^ESC' if r.escalated else '    '} "
                f"{r.tier_used:<18} ${r.actual_cost:.4f}  "
                f"name={'ok' if name_ok else 'BAD'} mrn={'ok' if mrn_ok else 'BAD'}"
            )
        print()

    hdr = f"{'tier':<12}{'n':>3}{'esc%':>7}{'$/doc':>10}{'namey':>8}{'mrny':>7}{'verify':>8}"
    print("=" * len(hdr)); print(hdr); print("=" * len(hdr))
    summary = []
    for tier in TIERS:
        ok = [r for r in rows if r["tier"] == tier and not r["failed"]]
        if not ok:
            continue
        s = {
            "tier": tier, "n": len(ok),
            "escalation_rate": sum(r["escalated"] for r in ok) / len(ok),
            "cost_per_doc": sum(r["cost"] for r in ok) / len(ok),
            "name_accuracy": sum(r["name_ok"] for r in ok) / len(ok),
            "mrn_accuracy": sum(r["mrn_ok"] for r in ok) / len(ok),
            "verify_rate": sum(r["verify_rate"] for r in ok) / len(ok),
        }
        summary.append(s)
        print(
            f"{tier:<12}{s['n']:>3}{s['escalation_rate']*100:>6.0f}%"
            f"{s['cost_per_doc']:>10.4f}{s['name_accuracy']*100:>8.0f}%"
            f"{s['mrn_accuracy']*100:>7.0f}%{s['verify_rate']*100:>7.0f}%"
        )
    print("=" * len(hdr))

    Path(args.out).write_text(json.dumps({"summary": summary, "rows": rows}, indent=2))
    print(f"\nWrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
