"""Measure the pipeline on the synthetic dataset and write evaluation/results.json.

    python datasets/generate.py
    python evaluation/benchmark.py
"""
import hashlib
import io
import json
import os
import platform
import statistics
import sys
import tempfile
import threading
import time
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "backend"), str(ROOT / "datasets")]

import psutil  # noqa: E402
from reportlab.pdfgen import canvas  # noqa: E402

from ai import extraction  # noqa: E402
from ai.extraction import FIELDS, extract_fields  # noqa: E402
from ai.money import to_minor  # noqa: E402
from ai.ocr import pdf_text_words, read_document  # noqa: E402
from ai.document import group_rows  # noqa: E402

SAMPLES, TRUTH = ROOT / "datasets" / "samples", ROOT / "datasets" / "ground_truth"
AMOUNTS = ("subtotal", "tax", "total")


class MemorySampler(threading.Thread):
    """Peak resident memory of this process plus its children (Tesseract)."""

    def __init__(self):
        super().__init__(daemon=True)
        self.peak = 0
        self.done = threading.Event()

    def run(self):
        me = psutil.Process()
        while not self.done.wait(0.02):
            total = 0
            for process in [me, *me.children(recursive=True)]:
                try:
                    total += process.memory_info().rss
                except psutil.Error:
                    pass
            self.peak = max(self.peak, total)


def matches(name: str, got: str | None, want: str) -> bool:
    if got is None:
        return False
    if name in AMOUNTS:
        try:
            return to_minor(got) == to_minor(want)
        except ValueError:
            return False
    return " ".join(got.lower().split()) == " ".join(want.lower().split())


def edit_distance(a: str, b: str) -> int:
    previous = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        current = [i]
        for j, cb in enumerate(b, 1):
            current.append(min(previous[j] + 1, current[-1] + 1, previous[j - 1] + (ca != cb)))
        previous = current
    return previous[-1]


def evaluate_extraction(manifest: list[dict]):
    scores = defaultdict(lambda: defaultdict(lambda: [0, 0]))
    errors, seconds, cer = [], defaultdict(list), defaultdict(lambda: [0, 0])
    for item in manifest:
        truth = json.loads((TRUTH / item["truth"]).read_text(encoding="utf-8"))
        reference = " ".join(line.text for line in group_rows(pdf_text_words(SAMPLES / item["pdf"])))
        for kind in ("pdf", "scan"):
            started = time.perf_counter()
            document = read_document(SAMPLES / item[kind])
            fields = extract_fields(document)
            seconds[kind].append(time.perf_counter() - started)
            for name in FIELDS:
                got = fields[name].value if name in fields else None
                ok = matches(name, got, truth[name])
                score = scores[f"{item['split']}_{kind}"][name]
                score[0] += ok
                score[1] += 1
                if not ok:
                    errors.append({"id": item["id"], "input": kind, "field": name, "expected": truth[name], "got": got})
            if kind == "scan":
                text = " ".join(line.text for line in document.lines)
                bucket = cer["clean" if item["clean_scan"] else "degraded"]
                bucket[0] += edit_distance(text, reference)
                bucket[1] += len(reference)

    accuracy = {}
    for group, fields_scores in sorted(scores.items()):
        correct = sum(s[0] for s in fields_scores.values())
        total = sum(s[1] for s in fields_scores.values())
        accuracy[group] = {
            "overall": round(correct / total, 4),
            "fields_scored": total,
            "by_field": {n: round(s[0] / s[1], 3) for n, s in fields_scores.items()},
        }
    character_accuracy = {k: round(1 - d / n, 4) for k, (d, n) in cer.items()}
    return accuracy, character_accuracy, seconds, errors


def near_miss(record: dict) -> bytes:
    """Same vendor as an existing invoice but a different invoice number."""
    from generate import layout_a

    last = record["invoice_number"][-1]
    other = {
        **record,
        "invoice_number": record["invoice_number"][:-1] + str((int(last) + 1) % 10),
        "_rate": 10,
        "_items": [("Desk lamp", 1, record["subtotal"], record["subtotal"])],
    }
    buffer = io.BytesIO()
    c = canvas.Canvas(buffer, invariant=1)
    layout_a(c, other)
    c.save()
    return buffer.getvalue()


def evaluate_duplicates(manifest: list[dict]):
    """Run labelled uploads through the real API: copies and rescans are duplicates."""
    with tempfile.TemporaryDirectory() as folder:
        os.environ["INVOICEFLOW_DATA_DIR"] = folder
        from fastapi.testclient import TestClient

        from app.db import database
        from app.main import app

        with TestClient(app) as client:
            seen: set[str] = set()

            def add(data: bytes, name: str) -> dict:
                response = client.post("/api/invoices/upload", files={"file": (name, data)})
                response.raise_for_status()
                url = f"/api/invoices/{response.json()['id']}"
                while (record := client.get(url).json())["status"] in ("queued", "processing"):
                    time.sleep(0.05)
                seen.add(hashlib.sha256(data).hexdigest())
                return record

            labelled = []  # (expected original id or None, record)
            ids = {}
            for item in manifest:
                record = add((SAMPLES / item["pdf"]).read_bytes(), item["pdf"])
                ids[item["id"]] = record["id"]
                labelled.append((None, record))
            for item in manifest[::2]:  # byte-identical re-uploads
                labelled.append((ids[item["id"]], add((SAMPLES / item["pdf"]).read_bytes(), item["pdf"])))
            for item in manifest[1::2]:  # the same invoice photographed or scanned
                labelled.append((ids[item["id"]], add((SAMPLES / item["scan"]).read_bytes(), item["scan"])))
            for item in manifest[::2]:  # look-alikes that are not duplicates
                truth = json.loads((TRUTH / item["truth"]).read_text(encoding="utf-8"))
                labelled.append((None, add(near_miss(truth), f"near_{item['id']}.pdf")))
        database._engine.dispose()  # release the SQLite file before the folder is removed

    tp = sum(1 for want, r in labelled if want and r["duplicate_of_id"] == want)
    fp = sum(1 for want, r in labelled if r["duplicate_of_id"] and r["duplicate_of_id"] != want)
    fn = sum(1 for want, r in labelled if want and r["duplicate_of_id"] != want)
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {"uploads": len(labelled), "duplicates": tp + fn, "precision": round(precision, 4),
            "recall": round(recall, 4), "f1": round(f1, 4)}


def timing(values: list[float]) -> dict:
    ordered = sorted(values)
    p95 = ordered[max(0, int(round(0.95 * len(ordered))) - 1)]
    return {"pages": len(values), "median_s": round(statistics.median(values), 3), "p95_s": round(p95, 3)}


def main() -> None:
    manifest = json.loads((TRUTH / "manifest.json").read_text(encoding="utf-8"))
    os.environ.setdefault("INVOICEFLOW_OCR_MODE", "printed")
    sampler = MemorySampler()
    sampler.start()
    extraction._nlp()  # load the spaCy fallback so peak memory is the worst case
    accuracy, characters, seconds, errors = evaluate_extraction(manifest)
    duplicates = evaluate_duplicates(manifest)
    sampler.done.set()
    sampler.join()

    results = {
        "measured_on": time.strftime("%Y-%m-%d"),
        "machine": {
            "os": platform.platform(),
            "processor": platform.processor(),
            "logical_cpus": os.cpu_count(),
            "ram_gb": round(psutil.virtual_memory().total / 1024**3, 1),
            "python": platform.python_version(),
        },
        "dataset": "30 synthetic invoices, 6 layouts (3 development, 3 held out), each as text PDF and scan",
        "field_accuracy": accuracy,
        "ocr_character_accuracy": characters,
        "duplicate_detection": duplicates,
        "peak_backend_ram_mb": round(sampler.peak / 1024**2),
        "seconds_per_page": {"text_pdf": timing(seconds["pdf"]), "ocr_scan": timing(seconds["scan"])},
        "errors": errors,
    }
    (ROOT / "evaluation" / "results.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in results.items() if k != "errors"}, indent=2))
    print(f"{len(errors)} field errors")
    for error in errors:
        print(" ", error["id"], error["input"], error["field"], "expected", error["expected"], "got", error["got"])


if __name__ == "__main__":
    main()
