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
from dataclasses import dataclass, field


@dataclass(frozen=True)
class ChatGPTLabels:
    BASE_URL: str = "https://chatgpt.com/"

    # Composer / send
    # Prompt textbox is the reliable "we're past any interstitial" signal;
    # STAY_LOGGED_OUT_TEXT is what we click to get there if a signup
    # popup blocks it first.
    STAY_LOGGED_OUT_TEXT: str = "Stay logged out"

    PROMPT_TEXTBOX: str = "#prompt-textarea"
    SEND_BUTTON: str = "button[data-testid='send-button'], button[data-composer-submit], button[aria-label='Send message']"
    STOP_BUTTON: str = "button[data-testid='stop-button'], button[aria-label='Stop generating']"

    # Assistant response container - the last one after a turn finishes.
    ASSISTANT_MESSAGE: str = "[data-message-author-role='assistant']"

    # Copy icon on each individual fenced code block's header (Markdown
    # block and JSON block each have their own). No data-testid on the
    # live site - matched by its aria-label instead.
    CODE_BLOCK_COPY_BUTTON: str = "button[aria-label='Copy']"

    # Turn-level "Copy response" button, below the whole message (NOT
    # inside the message container - it's a sibling). Kept as a fallback.
    COPY_RESPONSE_BUTTON: str = "button[data-testid='copy-turn-action-button']"


    COPY_RESPONSE_BUTTON: str = "button[data-testid='copy-turn-action-button']"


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
    COPY_BUTTON: str = "ចម្លង"  # "Copy"
    PROOFREAD_BUTTON: str = "ពិនិត្យអក្ខរាវិរុទ្ធ"  # "Proofread spelling"

    # Generic
    TEXTAREA: str = "textarea"


    TEXTAREA: str = "textarea"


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

    # -- ChatGPT step --------------------------------------------------
    # Fresh incognito-style context each run (like the OCR client) - no
    # login needed, chatgpt.com allows logged-out chat.
    prompt_file: str = os.getenv("CHATGPT_PROMPT_FILE", "prompts/prompt-chatgpt.md")
    chatgpt_response_timeout_ms: int = _env_int("CHATGPT_RESPONSE_TIMEOUT_MS", 120_000)
    chatgpt_navigation_timeout_ms: int = _env_int("CHATGPT_NAVIGATION_TIMEOUT_MS", 30_000)


    chatgpt_response_timeout_ms: int = _env_int("CHATGPT_RESPONSE_TIMEOUT_MS", 120_000)
    chatgpt_navigation_timeout_ms: int = _env_int("CHATGPT_NAVIGATION_TIMEOUT_MS", 30_000)


@dataclass(frozen=True)
class Config:
    """Single source of truth configuration for the automation."""
    chatgpt: ChatGPTLabels = field(default_factory=ChatGPTLabels)
    akhara: Labels = field(default_factory=Labels)
    settings: Settings = field(default_factory=Settings)


CONFIG = Config()
