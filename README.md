# InvoiceFlow AI

A local-first web app that turns invoices and receipts into structured, validated records. Upload a PDF, JPG or PNG, check the extracted fields against the original, approve, then analyse and export your totals. It runs on a CPU-only laptop and calls no paid AI APIs; documents stay on your machine.

## Architecture

```mermaid
flowchart TD
    UI["Next.js web interface<br/>upload, review, analytics"] -->|REST| API["FastAPI<br/>validate file, create record"]
    API --> W["Worker thread<br/>one job at a time"]
    W --> D{"PDF with a text layer?"}
    D -->|yes| T["pypdfium2 text + positions"]
    D -->|no| O["OpenCV cleanup + Tesseract"]
    T --> X["Field extraction<br/>regex rules, spaCy fallback"]
    O --> X
    X --> V["Validation, confidence, duplicate check"]
    V --> DB[("SQLite + local files")]
    DB --> UI
```

## Setup (Windows)

You need Python 3.12, Node.js 20.9 or newer, and Tesseract:

```powershell
winget install UB-Mannheim.TesseractOCR
```

Backend:

```powershell
cd backend
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python -m spacy download en_core_web_sm
.venv\Scripts\python -m uvicorn app.main:app --port 8000
```

Frontend, in a second terminal:

```powershell
cd frontend
npm install
npm run dev
```

Open http://localhost:3000. Interactive API docs are at http://127.0.0.1:8000/docs.

On macOS or Linux, install Tesseract with your package manager and use `.venv/bin/python`.

## Photos and handwritten invoices

Optional. In `backend`:

```powershell
.venv\Scripts\python -m pip install -r requirements-handwriting.txt
.venv\Scripts\python -m pip install --no-deps rapidocr-onnxruntime
```

Restart the backend. Images and scanned PDFs are then enlarged and read by the PaddleOCR line reader, offline. Text PDFs are unaffected. Set `INVOICEFLOW_OCR_MODE=printed` to use Tesseract only.

Unclear or handwritten records are flagged and every field is marked "please check". This has been tried on **one** real handwritten receipt, so accuracy is not yet measured. Handwritten words are much less reliable than handwritten numbers. The benchmark below measures the printed (Tesseract) engine.

## Pages

| Page | What it does |
|---|---|
| Dashboard | Invoice counts, money received, review queue |
| Upload | Drag and drop with processing status and errors |
| All invoices | Search, filter, sort, pagination |
| Invoice review | Original preview with field highlighting, confidence, corrections, history |
| Customers & analytics | Money received by month and customer, CSV/XLSX export |

## REST API

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/api/invoices/upload` | Upload; returns ID and status |
| GET | `/api/invoices` | List; `q`, `status`, `vendor_id`, `flagged`, `sort`, `order`, `limit`, `offset` |
| GET | `/api/invoices/{id}` | Details, fields, history and processing state |
| GET | `/api/invoices/{id}/file` | Original document |
| GET | `/api/invoices/{id}/preview` | Page 1 as PNG |
| PATCH | `/api/invoices/{id}` | Save corrected fields |
| POST | `/api/invoices/{id}/approve` | Approve; `{"override_warnings": true}` accepts warnings |
| POST | `/api/invoices/{id}/retry` | Reprocess a failed record |
| DELETE | `/api/invoices/{id}` | Delete record and file |
| GET | `/api/analytics` | Counts and approved totals, per currency |
| GET | `/api/export` | `format=csv\|xlsx`, `status=approved\|needs_review\|failed\|all` |

## How records behave

- Status goes `queued → processing → needs_review → approved`. `failed` can be retried.
- Validation and duplicate flags are separate from status.
- Amounts are stored as integer minor units and sent as decimal strings.
- Editing an approved record sends it back to review. Every change is logged.
- Approval requires vendor, issue date, currency and total. A totals mismatch, future date or duplicate needs an explicit override.
- Duplicates are detected by file hash (exact) and by vendor plus invoice number (likely).
- The confidence score is a heuristic to guide review, not a probability.

## Tests

```powershell
cd backend;  .venv\Scripts\python -m pytest
cd frontend; npm test; npm run typecheck; npm run lint
```

## Evaluation

```powershell
backend\.venv\Scripts\python datasets\generate.py
backend\.venv\Scripts\python evaluation\benchmark.py
```

Measured on 2026-12-10 on a 4-thread Intel laptop with 8 GB RAM, Windows 10. Full output is in [evaluation/results.json](evaluation/results.json).

| Metric | Target | Measured |
|---|---|---|
| OCR character agreement, clean scans | 95%+ | 98.9% |
| Field accuracy, held-out text PDFs | 90%+ | 95.2% |
| Field accuracy, held-out scans | 90%+ | 93.3% |
| Field accuracy, development PDFs / scans | – | 100% / 97.1% |
| Duplicate detection F1 | 95%+ | **94.7%, below target** (precision 100%, recall 90%) |
| Peak backend RAM, including Tesseract | under 3 GB | 266 MB |
| Seconds per page, text PDF (median / p95) | measure | 0.06 / 0.15 |
| Seconds per page, scan (median / p95) | measure | 3.7 / 8.0 |

**Read these numbers with care.** The data is 30 synthetic invoices. The held-out layouts were not used to tune the rules, but the same author wrote both the layouts and the rules, so expect lower accuracy on real documents. "OCR character agreement" is measured against the source PDF's text, row by row.

## Known limitations

- **Invoice number labelled only "Number"** is not recognised. This caused every miss on one held-out layout; it is deliberately not patched, so the held-out score stays honest.
- **Thin monospaced receipts:** OCR can lose a decimal point. The totals check and low confidence flag these, but a receipt with no subtotal has no such check.
- Only page 1 is read. Line items are not extracted.
- English OCR only. Discounts or shipping charges will show as a totals mismatch.
- The spaCy vendor fallback is not exercised by the synthetic benchmark.
- The optional scikit-learn trained extractor is not implemented.

## Privacy and security

- Run locally, there is no authentication: keep it bound to `127.0.0.1` (the default). To put it online, use the hosted build below, which adds a password.
- The API rejects writes from other web origins and unknown `Host` headers.
- File types are checked by content, uploads are limited to 10 MB, and very large images are refused.
- Uploads and the database live in `backend/data/`, which Git ignores. They are not encrypted.
- Use synthetic documents, or ones you are authorised to process.

## Configuration

| Variable | Default |
|---|---|
| `INVOICEFLOW_DATA_DIR` | `backend/data` |
| `INVOICEFLOW_MAX_UPLOAD_MB` | `10` (the upload page also checks 10 MB) |
| `INVOICEFLOW_ORIGINS` | `http://localhost:3000,http://127.0.0.1:3000` |
| `INVOICEFLOW_HOSTS` | `localhost,127.0.0.1,testserver` |
| `TESSERACT_CMD` | found automatically |
| `NEXT_PUBLIC_API_URL` (frontend) | `http://127.0.0.1:8000` |

## License

[MIT](LICENSE)

## Screenshots (synthetic data)

![Dashboard](docs/screenshots/dashboard.png)
![Review](docs/screenshots/review.png)
![Analytics](docs/screenshots/analytics.png)

## Hosting (optional)

The `Dockerfile` runs the web app and the API as one service behind a sign-in page (username and password). On Railway:

1. Deploy the repository as one service. Leave **Root Directory** empty.
2. Add the variable `APP_PASSWORD` (12 characters or more). `APP_USER` is optional and defaults to `admin`.
3. Attach a volume mounted at `/data`. Without it, records are lost on every redeploy.
4. Under **Settings → Networking**, generate a domain.

There is one shared account, and wrong guesses are only slowed, not blocked, so use a long random password. Hosted documents are stored on the hosting provider's servers, so back up the volume.

## Credits

Icons: [Solar](https://www.figma.com/community/file/1166831539721848736) by 480 Design, licensed [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), via `@solar-icons/react`.
