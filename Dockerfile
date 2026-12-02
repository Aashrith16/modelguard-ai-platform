FROM python:3.12.6-slim-bookworm@sha256:ad48727987b259854d52241fac3bc633574364867b8e20aec305e6e7f4028b26 AS build
WORKDIR /build
COPY runtime-requirements.txt .
RUN --mount=type=cache,target=/root/.cache/pip \
    python -m venv /opt/venv && /opt/venv/bin/pip install --timeout 60 -r runtime-requirements.txt
COPY pyproject.toml .
COPY src src
RUN /opt/venv/bin/pip install --no-cache-dir --no-deps .

FROM python:3.12.6-slim-bookworm@sha256:ad48727987b259854d52241fac3bc633574364867b8e20aec305e6e7f4028b26
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd -g 10001 modelguard && useradd -m -u 10001 -g 10001 modelguard \
    && install -d -o modelguard -g modelguard /state /app/mlruns \
    && touch /state/.volume && chown modelguard:modelguard /state/.volume
WORKDIR /app
COPY --from=build /opt/venv /opt/venv
COPY configs configs
ENV PATH=/opt/venv/bin:$PATH PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 \
    OPENBLAS_NUM_THREADS=2 OMP_NUM_THREADS=2 MPLBACKEND=Agg \
    MODELGUARD_DB=/state/monitoring.db MODELGUARD_TRACKING=/state/tracking \
    MODELGUARD_DATA=/state/data MODELGUARD_REPORTS=/state/reports \
    MODELGUARD_BASELINE=/state/baseline.json MODELGUARD_RUNTIME=Docker UVICORN_PORT=8000
USER 10001:10001
EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=5s --start-period=20s \
    CMD ["python","-c","import os,urllib.request; urllib.request.urlopen('http://127.0.0.1:'+os.environ['UVICORN_PORT']+'/health', timeout=3).close()"]
CMD ["uvicorn","modelguard.api:app","--host","0.0.0.0","--workers","1","--timeout-graceful-shutdown","30"]
