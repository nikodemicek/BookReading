FROM python:3.12-slim-bookworm AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /usr/src/app

RUN apt-get update && apt-get install -y --no-install-recommends \
    libgl1 \
    libglib2.0-0 \
    libgomp1 \
    && rm -rf /var/lib/apt/lists/*

FROM base AS builder

ENV POETRY_VIRTUALENVS_IN_PROJECT=true \
    POETRY_NO_INTERACTION=1

RUN pip install --no-cache-dir "poetry==2.2.1"

COPY pyproject.toml poetry.lock ./
RUN poetry install --only main --no-root --no-ansi

FROM base AS runtime

ENV VIRTUAL_ENV=/usr/src/app/.venv \
    PATH="/usr/src/app/.venv/bin:$PATH"

COPY --from=builder /usr/src/app/.venv /usr/src/app/.venv
COPY app/ ./app/

EXPOSE 80

CMD ["python", "-m", "app.main"]
