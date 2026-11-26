FROM python:3.11-slim
WORKDIR /app
COPY pyproject.toml ./
COPY quote_desk ./quote_desk
RUN pip install --no-cache-dir '.[mcp]' && useradd --create-home appuser
COPY data ./data
COPY examples ./examples
RUN mkdir runtime && chown appuser:appuser runtime
USER appuser
ENTRYPOINT ["quote-desk"]
