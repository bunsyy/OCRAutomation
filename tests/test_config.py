"""
Unit tests for config.py. These don't touch the network or a browser -
they only check env-var parsing, label constants, and that all declared
prompt files actually exist on disk.
"""

import importlib
from pathlib import Path

from akhara_ocr import config as config_module
from akhara_ocr.config import CONFIG, DOCUMENT_TYPES, _ROOT_DIR


def test_labels_are_nonempty_strings():
    labels = CONFIG.akhara
    for field_name in labels.__dataclass_fields__:
        value = getattr(labels, field_name)
        assert isinstance(value, str), f"{field_name} should be a str"
        assert value.strip() != "", f"{field_name} should not be empty"


def test_env_bool_parsing(monkeypatch):
    monkeypatch.setenv("AKHARA_HEADLESS", "false")
    reloaded = importlib.reload(config_module)
    assert reloaded.CONFIG.settings.headless is False

    monkeypatch.setenv("AKHARA_HEADLESS", "true")
    reloaded = importlib.reload(config_module)
    assert reloaded.CONFIG.settings.headless is True

    # restore default state for other tests in the same process
    monkeypatch.delenv("AKHARA_HEADLESS", raising=False)
    importlib.reload(config_module)


def test_env_int_parsing(monkeypatch):
    monkeypatch.setenv("AKHARA_OCR_TIMEOUT_MS", "12345")
    reloaded = importlib.reload(config_module)
    assert reloaded.CONFIG.settings.ocr_timeout_ms == 12345

    monkeypatch.delenv("AKHARA_OCR_TIMEOUT_MS", raising=False)
    importlib.reload(config_module)


def test_env_int_falls_back_on_bad_value(monkeypatch):
    monkeypatch.setenv("AKHARA_OCR_TIMEOUT_MS", "not-a-number")
    reloaded = importlib.reload(config_module)
    # Should fall back to the yaml/default value, not crash
    assert isinstance(reloaded.CONFIG.settings.ocr_timeout_ms, int)

    monkeypatch.delenv("AKHARA_OCR_TIMEOUT_MS", raising=False)
    importlib.reload(config_module)


def test_all_prompt_files_exist():
    """Every document type declared in config.yaml must have its prompt file on disk.
    This is the single most valuable static check - it would have caught the
    TYPE_PROMPT_MAP bug before it ever shipped."""
    missing = []
    for key, doc_cfg in DOCUMENT_TYPES.items():
        prompt_path = _ROOT_DIR / doc_cfg.prompt
        if not prompt_path.exists():
            missing.append(f"{key}: {prompt_path}")
    assert not missing, (
        "The following document types reference prompt files that do not exist:\n"
        + "\n".join(missing)
    )


def test_document_types_have_required_fields():
    """Each document type must define a non-empty label and prompt."""
    for key, doc_cfg in DOCUMENT_TYPES.items():
        assert doc_cfg.label, f"Document type '{key}' has an empty label"
        assert doc_cfg.prompt, f"Document type '{key}' has an empty prompt path"


def test_chatgpt_labels_are_nonempty_strings():
    labels = CONFIG.chatgpt
    for field_name in labels.__dataclass_fields__:
        value = getattr(labels, field_name)
        assert isinstance(value, str), f"ChatGPT label {field_name} should be a str"
        assert value.strip() != "", f"ChatGPT label {field_name} should not be empty"
