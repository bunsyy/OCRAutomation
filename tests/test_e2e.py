"""
Live canary tests — marked e2e, never run in PR CI.

These do the MINIMUM necessary to detect if akhara.online or chatgpt.com
have changed their DOM in a way that would break our selectors. They do NOT:
  - Upload real images
  - Run OCR (would consume the guest scan quota)
  - Send messages to ChatGPT (would risk bot detection)

They DO:
  - Confirm the guest button is reachable on akhara.online after JS renders
  - Confirm the ChatGPT prompt textarea exists on the logged-out page

Run with:
    .venv/bin/python -m pytest -v -m e2e --tracing=on

Excluded from PR CI via: pytest -m "not e2e"
"""

from __future__ import annotations

import pytest
from playwright.async_api import async_playwright, TimeoutError as PlaywrightTimeoutError

from akhara_ocr.config import CONFIG



@pytest.mark.e2e
async def test_akhara_guest_button_clickable():
    """
    Verify that the 'continue as guest' button is present and
    visible on the live akhara.online site after JS hydration.
    """
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context()
        page = await context.new_page()

        await page.goto(
            CONFIG.akhara.BASE_URL,
            wait_until="domcontentloaded",
            timeout=CONFIG.settings.navigation_timeout_ms,
        )

        # The site is JS-rendered; wait for the button to actually appear
        # rather than checking immediately after domcontentloaded.
        try:
            await page.wait_for_selector(
                f"text={CONFIG.akhara.CONTINUE_AS_GUEST}",
                state="visible",
                timeout=CONFIG.settings.default_timeout_ms,
            )
        except PlaywrightTimeoutError:
            pytest.fail(
                f"Guest button '{CONFIG.akhara.CONTINUE_AS_GUEST}' never appeared "
                f"on {CONFIG.akhara.BASE_URL} within {CONFIG.settings.default_timeout_ms}ms. "
                f"The site copy may have changed — check the live site and update "
                f"config.yaml if needed."
            )
        finally:
            await browser.close()


@pytest.mark.e2e
async def test_chatgpt_prompt_textbox_exists():
    """
    Verify that the ChatGPT prompt textbox is reachable from the
    logged-out flow (i.e., we're not fully redirected to a login wall).
    """
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context()
        page = await context.new_page()

        await page.goto(
            CONFIG.chatgpt.BASE_URL,
            wait_until="domcontentloaded",
            timeout=CONFIG.settings.navigation_timeout_ms,
        )

        # Let any client-side redirect (interstitial vs real auth route) settle.
        await page.wait_for_timeout(3_000)

        # Attempt to dismiss interstitial (may or may not appear)
        try:
            await page.click(
                f"text={CONFIG.chatgpt.STAY_LOGGED_OUT_TEXT}", timeout=5_000
            )
        except Exception:
            pass

        try:
            await page.wait_for_selector(
                CONFIG.chatgpt.PROMPT_TEXTBOX,
                state="visible",
                timeout=CONFIG.settings.default_timeout_ms,
            )
        except PlaywrightTimeoutError:
            pytest.fail(
                f"ChatGPT prompt textbox never appeared. "
                f"Currently on: {page.url}. "
                f"Selector used: {CONFIG.chatgpt.PROMPT_TEXTBOX}. "
                f"This may indicate bot detection or a selector change."
            )
        finally:
            await browser.close()
