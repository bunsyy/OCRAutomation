import pytest
from akhara_ocr.utils import validate_json_block

def test_validate_json_block_valid():
    valid_json = '{"key": "value", "list": [1, 2, 3]}'
    assert validate_json_block(valid_json, "test.json") is True

def test_validate_json_block_invalid():
    invalid_json = '{"key": "value", "list": [1, 2, 3]'  # missing closing brace
    assert validate_json_block(invalid_json, "test.json") is False

def test_validate_json_block_empty():
    assert validate_json_block("", "test.json") is False

def test_validate_json_block_whitespace():
    assert validate_json_block("   ", "test.json") is False
