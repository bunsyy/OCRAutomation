"""
FastAPI service: image in, OCR + ChatGPT-converted Markdown/JSON out.

Run with:
    uvicorn api.main:app --host 0.0.0.0 --port 8000

See README for the Docker Compose setup (Postgres + this app together).
"""

from __future__ import annotations

import asyncio
import logging
import tempfile
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, File, Form, HTTPException, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from .auth import get_current_customer
from .config import API_SETTINGS
from .db import get_db
from .models import ApiKey, Customer
from .quota import check_quota, record_usage
from .worker import WorkerError, worker
from akhara_ocr.config import DOCUMENT_TYPES, _ROOT_DIR

logger = logging.getLogger("api.main")

ALLOWED_IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp"}


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Starting up: launching shared browser worker")
    await worker.start()
    yield
    logger.info("Shutting down: closing shared browser worker")
    await worker.stop()


app = FastAPI(
    title="Akhara OCR + ChatGPT Pipeline API",
    version="1.0.0",
    lifespan=lifespan,
)


@app.get("/health")
async def health() -> dict:
    return {"status": "ok", "queue_depth": worker.queue_depth}


@app.post("/v1/scan")
async def scan(
    file: UploadFile = File(...),
    type: str | None = Form(None),
    db: AsyncSession = Depends(get_db),
    auth: tuple[Customer, ApiKey] = Depends(get_current_customer),
) -> dict:
    """
    Upload an image, get back OCR text + the ChatGPT-converted Markdown and
    JSON blocks. Synchronous: the request blocks until the shared browser
    worker has processed this job (queued behind any other in-flight jobs).
    """
    customer, api_key = auth

    if file.content_type not in ALLOWED_IMAGE_TYPES:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=f"Unsupported content type '{file.content_type}'. "
            f"Allowed: {', '.join(sorted(ALLOWED_IMAGE_TYPES))}",
        )

    await check_quota(db, customer)

    contents = await file.read()
    if len(contents) > API_SETTINGS.max_upload_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File exceeds max size of {API_SETTINGS.max_upload_bytes} bytes",
        )

    if type is not None:
        if type not in DOCUMENT_TYPES:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"Unknown type '{type}'. Available types: "
                    f"{', '.join(DOCUMENT_TYPES.keys())}"
                ),
            )
        doc_cfg = DOCUMENT_TYPES[type]
        prompt_file = _ROOT_DIR / doc_cfg.prompt
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"A document 'type' is required. Available types: "
                f"{', '.join(DOCUMENT_TYPES.keys())}"
            ),
        )

    if not prompt_file.exists():
        # Config/deployment error, not a customer error - 500 not 400.
        logger.error("Prompt file missing at %s", prompt_file)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Server misconfiguration: prompt file not found",
        )
    prompt_text = prompt_file.read_text(encoding="utf-8")

    suffix = Path(file.filename or "upload.jpg").suffix or ".jpg"
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
        tmp.write(contents)
        tmp_path = Path(tmp.name)

    start_time = time.monotonic()
    succeeded = False
    try:
        try:
            future = worker.submit_job(tmp_path, prompt_text, doc_type=type)
        except WorkerError as e:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(e)
            ) from e

        try:
            result = await asyncio.wait_for(future, timeout=API_SETTINGS.request_timeout_ms / 1000)
        except asyncio.TimeoutError as e:
            raise HTTPException(
                status_code=status.HTTP_504_GATEWAY_TIMEOUT,
                detail=f"Processing did not finish within {API_SETTINGS.request_timeout_ms}ms",
            ) from e
        except WorkerError as e:
            raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(e)) from e

        succeeded = True
        return result
    finally:
        tmp_path.unlink(missing_ok=True)
        duration_ms = int((time.monotonic() - start_time) * 1000)
        await record_usage(db, customer.id, api_key.id, duration_ms, succeeded)
