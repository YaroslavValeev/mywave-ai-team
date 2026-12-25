# syntax=docker/dockerfile:1
# Канон профилей: docs/CANONICAL-RUNTIME.md
#   target lite  — office-lite (requirements-minimal, rule_based)
#   target full  — office-full (requirements.txt + crewai, ORCHESTRATION_ENGINE=auto)
FROM python:3.11-slim AS base

WORKDIR /app
ENV PYTHONPATH=/app:/app/packages/shared-core
ENV ARTIFACTS_DIR=/app/app/artifacts
RUN mkdir -p app/artifacts/handoffs app/artifacts/reports app/artifacts/tasks

FROM base AS deps-lite
COPY requirements-minimal.txt requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

FROM base AS deps-full
COPY requirements.txt requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

FROM deps-lite AS lite
ARG APP_VERSION=dev
ARG APP_COMMIT_SHA=unknown
ARG APP_BUILD_TIMESTAMP=unknown
ENV APP_VERSION=${APP_VERSION}
ENV APP_COMMIT_SHA=${APP_COMMIT_SHA}
ENV APP_BUILD_TIMESTAMP=${APP_BUILD_TIMESTAMP}
LABEL org.opencontainers.image.version=${APP_VERSION} \
      org.opencontainers.image.revision=${APP_COMMIT_SHA} \
      org.opencontainers.image.created=${APP_BUILD_TIMESTAMP}
COPY . .
CMD ["python", "-m", "app.main"]

FROM deps-full AS full
ARG APP_VERSION=dev
ARG APP_COMMIT_SHA=unknown
ARG APP_BUILD_TIMESTAMP=unknown
ENV APP_VERSION=${APP_VERSION}
ENV APP_COMMIT_SHA=${APP_COMMIT_SHA}
ENV APP_BUILD_TIMESTAMP=${APP_BUILD_TIMESTAMP}
LABEL org.opencontainers.image.version=${APP_VERSION} \
      org.opencontainers.image.revision=${APP_COMMIT_SHA} \
      org.opencontainers.image.created=${APP_BUILD_TIMESTAMP}
COPY . .
CMD ["python", "-m", "app.main"]

# Default build target (office-lite)
FROM lite
