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

from .config import CONFIG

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
        headless: bool = CONFIG.settings.headless,
        default_timeout_ms: int = CONFIG.settings.default_timeout_ms,
        ocr_timeout_ms: int = CONFIG.settings.ocr_timeout_ms,
        slow_mo_ms: int = CONFIG.settings.slow_mo_ms,
        navigation_timeout_ms: int = CONFIG.settings.navigation_timeout_ms,
        modal_settle_ms: int = CONFIG.settings.modal_settle_ms,
        post_select_wait_ms: int = CONFIG.settings.post_select_wait_ms,
    ) -> None:
        self.headless = headless
        self.default_timeout_ms = default_timeout_ms
        self.ocr_timeout_ms = ocr_timeout_ms
        self.slow_mo_ms = slow_mo_ms
        self.navigation_timeout_ms = navigation_timeout_ms
        self.modal_settle_ms = modal_settle_ms
        self.post_select_wait_ms = post_select_wait_ms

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
            headless=self.headless, slow_mo=self.slow_mo_ms,
            args=["--incognito"]
        )
        # Fresh context = no cookies/local storage, equivalent to incognito.
        self._context = await self._browser.new_context()
        # Reading the "Copy OCR text" button's output back requires clipboard
        # access. Grant it up front for the site's origin so the later
        # navigator.clipboard.readText() call doesn't hit a permission
        # prompt (which headless Chromium can't answer anyway).
        await self._context.grant_permissions(
            ["clipboard-read", "clipboard-write"],
            origin=CONFIG.akhara.BASE_URL.rstrip("/"),
        )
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

        logger.info("Navigating to %s", CONFIG.akhara.BASE_URL)
        # "networkidle" waits for a stretch of zero network activity, which
        # many sites (analytics beacons, polling, websockets) never fully
        # reach - causing spurious timeouts even once the page is usable.
        # "domcontentloaded" + waiting for a real element is more reliable.
        await page.goto(
            CONFIG.akhara.BASE_URL,
            wait_until="domcontentloaded",
            timeout=self.navigation_timeout_ms,
        )

        # If the guest button is present, click it. If the site remembers a
        # prior session it may skip straight past the login screen, so we
        # don't hard-fail if it's missing.
        try:
            await page.click(f"text={CONFIG.akhara.CONTINUE_AS_GUEST}", timeout=self.navigation_timeout_ms)
            logger.info("Clicked 'continue as guest'")
        except PlaywrightTimeoutError:
            logger.info("Guest button not found - assuming already past login")

        # Jump to the OCR tab in the bottom nav.
        logger.info(f"Looking for '{CONFIG.akhara.NAV_OCR_TAB}' tab to click")
        await page.click(f"text={CONFIG.akhara.NAV_OCR_TAB}")
        logger.info(f"Waiting for '{CONFIG.akhara.START_SCAN_BUTTON}' to appear")
        try:
            await page.wait_for_selector(f"text={CONFIG.akhara.START_SCAN_BUTTON}", timeout=self.navigation_timeout_ms)
        except PlaywrightTimeoutError as e:
            html = await page.content()
            log_dir = Path(__file__).resolve().parent.parent.parent / "logs"
            log_dir.mkdir(parents=True, exist_ok=True)
            (log_dir / "akhara_nav_error.html").write_text(html, encoding="utf-8")
            logger.error("Dumped Akhara HTML to logs/akhara_nav_error.html")
            raise AkharaOCRError(f"Could not find start scan button. HTML dumped to logs. Error: {e}") from e
            
        logger.info("On OCR tab, ready to scan")

    # -- core actions ----------------------------------------------------

    async def scan_image(self, image_path: str | Path) -> str:
        """
        Upload a single image and return the OCR'd text.

        Rather than polling the textarea for a value, this waits a fixed
        `post_select_wait_ms` after the photo is selected, then clicks the
        site's own "Copy OCR text" button and reads the result back off the
        system clipboard.

        Raises AkharaOCRError if the upload, copy, or clipboard-read step
        fails or times out.
        """
        if not self._ready or self._page is None:
            raise AkharaOCRError("Client not started - use 'async with AkharaOCRClient() as c'")

        image_path = Path(image_path)
        if not image_path.exists():
            raise AkharaOCRError(f"Image not found: {image_path}")

        page = self._page
        logger.info("Scanning %s", image_path.name)

        # If we're looking at a previous result screen, reset first.
        logger.info(f"Checking if '{CONFIG.akhara.RESCAN_BUTTON}' is present")
        if await page.locator(f"text={CONFIG.akhara.RESCAN_BUTTON}").count() > 0:
            logger.info(f"Clicking '{CONFIG.akhara.RESCAN_BUTTON}'")
            await page.click(f"text={CONFIG.akhara.RESCAN_BUTTON}")
            logger.info(f"Waiting for '{CONFIG.akhara.START_SCAN_BUTTON}' to appear")
            await page.wait_for_selector(f"text={CONFIG.akhara.START_SCAN_BUTTON}")

        logger.info(f"Clicking '{CONFIG.akhara.START_SCAN_BUTTON}'")
        await page.click(f"text={CONFIG.akhara.START_SCAN_BUTTON}")

        try:
            # The source-choice modal slides up via a CSS transform. Playwright's
            # actionability check can consider an element "stable" after two
            # frames with the same bounding box - but a transform-animated
            # element can report the same box mid-animation (transform doesn't
            # affect layout), so it may click too early and miss the button or
            # hit the backdrop instead. Explicitly wait for visibility, then
            # give the slide animation a short buffer to actually finish.
            logger.info(f"Waiting for source choice modal: '{CONFIG.akhara.SOURCE_IMAGE}'")
            source_image = page.get_by_text(CONFIG.akhara.SOURCE_IMAGE, exact=True).first
            await source_image.wait_for(state="visible", timeout=self.default_timeout_ms)
            await page.wait_for_timeout(self.modal_settle_ms)

            async with page.expect_file_chooser(timeout=self.default_timeout_ms) as fc_info:
                await source_image.click()
            file_chooser = await fc_info.value
            await file_chooser.set_files(str(image_path))
        except PlaywrightTimeoutError as e:
            html = await page.content()
            log_dir = Path(__file__).resolve().parent.parent.parent / "logs"
            log_dir.mkdir(parents=True, exist_ok=True)
            (log_dir / "akhara_modal_error.html").write_text(html, encoding="utf-8")
            logger.error("Dumped Akhara HTML to logs/akhara_modal_error.html")
            raise AkharaOCRError(f"Could not open file chooser for {image_path.name}. HTML dumped. Error: {e}") from e

        logger.info("Waiting up to %dms for OCR to complete (polling textarea)", self.ocr_timeout_ms)
        try:
            await page.wait_for_function(
                """() => {
                    if (window.__lastTextLength === undefined) {
                        window.__lastTextLength = -1;
                        window.__stableCount = 0;
                    }
                    let currentLen = 0;
                    const els = document.querySelectorAll('textarea');
                    for (const el of els) {
                        const val = el.value || el.textContent || '';
                        if (val.trim().length > currentLen) {
                            currentLen = val.trim().length;
                        }
                    }
                    if (currentLen > 0) {
                        if (currentLen === window.__lastTextLength) {
                            window.__stableCount++;
                            // Wait for ~20 frames of stability (usually ~2 seconds)
                            if (window.__stableCount >= 20) return true;
                        } else {
                            window.__lastTextLength = currentLen;
                            window.__stableCount = 0;
                        }
                    }
                    return false;
                }""",
                timeout=self.ocr_timeout_ms,
            )
        except PlaywrightTimeoutError as e:
            html = await page.content()
            log_dir = Path(__file__).resolve().parent.parent.parent / "logs"
            log_dir.mkdir(parents=True, exist_ok=True)
            (log_dir / "akhara_ocr_timeout.html").write_text(html, encoding="utf-8")
            logger.error("Dumped Akhara HTML to logs/akhara_ocr_timeout.html")
            raise AkharaOCRError(f"OCR did not finish within {self.ocr_timeout_ms}ms. HTML dumped.") from e

        logger.info(f"Clicking copy button: '{CONFIG.akhara.COPY_BUTTON}'")
        try:
            await page.click(f"text={CONFIG.akhara.COPY_BUTTON}", timeout=self.default_timeout_ms)
        except PlaywrightTimeoutError as e:
            html = await page.content()
            log_dir = Path(__file__).resolve().parent.parent.parent / "logs"
            log_dir.mkdir(parents=True, exist_ok=True)
            (log_dir / "akhara_copy_error.html").write_text(html, encoding="utf-8")
            logger.error("Dumped Akhara HTML to logs/akhara_copy_error.html")
            raise AkharaOCRError(
                f"Copy button never appeared for {image_path.name} "
                f"- OCR may not have finished. HTML dumped."
            ) from e

        try:
            text = await page.evaluate("() => navigator.clipboard.readText()")
        except Exception as e:
            raise AkharaOCRError(
                f"Could not read clipboard after copying result for {image_path.name}: {e}"
            ) from e

        logger.info(
            "Got %d characters of OCR text for %s (via clipboard)", len(text), image_path.name
        )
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
