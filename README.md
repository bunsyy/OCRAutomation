# akhara-ocr-automation

Automates the guest OCR flow on [akhara.online](https://akhara.online/):
continue as guest → open the OCR tab → upload an image → read back the
recognized text. Built with [Playwright](https://playwright.dev/python/),
since the site is JS-rendered with native file-upload dialogs that plain
HTTP scraping can't drive.

## Project layout

```
akhara-ocr-automation/
├── pyproject.toml            # packaging + deps + tool config (pytest/ruff/black)
├── requirements.txt          # plain pip-installable runtime deps
├── requirements-dev.txt      # + test/lint tooling
├── .env.example              # documented env-var overrides
├── Makefile                  # make install / test / lint / format / run
├── .github/workflows/ci.yml  # lint + test on every push/PR
├── README.md
├── examples/
│   └── basic_usage.py        # minimal library-usage script
├── src/
│   └── akhara_ocr/           # the installable package (src-layout)
│       ├── __init__.py
│       ├── config.py         # labels/selectors + env-driven settings
│       ├── automation.py     # AkharaOCRClient - core Playwright logic
│       └── cli.py            # `akhara-ocr` command
└── tests/
    ├── test_config.py
    └── test_cli.py           # pure-logic tests, no browser/network needed
```

**Why this layout:**
- **`src/` layout** — keeps the installed package separate from the repo
  root, so tests run against the *installed* package, catching packaging
  bugs (missing files, broken imports) that a flat layout hides.
- **`config.py` isolated** — every Khmer button label and every timeout
  lives here. If the site's copy changes, this is the only file to touch.
- **Tests only cover pure logic** (arg parsing, path handling, env parsing)
  — not the live browser flow, which is inherently flaky/slow to run in CI
  and depends on a third-party site's current markup.
- **`pyproject.toml` as single source of truth** — packaging metadata and
  tool config (pytest, ruff, black) all live in one file instead of
  scattered `setup.cfg`/`pytest.ini`/`.flake8` files.

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate

make install-dev                 # editable install + dev tools + browser binary
# (equivalent to: pip install -e ".[dev]" && playwright install chromium)
```

Copy `.env.example` to `.env` if you want to override any default timeout
or run mode without touching code.

## Usage

### CLI

```bash
akhara-ocr photo.jpg
akhara-ocr photo1.jpg photo2.png
akhara-ocr --glob "photos/*.jpg" --output-dir results/
akhara-ocr photo.jpg --headed --slow-mo 250 -v   # debug: watch it click through
akhara-ocr photo.jpg --no-save                   # print only
```

Run `akhara-ocr --help` for the full option list.

### As a library

```python
import asyncio
from akhara_ocr import AkharaOCRClient

async def main():
    async with AkharaOCRClient(headless=True) as client:
        text = await client.scan_image("photo.jpg")
        print(text)

asyncio.run(main())
```

See `examples/basic_usage.py` for a runnable version.

## Development

```bash
make test      # pytest
make lint      # ruff check
make format    # black
```

CI (`.github/workflows/ci.yml`) runs lint + tests on Python 3.10–3.12 for
every push and PR.

## Notes

- **Guest scan quota**: the site shows a remaining-scan counter that ticks
  down per scan. Batch runs will burn through it — throttle if needed.
- **Fresh session each run**: each `AkharaOCRClient()` opens a brand-new
  browser context (no cookies/local storage), equivalent to incognito.
- **Timeouts**: OCR runs server-side and can take anywhere from a couple
  seconds to over a minute. Default is 90s; raise via `--timeout` or
  `AKHARA_OCR_TIMEOUT_MS` if you see timeouts on larger images.

## Troubleshooting

| Symptom | Fix |
|---|---|
| `Executable doesn't exist` on launch | Run `playwright install chromium` |
| Times out at "continue as guest" | Site copy changed — update `LABELS.CONTINUE_AS_GUEST` in `config.py` |
| Times out waiting for OCR result | Raise `--timeout`; check with `--headed` that the image actually uploaded |
| File chooser never opens | The image-source option in the modal may have moved — inspect with `--headed --slow-mo 300` |
