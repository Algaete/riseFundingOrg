FROM python:3.13-slim-bookworm@sha256:f0fa218d5b06f9b9235024fa061cde2cb141f726de52134471053d2d9b5324a3
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_DISABLE_PIP_VERSION_CHECK=1
COPY tools/editorial_worker/requirements.lock /app/requirements.lock
RUN pip install --no-cache-dir --require-hashes --only-binary=:all: -r /app/requirements.lock \
    && useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin worker
COPY tools/offline_ai/ /app/tools/offline_ai/
COPY tools/editorial_worker/ /app/tools/editorial_worker/
COPY database/Migrations/048_world_country_catalog.sql /app/database/Migrations/
COPY frontend/funding-platform-web/src/i18n/catalogs/countries-en.ts frontend/funding-platform-web/src/i18n/catalogs/countries-es.ts /app/frontend/funding-platform-web/src/i18n/catalogs/
USER 10001
ENTRYPOINT ["python", "/app/tools/editorial_worker/azure_transport.py"]
