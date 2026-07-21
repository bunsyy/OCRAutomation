"""
Offline tests for AkharaOCRClient.

Uses the fake_akhara_page fixture (see conftest.py) to drive the client's
click/wait/clipboard logic against a local HTML replica of akhara.online,
so these tests run without any network contact, bot-detection risk, or
guest-quota consumption.
"""

from __future__ import annotations

import pytest
from playwright.async_api import Page

from akhara_ocr.automation import AkharaOCRClient, AkharaOCRError


async def _make_injected_client(page: Page) -> AkharaOCRClient:
    """
    Build an AkharaOCRClient with an already-open page injected.
    Bypasses start() (which would navigate to the real site) so we can
    point the client at the fake fixture page instead.
    """
    client = AkharaOCRClient()
    client._page = page
    client._ready = True
    return client


@pytest.mark.asyncio
async def test_scan_image_returns_ocr_text(fake_akhara_page, tmp_path):
    """Full happy-path: upload a file, wait for OCR, read clipboard."""
    img = tmp_path / "sample.jpg"
    img.write_bytes(b"fake image bytes")

    client = await _make_injected_client(fake_akhara_page)
    # The fake page starts at the guest button; the client's scan_image
    # assumes _goto_ocr_tab() was already called (since _ready=True).
    # We manually navigate to the OCR panel in the fixture DOM.
    await fake_akhara_page.click("text=បន្តប្រើប្រាស់ជាភ្ញៀវ")
    await fake_akhara_page.click("text=OCR")

    text = await client.scan_image(img)
    assert text == "fake ocr text"


@pytest.mark.asyncio
async def test_scan_image_raises_on_missing_file(fake_akhara_page, tmp_path):
    """AkharaOCRError is raised immediately for a non-existent image path."""
    client = await _make_injected_client(fake_akhara_page)
    with pytest.raises(AkharaOCRError, match="Image not found"):
        await client.scan_image(tmp_path / "does_not_exist.jpg")


@pytest.mark.asyncio
async def test_scan_image_raises_when_not_started(tmp_path):
    """AkharaOCRError is raised if scan_image is called before start()."""
    img = tmp_path / "x.jpg"
    img.write_bytes(b"x")
    client = AkharaOCRClient()  # _ready is False
    with pytest.raises(AkharaOCRError, match="not started"):
        await client.scan_image(img)
