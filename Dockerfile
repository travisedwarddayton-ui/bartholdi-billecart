# Billecart Lovers: one image, two entrypoints (cockpit, ingest). Standalone and isolated:
# no host venv, no host Python, no secrets in the image, runs as an unprivileged user with
# a read only root filesystem (see docker-compose.yml). The lakehouse tenant is a bind
# mount because there is exactly one lakehouse on this box; the container never creates
# a second one.
FROM python:3.12-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 BILLECART_IN_CONTAINER=1
RUN apt-get update && apt-get install -y --no-install-recommends curl ca-certificates \
    libpango-1.0-0 libpangoft2-1.0-0 libharfbuzz0b libharfbuzz-subset0 libffi8 libjpeg62-turbo libopenjp2-7 fontconfig \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd -g 1000 app && useradd -m -u 1000 -g 1000 app
WORKDIR /srv
COPY poc/requirements.txt /srv/poc/requirements.txt
RUN pip install -r /srv/poc/requirements.txt
COPY poc/ /srv/poc/
COPY tools/requirements.py tools/qaw.py /srv/tools/
COPY theme/ /srv/theme/
# The brief's fonts, system wide: in this image WeasyPrint's @font-face loading through
# fontconfig 2.15 falls back to DejaVu without a warning (seen 2026-09-15), while a font
# installed in the system directories resolves by family name. The CSS keeps @font-face
# for the host; both paths name the same families.
COPY poc/brief/fonts/*.ttf /usr/share/fonts/truetype/brief/
RUN fc-cache -f >/dev/null
COPY documents/PROCESSOR_CHAIN_*.md documents/COST_TO_HOST_*.md /srv/documents/
RUN mkdir -p /srv/logs /srv/poc/data /srv/out /srv/documents /home/app/.cache && chown -R app:app /srv /home/app
USER app
EXPOSE 8162
HEALTHCHECK --interval=30s --timeout=5s --retries=3 CMD curl -fsS http://127.0.0.1:8162/healthz || exit 1
CMD ["uvicorn", "poc.cockpit.app:app", "--host", "0.0.0.0", "--port", "8162"]
