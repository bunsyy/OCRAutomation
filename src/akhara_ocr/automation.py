"""
Core automation logic for driving akhara.online's OCR feature with Playwright.
"""

from __future__ import annotations

import logging
from pathlib import Path

from playwright.async_api import (
    Browser,
    BrowserContext,
    Page,
    Playwright,
    async_playwright,
)
from playwright.async_api import (
    TimeoutError as PlaywrightTimeoutError,
)

from .config import LABELS, SETTINGS

logger = logging.getLogger("akhara_ocr")


class AkharaOCRError(RuntimeError):
    """Raised when a step of the automation fails in a way callers should see."""


class AkharaOCRClient:
    """
    Drives a headless (or headed) browser through akhara.online's guest OCR flow.

    Typical usage:

        async with AkharaOCRClient(headless=True) as client:
            text = await client.scan_image("photo.jpg")
            print(text)

    Or, to scan many images in one browser session (faster, since login/
    navigation only happens once):

        async with AkharaOCRClient() as client:
            for path in image_paths:
                text = await client.scan_image(path)
                ...
    """

    def __init__(
        self,
        headless: bool = SETTINGS.headless,
        default_timeout_ms: int = SETTINGS.default_timeout_ms,
        ocr_timeout_ms: int = SETTINGS.ocr_timeout_ms,
        slow_mo_ms: int = SETTINGS.slow_mo_ms,
    ) -> None:
        self.headless = headless
        self.default_timeout_ms = default_timeout_ms
        self.ocr_timeout_ms = ocr_timeout_ms
        self.slow_mo_ms = slow_mo_ms

        self._playwright: Playwright | None = None
        self._browser: Browser | None = None
        self._context: BrowserContext | None = None
        self._page: Page | None = None
        self._ready = False  # True once we're sitting on the OCR tab

    # -- context manager ---------------------------------------------------

    async def __aenter__(self) -> AkharaOCRClient:
        await self.start()
        return self

    async def __aexit__(self, exc_type, exc, tb) -> None:
        await self.close()

    # -- lifecycle -----------------------------------------------------------

    async def start(self) -> None:
        """Launch the browser and get to the OCR tab as a guest."""
        logger.info("Launching browser (headless=%s)", self.headless)
        self._playwright = await async_playwright().start()
        self._browser = await self._playwright.chromium.launch(
            headless=self.headless, slow_mo=self.slow_mo_ms
        )
        # Fresh context = no cookies/local storage, equivalent to incognito.
        self._context = await self._browser.new_context()
        self._page = await self._context.new_page()
        self._page.set_default_timeout(self.default_timeout_ms)

        await self._goto_ocr_tab()
        self._ready = True

    async def close(self) -> None:
        """Tear down the browser cleanly."""
        if self._context:
            await self._context.close()
        if self._browser:
            await self._browser.close()
        if self._playwright:
            await self._playwright.stop()
        self._ready = False
        logger.info("Browser closed")

    async def _goto_ocr_tab(self) -> None:
        assert self._page is not None
        page = self._page

        logger.info("Navigating to %s", LABELS.BASE_URL)
        await page.goto(LABELS.BASE_URL, wait_until="networkidle")

        # If the guest button is present, click it. If the site remembers a
        # prior session it may skip straight past the login screen, so we
        # don't hard-fail if it's missing.
        try:
            await page.click(f"text={LABELS.CONTINUE_AS_GUEST}", timeout=5000)
            logger.info("Clicked 'continue as guest'")
        except PlaywrightTimeoutError:
            logger.info("Guest button not found - assuming already past login")

        # Jump to the OCR tab in the bottom nav.
        await page.click(f"text={LABELS.NAV_OCR_TAB}")
        await page.wait_for_selector(f"text={LABELS.START_SCAN_BUTTON}")
        logger.info("On OCR tab, ready to scan")

    # -- core actions ----------------------------------------------------

    async def scan_image(self, image_path: str | Path) -> str:
        """
        Upload a single image and return the OCR'd text.

        Raises AkharaOCRError if the upload or OCR step fails or times out.
        """
        if not self._ready or self._page is None:
            raise AkharaOCRError("Client not started - use 'async with AkharaOCRClient() as c'")

        image_path = Path(image_path)
        if not image_path.exists():
            raise AkharaOCRError(f"Image not found: {image_path}")

        page = self._page
        logger.info("Scanning %s", image_path.name)

        # If we're looking at a previous result screen, reset first.
        if await page.locator(f"text={LABELS.RESCAN_BUTTON}").count() > 0:
            await page.click(f"text={LABELS.RESCAN_BUTTON}")
            await page.wait_for_selector(f"text={LABELS.START_SCAN_BUTTON}")

        await page.click(f"text={LABELS.START_SCAN_BUTTON}")

        try:
            async with page.expect_file_chooser(timeout=self.default_timeout_ms) as fc_info:
                await page.click(f"text={LABELS.SOURCE_IMAGE}")
            file_chooser = await fc_info.value
            await file_chooser.set_files(str(image_path))
        except PlaywrightTimeoutError as e:
            raise AkharaOCRError(f"Could not open file chooser for {image_path.name}: {e}") from e

        try:
            await page.wait_for_function(
                """(sel) => {
                    const el = document.querySelector(sel);
                    return el && el.value && el.value.trim().length > 0;
                }""",
                arg=LABELS.TEXTAREA,
                timeout=self.ocr_timeout_ms,
            )
        except PlaywrightTimeoutError as e:
            raise AkharaOCRError(
                f"OCR did not complete within {self.ocr_timeout_ms}ms for {image_path.name}"
            ) from e

        text = await page.eval_on_selector(LABELS.TEXTAREA, "el => el.value")
        logger.info("Got %d characters of OCR text for %s", len(text), image_path.name)
        return text

    async def scan_many(self, image_paths: list[str | Path]) -> dict[str, str]:
        """
        Scan several images in the same browser session.
        Returns {image_path_as_str: ocr_text}. Failures are logged and
        skipped rather than aborting the whole batch.
        """
        results: dict[str, str] = {}
        for path in image_paths:
            path = Path(path)
            try:
                results[str(path)] = await self.scan_image(path)
            except AkharaOCRError as e:
                logger.error("Skipping %s: %s", path.name, e)
        return results
