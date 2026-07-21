import json
import logging
from pathlib import Path

from playwright.async_api import Page

from akhara_ocr.config import _ROOT_DIR

logger = logging.getLogger("akhara_ocr.utils")


async def dump_debug_html(page: Page, filename: str) -> None:
    """
    Dump the current HTML content of a Playwright page to the logs directory.
    Useful for capturing state when an element is missing or a timeout occurs.
    """
    try:
        html = await page.content()
        log_dir = _ROOT_DIR / "logs"
        log_dir.mkdir(parents=True, exist_ok=True)
        dump_path = log_dir / filename
        dump_path.write_text(html, encoding="utf-8")
        logger.error("Dumped HTML to %s", dump_path)
    except Exception as e:
        logger.error("Failed to dump HTML to %s: %s", filename, e)


def validate_json_block(json_text: str, filename: str) -> bool:
    """
    Validate that a given string parses as JSON.
    Logs an error but returns False if it fails, so the caller can decide
    whether to fail entirely or just warn and save the broken block anyway.
    """
    try:
        json.loads(json_text)
        return True
    except json.JSONDecodeError as e:
        logger.error(
            "JSON block for %s did not parse (%s) - saving it "
            "anyway for inspection, but check it by hand.",
            filename,
            e,
        )
        return False
