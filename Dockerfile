FROM python:3.12-slim

WORKDIR /app

RUN groupadd -r appuser && useradd --no-log-init -r -g appuser appuser

# Install only what's needed — no build tools
COPY pyproject.toml .
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -e ".[dev]" && \
    rm -rf /root/.cache/pip

# Copy only the application code
COPY bot.py config.py ./
COPY ezexplain/ ezexplain/
COPY i18n/ i18n/

RUN mkdir -p /app/data && chown -R appuser:appuser /app

USER appuser

CMD ["python", "bot.py"]
