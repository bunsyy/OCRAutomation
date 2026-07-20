"""
Central configuration for the Akhara OCR automation.

All selectors, labels, document types, and paths are loaded from
`config.yaml` at the project root. Edit that file to change site selectors,
add document types, or adjust paths — no Python changes needed.

Runtime performance knobs (timeouts, headless mode, etc.) are still
overridable via environment variables; see `.env.example`.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml


# ---------------------------------------------------------------------------
# Project root (two levels up from this file: src/akhara_ocr/ -> root)
# ---------------------------------------------------------------------------
_ROOT_DIR = Path(__file__).resolve().parent.parent.parent


def _load_yaml_config() -> dict[str, Any]:
    """Load config.yaml from the project root. Returns an empty dict on failure."""
    cfg_path = _ROOT_DIR / "config.yaml"
    if not cfg_path.exists():
        return {}
    with cfg_path.open(encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


_YAML = _load_yaml_config()


# ---------------------------------------------------------------------------
# Document types loaded from config.yaml
# ---------------------------------------------------------------------------

class DocumentTypeConfig:
    """Typed view of a single document_types entry from config.yaml."""

    def __init__(self, key: str, data: dict[str, Any]) -> None:
        self.key = key
        self.label: str = data.get("label", key)
        self.prompt: str = data.get("prompt", "")
        self.output_subdir: str = data.get("output_subdir", key)
        self.photo_subdir: str = data.get("photo_subdir", key)
        # Per-type timeout overrides (fall back to global timeouts via Settings)
        self.timeouts: dict[str, int] = data.get("timeouts", {})


def _load_document_types() -> dict[str, DocumentTypeConfig]:
    raw = _YAML.get("document_types", {})
    return {k: DocumentTypeConfig(k, v) for k, v in raw.items()}


DOCUMENT_TYPES: dict[str, DocumentTypeConfig] = _load_document_types()

# Convenience: a simple {key: prompt_path} map, compatible with existing code
TYPE_PROMPT_MAP: dict[str, str] = {k: v.prompt for k, v in DOCUMENT_TYPES.items()}


# ---------------------------------------------------------------------------
# Path config from config.yaml (with fallback defaults)
# ---------------------------------------------------------------------------

class PathConfig:
    def __init__(self, data: dict[str, Any]) -> None:
        self.ocr_results: str = data.get("ocr_results", "ocr_results")
        self.photos: str = data.get("photos", "photo")
        self.logs: str = data.get("logs", "logs")
        self.prompts: str = data.get("prompts", "prompts")


PATHS = PathConfig(_YAML.get("paths", {}))


# ---------------------------------------------------------------------------
# Akhara site labels - loaded from config.yaml `akhara:` section
# ---------------------------------------------------------------------------
_AK = _YAML.get("akhara", {})


@dataclass(frozen=True)
class Labels:
    BASE_URL: str = _AK.get("base_url", "https://akhara.online/")

    # Landing / login page
    CONTINUE_AS_GUEST: str = _AK.get("continue_as_guest", "បន្តប្រើប្រាស់ជាភ្ញៀវ")

    # Bottom nav bar
    NAV_OCR_TAB: str = _AK.get("nav_ocr_tab", "OCR")

    # OCR page
    START_SCAN_BUTTON: str = _AK.get("start_scan_button", "ចាប់ផ្ដើមស្កេន OCR")

    # Modal: choose source
    SOURCE_DOCUMENT: str = _AK.get("source_document", "ស្រង់ឯកសារ")
    SOURCE_IMAGE: str = _AK.get("source_image", "រូបភាព")
    SOURCE_CAMERA: str = _AK.get("source_camera", "ថតរូប")
    MODAL_CANCEL: str = _AK.get("modal_cancel", "បោះបង់")

    # Post-scan actions
    RESCAN_BUTTON: str = _AK.get("rescan_button", "ចាប់ផ្ដើម OCR ថ្មី")
    COPY_BUTTON: str = _AK.get("copy_button", "ចម្លង")
    PROOFREAD_BUTTON: str = _AK.get("proofread_button", "ពិនិត្យអក្ខរាវិរុទ្ធ")

    # Generic
    TEXTAREA: str = _AK.get("textarea", "textarea")


# ---------------------------------------------------------------------------
# ChatGPT selectors - loaded from config.yaml `chatgpt:` section
# ---------------------------------------------------------------------------
_CGP = _YAML.get("chatgpt", {})


@dataclass(frozen=True)
class ChatGPTLabels:
    BASE_URL: str = _CGP.get("base_url", "https://chatgpt.com/")

    # Text of the "Stay logged out" interstitial link (if shown)
    STAY_LOGGED_OUT_TEXT: str = _CGP.get("stay_logged_out_text", "Stay logged out")

    # Prompt input box
    PROMPT_TEXTBOX: str = _CGP.get("prompt_textbox", "#prompt-textarea")

    # Send and stop buttons
    SEND_BUTTON: str = _CGP.get(
        "send_button",
        "button[data-testid='send-button'], button[data-composer-submit], button[aria-label='Send message']",
    )
    STOP_BUTTON: str = _CGP.get(
        "stop_button",
        "button[data-testid='stop-button'], button[aria-label='Stop generating']",
    )

    # Assistant message container
    ASSISTANT_MESSAGE: str = _CGP.get("assistant_message", "[data-message-author-role='assistant']")

    # Copy button inside each fenced code block
    CODE_BLOCK_COPY_BUTTON: str = _CGP.get("code_block_copy_button", "button[aria-label='Copy']")

    # Turn-level copy button (fallback)
    COPY_RESPONSE_BUTTON: str = _CGP.get(
        "copy_response_button", "button[data-testid='copy-turn-action-button']"
    )


# ---------------------------------------------------------------------------
# Runtime settings (env-var overridable)
# ---------------------------------------------------------------------------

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


_TIMEOUTS = _YAML.get("timeouts", {})

@dataclass(frozen=True)
class Settings:
    """
    Runtime settings, overridable via environment variables so behavior can
    change per-environment (CI, local debugging, production) without editing
    code. Load a `.env` file yourself (e.g. with `python-dotenv`) before
    importing this module if you want file-based overrides.
    """

    headless: bool = _env_bool("AKHARA_HEADLESS", True)
    default_timeout_ms: int = _env_int("AKHARA_DEFAULT_TIMEOUT_MS", _TIMEOUTS.get("default", 15_000))
    navigation_timeout_ms: int = _env_int("AKHARA_NAVIGATION_TIMEOUT_MS", _TIMEOUTS.get("navigation", 30_000))
    ocr_timeout_ms: int = _env_int("AKHARA_OCR_TIMEOUT_MS", _TIMEOUTS.get("ocr", 90_000))
    slow_mo_ms: int = _env_int("AKHARA_SLOW_MO_MS", 0)
    modal_settle_ms: int = _env_int("AKHARA_MODAL_SETTLE_MS", _TIMEOUTS.get("modal_settle", 400))
    post_select_wait_ms: int = _env_int("AKHARA_POST_SELECT_WAIT_MS", _TIMEOUTS.get("post_select_wait", 15_000))
    output_dir: str = os.getenv("AKHARA_OUTPUT_DIR", "ocr_results")

    prompt_file: str = os.getenv("CHATGPT_PROMPT_FILE", "prompts/prompt-chatgpt.md")
    chatgpt_response_timeout_ms: int = _env_int("CHATGPT_RESPONSE_TIMEOUT_MS", _TIMEOUTS.get("chatgpt_response", 120_000))
    chatgpt_navigation_timeout_ms: int = _env_int("CHATGPT_NAVIGATION_TIMEOUT_MS", _TIMEOUTS.get("chatgpt_navigation", 30_000))


# ---------------------------------------------------------------------------
# Single unified CONFIG object
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Config:
    """Single source of truth configuration for the automation."""
    chatgpt: ChatGPTLabels = field(default_factory=ChatGPTLabels)
    akhara: Labels = field(default_factory=Labels)
    settings: Settings = field(default_factory=Settings)


CONFIG = Config()
