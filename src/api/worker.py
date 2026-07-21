"""
Shared browser worker.

Only one browser automation should touch ChatGPT at a time (see
chatgpt.py's bot-detection concerns - concurrent automated sessions from
the same server would only make that worse). So instead of spinning up a
fresh browser per request, the whole API process shares ONE running
AkharaOCRClient + ChatGPTClient pair, and requests queue for it.

Concurrency model:
- A bounded asyncio.Queue holds pending jobs (max size = API_SETTINGS.max_queue_depth).
- A single background task pulls jobs off the queue one at a time and
  runs them through the shared browsers, FIFO.
- If the queue is already full, submit_job() raises immediately (503)
  rather than growing the queue unboundedly.
- Each job has its own asyncio.Future that the worker resolves with either
  a result or an exception, so callers (FastAPI request handlers) can just
  `await` their specific job without touching queue internals.

This trades throughput for safety: at most one scan runs at a time,
system-wide, regardless of how many customers are hitting the API
concurrently. Given the sync-endpoint decision, this is the same
constraint customers already experience as "requests queue behind each
other" - this module is just where that queueing actually happens.
"""

from __future__ import annotations

import asyncio
import logging
import uuid
from dataclasses import dataclass, field
from pathlib import Path

from akhara_ocr.automation import AkharaOCRClient, AkharaOCRError
from akhara_ocr.chatgpt import ChatGPTClient, ChatGPTError
from akhara_ocr.config import CONFIG, DOCUMENT_TYPES

from .config import API_SETTINGS

logger = logging.getLogger("api.worker")


class WorkerError(RuntimeError):
    """Wraps AkharaOCRError/ChatGPTError so API code doesn't need to import both."""


@dataclass
class ScanJob:
    job_id: uuid.UUID
    image_path: Path
    prompt_text: str
    future: asyncio.Future = field(repr=False)
    doc_type: str | None = None  # Used to apply per-type timeouts


class BrowserWorker:
    """
    Owns the single long-lived browser pair and processes jobs off a queue.
    Call `start()` once at app startup and `stop()` at shutdown.

    Self-healing: if the browser crashes mid-job (TargetClosed, OOM, etc.),
    the worker detects it, tears down both clients, relaunches them, and
    continues draining the queue rather than failing all subsequent jobs.
    """

    def __init__(self) -> None:
        self._queue: asyncio.Queue[ScanJob] = asyncio.Queue(maxsize=API_SETTINGS.max_queue_depth)
        self._ocr_client: AkharaOCRClient | None = None
        self._chatgpt_client: ChatGPTClient | None = None
        self._worker_task: asyncio.Task | None = None
        self._started = False

    async def start(self) -> None:
        logger.info("Starting shared browser worker")
        await self._launch_clients()
        self._worker_task = asyncio.create_task(self._run())
        self._started = True
        logger.info("Browser worker ready")

    async def _launch_clients(self) -> None:
        """Create and start both browser clients. Called at startup and on self-heal."""
        self._ocr_client = AkharaOCRClient()
        await self._ocr_client.start()

        self._chatgpt_client = ChatGPTClient()
        await self._chatgpt_client.start()

    async def _teardown_clients(self) -> None:
        """Close both browser clients, ignoring errors during teardown."""
        if self._ocr_client is not None:
            try:
                await self._ocr_client.close()
            except Exception:
                pass
            self._ocr_client = None

        if self._chatgpt_client is not None:
            try:
                await self._chatgpt_client.close()
            except Exception:
                pass
            self._chatgpt_client = None

    async def stop(self) -> None:
        logger.info("Stopping browser worker")
        if self._worker_task is not None:
            self._worker_task.cancel()
            try:
                await self._worker_task
            except asyncio.CancelledError:
                pass
        await self._teardown_clients()
        self._started = False

    @property
    def queue_depth(self) -> int:
        return self._queue.qsize()

    def submit_job(
        self,
        image_path: Path,
        prompt_text: str,
        doc_type: str | None = None,
    ) -> asyncio.Future:
        """
        Enqueue a job and return its Future immediately. Raises WorkerError
        (caller should turn this into a 503) if the queue is already full
        rather than growing it unboundedly.
        """
        if not self._started:
            raise WorkerError("Browser worker is not running")

        future: asyncio.Future = asyncio.get_event_loop().create_future()
        job = ScanJob(
            job_id=uuid.uuid4(),
            image_path=image_path,
            prompt_text=prompt_text,
            future=future,
            doc_type=doc_type,
        )
        try:
            self._queue.put_nowait(job)
        except asyncio.QueueFull as e:
            raise WorkerError(
                f"Processing queue is full ({API_SETTINGS.max_queue_depth} jobs pending) "
                "- try again shortly."
            ) from e
        return future

    def _apply_per_type_timeouts(self, doc_type: str | None) -> None:
        """
        Update the shared clients' timeout attributes to reflect the
        per-document-type overrides configured in config.yaml.
        Falls back to global CONFIG.settings values when no override exists.
        """
        if self._ocr_client is None or self._chatgpt_client is None:
            return

        # Global fallbacks
        ocr_timeout = CONFIG.settings.ocr_timeout_ms
        chatgpt_timeout = CONFIG.settings.chatgpt_response_timeout_ms

        if doc_type is not None:
            doc_cfg = DOCUMENT_TYPES.get(doc_type)
            if doc_cfg is not None:
                ocr_timeout = doc_cfg.timeouts.get("ocr", ocr_timeout)
                chatgpt_timeout = doc_cfg.timeouts.get("chatgpt_response", chatgpt_timeout)

        self._ocr_client.ocr_timeout_ms = ocr_timeout
        self._chatgpt_client.response_timeout_ms = chatgpt_timeout

    def _is_browser_crash(self, exc: Exception) -> bool:
        """Return True if the exception indicates a dead browser connection."""
        msg = str(exc).lower()
        return any(
            phrase in msg
            for phrase in ("target closed", "connection closed", "browser has been closed")
        )

    async def _run(self) -> None:
        """Background loop: pulls one job at a time, runs it, resolves its future."""
        while True:
            job = await self._queue.get()
            try:
                logger.info("Processing job %s (%s)", job.job_id, job.image_path.name)
                assert self._ocr_client is not None
                assert self._chatgpt_client is not None

                self._apply_per_type_timeouts(job.doc_type)

                ocr_text = await self._ocr_client.scan_image(job.image_path)
                result = await self._chatgpt_client.ask(job.prompt_text, ocr_text)
                if not job.future.cancelled():
                    job.future.set_result({"ocr_text": ocr_text, **result})

            except (AkharaOCRError, ChatGPTError) as e:
                logger.error("Job %s failed: %s", job.job_id, e)
                if self._is_browser_crash(e):
                    logger.warning(
                        "Browser crash detected on job %s — attempting self-heal", job.job_id
                    )
                    await self._teardown_clients()
                    try:
                        await self._launch_clients()
                        logger.info("Browser worker self-healed successfully")
                    except Exception as heal_exc:
                        logger.exception("Self-heal failed: %s", heal_exc)
                if not job.future.cancelled():
                    job.future.set_exception(WorkerError(str(e)))

            except Exception as e:  # noqa: BLE001 - must not let one bad job kill the worker loop
                logger.exception("Job %s failed unexpectedly", job.job_id)
                if self._is_browser_crash(e):
                    logger.warning(
                        "Browser crash detected on job %s — attempting self-heal", job.job_id
                    )
                    await self._teardown_clients()
                    try:
                        await self._launch_clients()
                        logger.info("Browser worker self-healed successfully")
                    except Exception as heal_exc:
                        logger.exception("Self-heal failed: %s", heal_exc)
                if not job.future.cancelled():
                    job.future.set_exception(WorkerError(f"Unexpected error: {e}"))

            finally:
                self._queue.task_done()


# Single process-wide instance, created at import time but not started
# until the FastAPI lifespan hook calls start().
worker = BrowserWorker()
