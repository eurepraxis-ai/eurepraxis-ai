# HTTP API. The investigation itself still runs in the Rust CLI.
FROM python:3.12-slim

WORKDIR /src
COPY . .
RUN pip install --no-cache-dir uv \
    && uv sync --package eurepraxis-api --no-dev --frozen

EXPOSE 8000
CMD ["uv", "run", "--no-dev", "--package", "eurepraxis-api", "uvicorn", "eurepraxis_api.main:app", "--host", "0.0.0.0", "--port", "8000"]
