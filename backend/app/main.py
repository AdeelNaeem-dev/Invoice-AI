from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse

from ai.ocr import find_tesseract, ocr_mode

from .config import ALLOWED_HOSTS, ALLOWED_ORIGINS
from .db.database import init_db
from .routes import analytics, invoices
from .worker import worker


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    worker.start()
    yield
    worker.stop()


app = FastAPI(title="InvoiceFlow AI", version="0.1.0", lifespan=lifespan)


@app.middleware("http")
async def block_cross_site_writes(request: Request, call_next):
    # CORS alone does not stop another website from POSTing a form to a local server.
    origin = request.headers.get("origin")
    if request.method not in ("GET", "HEAD", "OPTIONS") and origin:
        same_origin = origin == f"{request.url.scheme}://{request.url.netloc}"  # /docs
        if origin not in ALLOWED_ORIGINS and not same_origin:
            return JSONResponse({"detail": "Origin not allowed"}, status_code=403)
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=["content-type"],
    expose_headers=["content-disposition"],
)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=ALLOWED_HOSTS)
app.include_router(invoices.router)
app.include_router(analytics.router)


@app.get("/api/health")
def health():
    return {"status": "ok", "tesseract": find_tesseract() is not None, "ocr_mode": ocr_mode()}
