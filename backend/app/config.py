import os
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
MAX_UPLOAD_BYTES = int(os.environ.get("INVOICEFLOW_MAX_UPLOAD_MB", "10")) * 1024 * 1024
ALLOWED_ORIGINS = os.environ.get(
    "INVOICEFLOW_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000"
).split(",")
# Guards the local API against DNS rebinding.
ALLOWED_HOSTS = os.environ.get("INVOICEFLOW_HOSTS", "localhost,127.0.0.1,testserver").split(",")


def data_dir() -> Path:
    return Path(os.environ.get("INVOICEFLOW_DATA_DIR") or BACKEND_DIR / "data")
