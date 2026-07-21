# Agent Rules and Guidelines

## Enforce Module Execution for Python

**Rule:** 
You must ALWAYS use the module execution format (`python3 -m <module>`) or absolute virtual environment execution (`.venv/bin/python -m <module>`) when running Python scripts, CLI tools, or testing frameworks. 

**DO NOT** execute naked entrypoints (e.g., `akhara-ocr`, `pytest`, `uvicorn`). 
**DO** execute them as modules (e.g., `.venv/bin/python -m akhara_ocr.cli`, `.venv/bin/python -m pytest`, `.venv/bin/python -m uvicorn`).

**Reason:**
This guarantees the execution uses the correct Python interpreter (the local `.venv`) and avoids `$PATH` resolution errors (like `command not found`) or dependency issues.

## Expected Workflow

When the user asks to run or test a script, follow these mappings:
1. **CLI Execution**: Instead of `akhara-ocr photo.jpg`, use `.venv/bin/python -m akhara_ocr.cli photo.jpg`.
2. **Gradio UI**: Instead of `akhara-ocr-ui`, use `.venv/bin/python -m akhara_ocr.app`.
3. **Tests**: Instead of `make test` or `pytest`, use `.venv/bin/python -m pytest tests`.
4. **FastAPI**: Instead of `uvicorn api.main:app`, use `.venv/bin/python -m uvicorn api.main:app`.
5. **Admin CLI**: Use `.venv/bin/python -m api.admin_cli <command>`.
