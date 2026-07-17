"""
Unit tests for config.py. These don't touch the network or a browser -
they only check env-var parsing and the label constants.
"""

import importlib

from akhara_ocr import config as config_module


def test_labels_are_nonempty_strings():
    labels = config_module.LABELS
    for field_name in labels.__dataclass_fields__:
        value = getattr(labels, field_name)
        assert isinstance(value, str)
        assert value.strip() != ""


def test_env_bool_parsing(monkeypatch):
    monkeypatch.setenv("AKHARA_HEADLESS", "false")
    reloaded = importlib.reload(config_module)
    assert reloaded.SETTINGS.headless is False

    monkeypatch.setenv("AKHARA_HEADLESS", "true")
    reloaded = importlib.reload(config_module)
    assert reloaded.SETTINGS.headless is True

    # restore default state for other tests in the same process
    monkeypatch.delenv("AKHARA_HEADLESS", raising=False)
    importlib.reload(config_module)


def test_env_int_parsing(monkeypatch):
    monkeypatch.setenv("AKHARA_OCR_TIMEOUT_MS", "12345")
    reloaded = importlib.reload(config_module)
    assert reloaded.SETTINGS.ocr_timeout_ms == 12345

    monkeypatch.delenv("AKHARA_OCR_TIMEOUT_MS", raising=False)
    importlib.reload(config_module)


def test_env_int_falls_back_on_bad_value(monkeypatch):
    monkeypatch.setenv("AKHARA_OCR_TIMEOUT_MS", "not-a-number")
    reloaded = importlib.reload(config_module)
    assert reloaded.SETTINGS.ocr_timeout_ms == 90_000  # default

    monkeypatch.delenv("AKHARA_OCR_TIMEOUT_MS", raising=False)
    importlib.reload(config_module)
