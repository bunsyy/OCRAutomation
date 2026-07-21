FROM python:3.12-slim

# Playwright's Chromium needs these system libs even in a slim image.
RUN apt-get update && apt-get install -y --no-install-recommends \
    wget gnupg ca-certificates \
    libnss3 libnspr4 libatk1.0-0 libatk-bridge2.0-0 libcups2 libdrm2 \
    libxkbcommon0 libxcomposite1 libxdamage1 libxfixes3 libxrandr2 \
    libgbm1 libpango-1.0-0 libcairo2 libasound2 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Copy source first so setuptools can discover the package during install.
COPY pyproject.toml ./
COPY src ./src
RUN pip install --no-cache-dir -e ".[api]"
RUN playwright install chromium --with-deps

COPY prompts ./prompts
COPY alembic ./alembic
COPY alembic.ini ./
COPY config.yaml ./

ENV PYTHONPATH=/app/src

EXPOSE 8000

CMD ["python", "-m", "uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000"]
