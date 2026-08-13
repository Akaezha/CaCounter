FROM python:3.12-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY pyproject.toml README.md ./
COPY app ./app
COPY Noya ./Noya

RUN python -m pip install --upgrade pip setuptools wheel \
    && python -m pip install --no-build-isolation .

RUN playwright install --with-deps chromium

CMD ["python", "-m", "Noya.main"]
