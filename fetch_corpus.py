"""Download the evaluation corpora.

    python fetch_corpus.py

Writes:
    corpus/clinical_notes.jsonl   real clinical notes + reference structured summaries
    corpus/mtsamples.jsonl        dictated transcriptions, specialty-labelled

Both are public and de-identified. Uses curl rather than urllib because the
HF CDN chain fails verification against some default Python cert stores.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

CORPUS = Path(__file__).parent / "corpus"
ROWS_URL = (
    "https://datasets-server.huggingface.co/rows"
    "?dataset={ds}&config=default&split=train&offset={offset}&length=100"
)


def rows(dataset: str, offset: int) -> list[dict]:
    url = ROWS_URL.format(ds=dataset.replace("/", "%2F"), offset=offset)
    out = subprocess.run(
        ["curl", "-s", "--max-time", "60", url], capture_output=True, text=True
    ).stdout
    try:
        return [r["row"] for r in json.loads(out)["rows"]]
    except (KeyError, json.JSONDecodeError):
        return []


def fetch_clinical_notes(target: int = 300) -> int:
    """Case notes paired with a reference structured summary, used by evaluate.py."""
    kept, offset = [], 0
    while len(kept) < target:
        batch = rows("AGBonnet/augmented-clinical-notes", offset)
        if not batch:
            break
        for r in batch:
            note = (r.get("full_note") or r.get("note") or "").strip()
            if len(note) < 400:
                continue
            try:
                summary = json.loads(r["summary"])
            except (KeyError, json.JSONDecodeError):
                continue
            kept.append({"id": r["idx"], "note": note, "ground_truth": summary})
        offset += 100

    path = CORPUS / "clinical_notes.jsonl"
    with path.open("w") as fh:
        for item in kept:
            fh.write(json.dumps(item) + "\n")
    return len(kept)


def fetch_mtsamples(target: int = 200) -> int:
    """Dictated transcriptions, used by build_testset.py as document content."""
    kept, offset = [], 0
    while len(kept) < target:
        batch = rows("harishnair04/mtsamples", offset)
        if not batch:
            break
        for r in batch:
            text = (r.get("transcription") or "").strip()
            if len(text) < 600:
                continue
            kept.append({
                "specialty": (r.get("medical_specialty") or "").strip(),
                "sample_name": (r.get("sample_name") or "").strip(),
                "description": (r.get("description") or "").strip(),
                "transcription": text,
            })
        offset += 100

    path = CORPUS / "mtsamples.jsonl"
    with path.open("w") as fh:
        for item in kept[:target]:
            fh.write(json.dumps(item) + "\n")
    return min(len(kept), target)


if __name__ == "__main__":
    CORPUS.mkdir(exist_ok=True)
    print(f"clinical_notes.jsonl: {fetch_clinical_notes()} notes")
    print(f"mtsamples.jsonl:      {fetch_mtsamples()} transcriptions")
