FROM python:3.14.2-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
COPY pyproject.toml ./
COPY src ./src
RUN python -m pip install --no-cache-dir . \
    && useradd --create-home --uid 10001 sentinel \
    && mkdir /workspace && chown sentinel:sentinel /workspace
USER sentinel
ENTRYPOINT ["data-sentinel"]
CMD ["--help"]
