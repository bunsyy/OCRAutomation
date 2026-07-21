"""
Automation for pasting an OCR result into ChatGPT's web UI and getting the
converted Markdown+JSON back.

Like AkharaOCRClient, this uses a fresh, cookie-less browser context every
run (equivalent to incognito) - chatgpt.com allows sending messages while
logged out, so no persistent profile or login step is needed.

Tradeoff worth knowing: logged-out chat has a lower message-length/rate
limit and no memory across runs. If you hit throttling on long OCR text or
big batches, that's the signal to switch to an authenticated session
instead.

# IMPORTANT - selector fragility: the CSS selectors in `CONFIG.chatgpt`
# are tightly coupled to chatgpt.com's live DOM. If they change classes
# or attributes (e.g. for A/B tests or site updates), these selectors
# will break and `wait_for_selector` will timeout.
#
# If you get timeouts during the ChatGPT step, inspect the live site in
# a fresh incognito window and update the selectors in `CONFIG.chatgpt`
# accordingly (same pattern as akhara_ocr/config.py's `CONFIG.akhara`).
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
from .utils import dump_debug_html

logger = logging.getLogger("akhara_ocr.chatgpt")


class ChatGPTError(RuntimeError):
    """Raised when a step of the ChatGPT automation fails in a way callers should see."""


class ChatGPTClient:
    """
    Drives chatgpt.com through a persistent browser profile.

    Typical usage:

        async with ChatGPTClient() as client:
            reply = await client.ask(prompt_text, ocr_text)
            print(reply)
    """

    def __init__(
        self,
        headless: bool = True,
        base_url: str = CONFIG.chatgpt.BASE_URL,
        navigation_timeout_ms: int = CONFIG.settings.chatgpt_navigation_timeout_ms,
        response_timeout_ms: int = CONFIG.settings.chatgpt_response_timeout_ms,
        slow_mo_ms: int = CONFIG.settings.slow_mo_ms,
    ) -> None:
        self.headless = headless
        self.base_url = base_url
        self.navigation_timeout_ms = navigation_timeout_ms
        self.response_timeout_ms = response_timeout_ms
        self.slow_mo_ms = slow_mo_ms

        self._playwright: Playwright | None = None
        self._browser: Browser | None = None
        self._context: BrowserContext | None = None
        self._page: Page | None = None
        self._ready = False

    # -- context manager ---------------------------------------------------

    async def __aenter__(self) -> ChatGPTClient:
        await self.start()
        return self

    async def __aexit__(self, exc_type, exc, tb) -> None:
        await self.close()

    # -- lifecycle -----------------------------------------------------------

    async def start(self) -> None:
        """Launch a fresh, cookie-less browser context and open chatgpt.com."""
        logger.info("Launching browser for ChatGPT (headless=%s)", self.headless)
        self._playwright = await async_playwright().start()
        self._browser = await self._playwright.chromium.launch(
            headless=self.headless, slow_mo=self.slow_mo_ms
        )
        # Fresh context = no cookies/local storage, equivalent to incognito.
        # chatgpt.com allows sending messages while logged out, so no login
        # step is needed - just a lower message-length/rate limit than an
        # authenticated session.
        self._context = await self._browser.new_context()
        # Reading the response back off the clipboard (via the site's own
        # Copy button) requires clipboard access.
        await self._context.grant_permissions(
            ["clipboard-read", "clipboard-write"],
            origin=self.base_url.rstrip("/"),
        )
        self._page = await self._context.new_page()
        self._page.set_default_timeout(self.navigation_timeout_ms)

        await self._page.goto(
            self.base_url,
            wait_until="domcontentloaded",
            timeout=self.navigation_timeout_ms,
        )
        # Let any client-side redirect (interstitial vs. real auth route)
        # settle before we inspect where we actually ended up.
        await self._page.wait_for_timeout(1_000)
        landed_url = self._page.url
        logger.info("Landed on %s after navigating to %s", landed_url, self.base_url)

        if "chatgpt.com" not in landed_url or "/auth" in landed_url or "login" in landed_url:
            # We were actually redirected off the chat page to a distinct
            # login route - not just shown an overlay on top of it. A
            # "Stay logged out" click can't fix this: that button lives on
            # chatgpt.com's own interstitial, not on an auth page, so
            # clicking blind here would just fail or click the wrong thing.
            #
            # This is also a different problem than a UI change: you
            # confirmed a real incognito tab reaches the chat box fine from
            # here, so an automated context landing on a login route
            # instead is most likely OpenAI's bot/anti-abuse detection
            # flagging the automated browser, not a missing button.
            raise ChatGPTError(
                f"Redirected to a login route ({landed_url}) instead of the chat "
                "page, even though a real incognito browser reaches the chat box "
                "fine from here. This looks like automated-browser detection "
                "rather than a missing 'Stay logged out' click - Playwright's "
                "default Chromium has a detectable automation fingerprint that "
                "manual incognito doesn't. Fixing this reliably needs either an "
                "authenticated session (the persistent-profile approach from "
                "earlier) or anti-fingerprinting measures, which is a bigger "
                "change than a selector fix - let me know which direction you "
                "want to take before I build further on the logged-out path."
            )

        # Same-page interstitial case: still on chatgpt.com, chat box just
        # hasn't rendered yet behind a "Stay logged out" prompt.
        try:
            await self._page.click(
                f"text={CONFIG.chatgpt.STAY_LOGGED_OUT_TEXT}", timeout=5_000
            )
            logger.info("Clicked 'Stay logged out'")
        except PlaywrightTimeoutError:
            logger.info("No 'Stay logged out' interstitial appeared - continuing")
            
        # Try to dismiss any new auth modals (like modal-no-auth-login) that might intercept clicks
        try:
            await self._page.keyboard.press("Escape")
        except Exception:
            pass

        try:
            await self._page.wait_for_selector(
                CONFIG.chatgpt.PROMPT_TEXTBOX, timeout=self.navigation_timeout_ms
            )
        except PlaywrightTimeoutError as e:
            await dump_debug_html(self._page, "chatgpt_textbox_error.html")
            raise ChatGPTError(
                f"Prompt textbox never appeared (currently on {self._page.url}) - "
                f"the logged-out flow may have changed. HTML dumped to logs. "
                f"Try --headed to see what's actually on screen."
            ) from e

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
        logger.info("ChatGPT browser closed")

    # -- core actions ----------------------------------------------------

    async def ask(self, prompt: str, ocr_text: str) -> dict[str, str]:
        """
        Start a new chat, send `prompt` + `ocr_text` as one message, wait for
        the reply to finish streaming, and return its two code blocks as
        {"markdown": ..., "json": ...} (unfenced - just the raw content of
        each block).
        """
        if not self._ready or self._page is None:
            raise ChatGPTError("Client not started - use 'async with ChatGPTClient() as c'")

        page = self._page

        # Fresh chat each call, so prior turns in this session don't bleed
        # into context for the next document.
        await page.goto(
            self.base_url,
            wait_until="domcontentloaded",
            timeout=self.navigation_timeout_ms,
        )

        message = f"{prompt}\n\n---\n\nOCR text:\n\n{ocr_text}"

        # Log the full compiled prompt so it can be inspected if ChatGPT misbehaves
        log_dir = Path(__file__).resolve().parent.parent.parent / "logs"
        log_dir.mkdir(parents=True, exist_ok=True)
        prompt_log = log_dir / "chatgpt_prompt.txt"
        prompt_log.write_text(message, encoding="utf-8")
        logger.info(
            "Compiled prompt written to logs/chatgpt_prompt.txt (%d chars, %d lines)",
            len(message),
            message.count("\n") + 1,
        )

        logger.info(f"Looking for prompt textbox to send message using selector: {CONFIG.chatgpt.PROMPT_TEXTBOX}")
        try:
            textbox = page.locator(CONFIG.chatgpt.PROMPT_TEXTBOX)
            await textbox.wait_for(state="visible", timeout=self.navigation_timeout_ms)
            await textbox.click()
            # fill() is instant and avoids per-character key events choking
            # on a very long pasted OCR block.
            await textbox.fill(message)
            
            logger.info(f"Clicking send button: {CONFIG.chatgpt.SEND_BUTTON}")
            await page.click(CONFIG.chatgpt.SEND_BUTTON)
        except PlaywrightTimeoutError as e:
            raise ChatGPTError(f"Could not send message to ChatGPT: {e}") from e

        # Instead of waiting for stop/pause buttons to appear and disappear (which
        # can be flaky if ChatGPT changes the button to "Pause" mid-stream), we
        # simply wait for the final "Copy" button to appear on the assistant's
        # message, which reliably indicates the turn is completely finished.
        logger.info("Waiting for ChatGPT to finish generating both code blocks...")
        try:
            # Wait for the assistant message container to appear first
            await page.wait_for_selector(
                CONFIG.chatgpt.ASSISTANT_MESSAGE, state="visible", timeout=self.navigation_timeout_ms
            )
            
            last_message = page.locator(CONFIG.chatgpt.ASSISTANT_MESSAGE).last
            
            # The prompt asks for exactly 2 code blocks (Markdown, then JSON).
            # We wait for the Copy button on the SECOND code block to appear.
            # This ensures generation of both blocks is completely finished.
            code_block_copy_buttons = last_message.locator(CONFIG.chatgpt.CODE_BLOCK_COPY_BUTTON)
            await code_block_copy_buttons.nth(1).wait_for(
                state="visible", timeout=self.response_timeout_ms
            )
            logger.info("ChatGPT finished generating both code blocks.")
        except PlaywrightTimeoutError as e:
            # Dump the HTML and text content to debug what ChatGPT actually sent
            html = await page.content()
            try:
                text_content = await last_message.text_content()
            except Exception:
                text_content = "Could not extract text"
                
            log_dir = Path(__file__).resolve().parent.parent.parent / "logs"
            log_dir.mkdir(parents=True, exist_ok=True)
            (log_dir / "chatgpt_format_error.txt").write_text(text_content or "", encoding="utf-8")
            await dump_debug_html(page, "chatgpt_format_error.html")
            logger.error("Dumped ChatGPT text to logs/chatgpt_format_error.txt")
            
            raise ChatGPTError(
                f"ChatGPT response did not finish within {self.response_timeout_ms}ms "
                f"or it did not generate exactly 2 code blocks. Check logs/chatgpt_format_error.txt"
            ) from e

        blocks: list[str] = []
        for i in range(2):
            button = code_block_copy_buttons.nth(i)
            await button.scroll_into_view_if_needed()
            try:
                await button.click(timeout=self.navigation_timeout_ms)
            except PlaywrightTimeoutError as e:
                raise ChatGPTError(f"Could not click copy button on code block {i + 1}: {e}") from e

            # Wait a tiny bit for the clipboard to receive the text
            await page.wait_for_timeout(200)
            
            try:
                block_text = await page.evaluate("() => navigator.clipboard.readText()")
            except Exception as e:
                raise ChatGPTError(f"Could not read clipboard for code block {i + 1}: {e}") from e

            blocks.append(block_text)

        markdown_text, json_text = blocks
        logger.info(
            "Copied ChatGPT response: %d chars markdown, %d chars json",
            len(markdown_text),
            len(json_text),
        )

        # Log the final ChatGPT response before exit
        import json
        log_dir = Path(__file__).resolve().parent.parent.parent / "logs"
        log_dir.mkdir(parents=True, exist_ok=True)
        response_log = log_dir / "chatgpt_response.json"
        response_log.write_text(
            json.dumps({"markdown": markdown_text, "json": json_text}, indent=2, ensure_ascii=False),
            encoding="utf-8"
        )
        logger.info("Logged ChatGPT response to logs/chatgpt_response.json")

        return {"markdown": markdown_text, "json": json_text}
