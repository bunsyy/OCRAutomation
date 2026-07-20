"""
Settings for the API service layer. Kept separate from akhara_ocr/config.py
(which stays scoped to the browser-automation clients) so the CLI tool
keeps working standalone without needing a database.
"""

from __future__ import annotations

import os
from dataclasses import dataclass


def _env_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None or raw == "":
        return default
    try:
        return int(raw)
    except ValueError:
        return default


@dataclass(frozen=True)
class ApiSettings:
    database_url: str = os.getenv(
        "DATABASE_URL",
        "postgresql+asyncpg://akhara:akhara@localhost:5432/akhara_ocr",
    )
    # Max time (ms) a request will wait in the processing queue + actual
    # OCR/ChatGPT work before the API gives up and returns 504. This is a
    # hard ceiling on the "sync request" UX tradeoff - without it, a
    # backed-up queue means requests hang indefinitely.
    request_timeout_ms: int = _env_int("API_REQUEST_TIMEOUT_MS", 240_000)
    # Max images allowed to sit in the queue at once. Once full, new
    # requests get a fast 503 instead of piling on top of an already
    # deep queue.
    max_queue_depth: int = _env_int("API_MAX_QUEUE_DEPTH", 5)
    max_upload_bytes: int = _env_int("API_MAX_UPLOAD_BYTES", 15 * 1024 * 1024)  # 15MB


API_SETTINGS = ApiSettings()
