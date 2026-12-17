# syntax=docker/dockerfile:1.7
# Septicdue production image: gunicorn + WhiteNoise, runs as an unprivileged user.

ARG PYTHON_VERSION=3.13

FROM python:${PYTHON_VERSION}-slim AS build
ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /src
COPY pyproject.toml README.md LICENSE ./
COPY septicdue ./septicdue
RUN pip wheel --wheel-dir /wheels .

FROM python:${PYTHON_VERSION}-slim
ARG VERSION=dev
ARG BUILD_NUMBER=dev
ARG GIT_SHA=""
ARG BUILD_DATE=""

LABEL org.opencontainers.image.title="Septicdue" \
      org.opencontainers.image.description="Septic maintenance tracking a county can run itself" \
      org.opencontainers.image.source="https://github.com/lobojoel2003/Septicdue" \
      org.opencontainers.image.licenses="AGPL-3.0-or-later" \
      org.opencontainers.image.version="${VERSION}" \
      org.opencontainers.image.revision="${GIT_SHA}" \
      org.opencontainers.image.created="${BUILD_DATE}"

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    DJANGO_SETTINGS_MODULE=septicdue.settings \
    SEPTICDUE_STATIC_ROOT=/app/static \
    SEPTICDUE_MEDIA_ROOT=/data/media \
    SEPTICDUE_BUILD_NUMBER=${BUILD_NUMBER} \
    SEPTICDUE_GIT_SHA=${GIT_SHA} \
    SEPTICDUE_BUILD_DATE=${BUILD_DATE}

RUN useradd --system --uid 10001 --create-home --home-dir /app septicdue \
 && mkdir -p /data/media \
 && chown -R septicdue:septicdue /data

COPY --from=build /wheels /wheels
RUN pip install --no-index --find-links=/wheels septicdue \
 && rm -rf /wheels \
 && SEPTICDUE_SECRET_KEY=collectstatic-only python -m septicdue collectstatic --noinput -v0

COPY --chmod=0755 docker/entrypoint.sh /usr/local/bin/septicdue-entrypoint

USER septicdue
WORKDIR /app
VOLUME ["/data"]
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
  CMD python -c "import sys, urllib.request; sys.exit(urllib.request.urlopen('http://127.0.0.1:8000/healthz', timeout=4).status != 200)"

ENTRYPOINT ["septicdue-entrypoint"]
CMD ["web"]
