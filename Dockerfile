FROM python:3.12-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

RUN addgroup --system app && adduser --system --ingroup app app

COPY pyproject.toml README.md ./
COPY app ./app
COPY telegram_bot ./telegram_bot

RUN python -m pip install --upgrade pip setuptools wheel \
    && python -m pip install --no-build-isolation .

USER app

CMD ["python", "-m", "app.main"]
