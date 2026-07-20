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
  root, so tests run against the _installed_ package, catching packaging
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

# Optional: To use the Gradio Web UI, install the UI dependencies:
python3 -m pip install -e ".[ui]"
```

Copy `.env.example` to `.env` if you want to override any default timeout
or run mode without touching code.

## Usage

### CLI

```bash
akhara-ocr photo.jpg
akhara-ocr photo1.jpg photo2.png
akhara-ocr --glob "photos/*.jpg" --output-dir results/
akhara-ocr photo.jpg --type gasoline-price       # process with specific prompt template
akhara-ocr photo.jpg --headed --slow-mo 250 -v   # debug: watch it click through
akhara-ocr photo.jpg --no-save                   # print only
```

Run `akhara-ocr --help` for the full option list.

### Web UI (Gradio)

If you installed the `[ui]` dependencies, you can launch a local, interactive web interface to scan documents and view the structured results:

```bash
akhara-ocr-ui
```

This will start a local web server (usually at `http://127.0.0.1:7860`). Open it in your browser to upload an image and process it.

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

| Symptom                              | Fix                                                                                         |
| ------------------------------------ | ------------------------------------------------------------------------------------------- |
| `Executable doesn't exist` on launch | Run `playwright install chromium`                                                           |
| Times out at "continue as guest"     | Site copy changed — update `LABELS.CONTINUE_AS_GUEST` in `config.py`                        |
| Times out waiting for OCR result     | Raise `--timeout`; check with `--headed` that the image actually uploaded                   |
| File chooser never opens             | The image-source option in the modal may have moved — inspect with `--headed --slow-mo 300` |

---

## API Service

The project also ships a FastAPI subscription API that wraps the same browser
pipeline: `POST /v1/scan` accepts an image upload and returns the OCR text plus
the ChatGPT-converted Markdown and JSON blocks.

### Architecture

- **One shared browser pair** (`src/api/worker.py`) — a single `AkharaOCRClient` +
  `ChatGPTClient` serving all customers, one job at a time via a bounded FIFO queue.
- **Sync endpoint** — the HTTP request blocks until processing finishes (or times out
  with `504`). Queue full → `503`. Quota exceeded → `429`.
- **API keys** — `sk_live_...` prefix, SHA-256 hashed at rest. Plaintext shown once
  at creation time, never stored.
- **Plan tiers** — `free` (10/mo), `starter` (100/mo), `pro` (1000/mo). Managed via
  `admin_cli.py` until Stripe lands.
- **PostgreSQL** — three tables (`customers`, `api_keys`, `usage_records`) managed
  with Alembic.

### Quickstart (Docker Compose)

```bash
# 1. Start Postgres + API
docker compose up --build

# 2. Run migrations (first time only)
docker compose exec api alembic upgrade head

# 3. Create a customer and API key
docker compose exec api python -m api.admin_cli create-customer alice@example.com --plan starter
docker compose exec api python -m api.admin_cli create-key <customer_id_from_above> --label "alice's key"
# ↑ plaintext key is printed once – save it now

# 4. Scan an image
curl -X POST http://localhost:8000/v1/scan \
  -H "X-API-Key: sk_live_..." \
  -F "file=@photo.jpg" \
  -F "type=gasoline-price"  # optional, maps to specific prompt
```

Response:

```json
{
  "ocr_text": "...",
  "markdown": "...",
  "json": "..."
}
```

`GET /health` returns `{"status": "ok", "queue_depth": N}`.

### Local development (without Docker)

```bash
pip install -e ".[api]"
# start postgres separately, then:
DATABASE_URL=postgresql+asyncpg://akhara:akhara@localhost:5432/akhara_ocr \
  alembic upgrade head
uvicorn api.main:app --host 0.0.0.0 --port 8000
```

### Admin CLI reference

```bash
python -m api.admin_cli create-customer <email> [--plan free|starter|pro]
python -m api.admin_cli create-key <customer_id> [--label "..."]
python -m api.admin_cli list-customers
```

> **⚠️ Known limitation**: the service depends on browser automation against
> akhara.online and chatgpt.com, neither of which offers an official API.
> UI changes on either site can break the service without notice. Monitor it.
