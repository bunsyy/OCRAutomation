"""
Central place for every selector/label used to drive akhara.online, plus
runtime settings that can be overridden via environment variables (see
`.env.example`).

The site's UI is in Khmer and has no stable `data-testid` / `id` attributes
visible from the outside, so we drive it by visible text. If the site copy
changes, this is the only file that should need editing.
"""

from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Labels:
    BASE_URL: str = "https://akhara.online/"

    # Landing / login page
    CONTINUE_AS_GUEST: str = "បន្តប្រើប្រាស់ជាភ្ញៀវ"

    # Bottom nav bar
    NAV_OCR_TAB: str = "OCR"

    # OCR page
    START_SCAN_BUTTON: str = "ចាប់ផ្ដើមស្កេន OCR"

    # Modal: choose source
    SOURCE_DOCUMENT: str = "ស្រង់ឯកសារ"  # "Extract from document"
    SOURCE_IMAGE: str = "រូបភាព"  # "Image"
    SOURCE_CAMERA: str = "ថតរូប"  # "Take photo"
    MODAL_CANCEL: str = "បោះបង់"  # "Cancel"

    # Post-scan actions
    RESCAN_BUTTON: str = "ចាប់ផ្ដើម OCR ថ្មី"  # "Start new OCR"
    COPY_BUTTON: str = "ចម្លងអត្ថបទ OCR"  # "Copy OCR text"
    PROOFREAD_BUTTON: str = "ពិនិត្យអក្ខរាវិរុទ្ធ"  # "Proofread spelling"

    # Generic
    TEXTAREA: str = "textarea"


LABELS = Labels()


def _env_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None or raw == "":
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def _env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None or raw == "":
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    """
    Runtime settings, overridable via environment variables so behavior can
    change per-environment (CI, local debugging, production) without editing
    code. Load a `.env` file yourself (e.g. with `python-dotenv`) before
    importing this module if you want file-based overrides.
    """

    headless: bool = _env_bool("AKHARA_HEADLESS", True)
    default_timeout_ms: int = _env_int("AKHARA_DEFAULT_TIMEOUT_MS", 15_000)
    # Page loads (especially first load / cold start) can be slower than
    # ordinary in-page clicks, so this gets its own, longer default.
    navigation_timeout_ms: int = _env_int("AKHARA_NAVIGATION_TIMEOUT_MS", 30_000)
    ocr_timeout_ms: int = _env_int("AKHARA_OCR_TIMEOUT_MS", 90_000)
    slow_mo_ms: int = _env_int("AKHARA_SLOW_MO_MS", 0)
    # Buffer to let CSS slide/fade transitions (e.g. the source-choice modal)
    # actually finish before clicking, since transform-based animations can
    # fool Playwright's "stable bounding box" actionability check.
    modal_settle_ms: int = _env_int("AKHARA_MODAL_SETTLE_MS", 400)
    # Fixed wait after the photo is selected, before we click "Copy OCR
    # text". We no longer poll the textarea for a value, so this needs to
    # be long enough for server-side OCR to actually finish.
    post_select_wait_ms: int = _env_int("AKHARA_POST_SELECT_WAIT_MS", 15_000)
    output_dir: str = os.getenv("AKHARA_OUTPUT_DIR", "ocr_results")


SETTINGS = Settings()
