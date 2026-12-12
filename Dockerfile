ARG PYTHON_IMAGE=python:3.12-slim
FROM ${PYTHON_IMAGE}

WORKDIR /app

COPY pyproject.toml README.md ./
COPY src ./src
RUN --mount=type=cache,target=/root/.cache/pip pip install .

COPY kb ./kb

ENV MPLCONFIGDIR=/tmp/matplotlib \
    VIBMCP_KB=/app/kb \
    VIBMCP_KB_INDEX=/app/data/kb_index \
    VIBMCP_OUT=/app/output

RUN mkdir -p /app/data /app/output && chown 10001:10001 /app/data /app/output
USER 10001:10001
EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=3s --retries=3 CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/healthz', timeout=2)"

CMD ["uvicorn", "vibmcp.api:app", "--host", "0.0.0.0", "--port", "8000"]
