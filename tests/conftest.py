"""
Shared pytest fixtures for the test suite.

The fake_akhara_page fixture drives Playwright against a minimal local HTML
page that mimics akhara.online's guest OCR DOM, allowing automation.py's
click/wait logic to be tested fully offline and deterministically —
no network contact, no guest scan quota consumed, no bot-detection risk.
"""

from __future__ import annotations

import pytest
from playwright.async_api import async_playwright

# ---------------------------------------------------------------------------
# Minimal HTML that reproduces the akhara.online OCR flow structure:
#   1. Guest button → shows nav bar
#   2. Nav OCR tab → shows OCR panel
#   3. "Start Scan" button → shows source modal
#   4. Source image option → triggers file chooser
#   5. After file selection (simulated) → textarea fills + Copy button appears
# ---------------------------------------------------------------------------
FAKE_AKHARA_HTML = """
<!DOCTYPE html>
<html>
<head><meta charset="utf-8"><title>Fake Akhara</title></head>
<body>
  <!-- Clipboard stub: navigator.clipboard is undefined on about:blank.
       This stub makes readText/writeText work in the test context. -->
  <script>
    (function() {
      let _clipboard = '';
      Object.defineProperty(navigator, 'clipboard', {
        value: {
          writeText: (text) => { _clipboard = text; return Promise.resolve(); },
          readText: () => Promise.resolve(_clipboard),
        },
        configurable: true,
      });
    })();
  </script>

  <!-- Landing screen -->
  <button id="btn-guest" onclick="showNav()">បន្តប្រើប្រាស់ជាភ្ញៀវ</button>

  <!-- Nav bar (hidden initially) -->
  <div id="nav" style="display:none">
    <span id="nav-ocr" onclick="showOcr()">OCR</span>
  </div>

  <!-- OCR panel (hidden initially) -->
  <div id="ocr-panel" style="display:none">
    <button id="btn-start" onclick="showModal()">ចាប់ផ្ដើមស្កេន OCR</button>

    <!-- Source-choice modal (hidden initially) -->
    <div id="modal" style="display:none">
      <span id="src-image" onclick="triggerFile()">រូបភាព</span>
      <span id="src-doc">ស្រង់ឯកសារ</span>
      <button id="btn-cancel">បោះបង់</button>
      <!-- Hidden real file input; AkharaOCRClient triggers this via expect_file_chooser -->
      <input type="file" id="file-input" style="display:none"
             onchange="setTimeout(finishOcr, 300)">
    </div>

    <!-- Result area (populated after OCR) -->
    <textarea id="result" style="display:none"></textarea>
    <button id="btn-rescan" style="display:none">ចាប់ផ្ដើម OCR ថ្មី</button>
    <button id="btn-copy" style="display:none"
            onclick="navigator.clipboard.writeText(document.getElementById('result').value)">
      ចម្លង
    </button>
  </div>

  <script>
    function showNav() {
      document.getElementById('nav').style.display = 'block';
    }
    function showOcr() {
      document.getElementById('ocr-panel').style.display = 'block';
    }
    function showModal() {
      document.getElementById('modal').style.display = 'block';
    }
    function triggerFile() {
      document.getElementById('file-input').click();
    }
    function finishOcr() {
      document.getElementById('modal').style.display = 'none';
      document.getElementById('result').style.display = 'block';
      document.getElementById('result').value = 'fake ocr text';
      document.getElementById('btn-copy').style.display = 'block';
    }
  </script>
</body>
</html>
"""


@pytest.fixture
async def fake_akhara_page():
    """
    A Playwright page pre-loaded with a minimal offline replica of akhara.online.
    Clipboard permissions are granted on the fixture's origin so the
    AkharaOCRClient's navigator.clipboard.readText() call succeeds.
    """
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context()
        await context.grant_permissions(["clipboard-read", "clipboard-write"])
        page = await context.new_page()
        await page.set_content(FAKE_AKHARA_HTML, wait_until="domcontentloaded")
        yield page
        await browser.close()
