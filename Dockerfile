FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app

COPY pyproject.toml ./
COPY pipelines ./pipelines
COPY ml_risk ./ml_risk
RUN pip install --no-cache-dir .

# Numeric UID so Kubernetes can enforce runAsNonRoot.
RUN useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin ews \
    && mkdir /data && chown ews /data
USER 10001

ENV EWS_OUT_DIR=/data/out
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=3s \
  CMD python -c "import urllib.request as u; u.urlopen('http://127.0.0.1:8080/healthz')"

# The CronJob overrides this with: python -m pipelines.flow
CMD ["python", "-m", "pipelines.serve"]
