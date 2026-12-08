# Basis-Image fest im Dockerfile (Supervisor ab 2026.04 liest build.yaml nicht mehr verlässlich).
# Offizielles Multi-Arch-Python-Image, für aarch64 und amd64.
FROM python:3.13-alpine

WORKDIR /opt/lager
COPY requirements.txt .
RUN pip install --no-cache-dir --only-binary=:all: -r requirements.txt

COPY app ./app
COPY ha ./ha

ENV LAGER_DATA_DIR=/data \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

# Kein Port wird nach außen freigegeben: Zugriff nur über HA-Ingress.
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8099", \
     "--no-proxy-headers", "--no-server-header", "--log-level", "warning"]
