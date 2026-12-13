# Imagem para a VPS (deploy/vps). O Railway não usa este arquivo: ele
# constrói pelo railway.json (Railpack).
FROM python:3.10-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY . .

# STATIC_ROOT e o storage com manifest ficam no base.py: o collectstatic
# pelos settings de desenvolvimento gera o mesmo que a produção usa.
RUN python manage.py collectstatic --noinput

RUN useradd --create-home --uid 1000 app && chown -R app /app
USER app

# O wsgi usa config.settings.production; os comandos do manage.py também,
# para que `docker compose exec manifold-api python manage.py ...` não
# caia nos settings de desenvolvimento.
ENV DJANGO_SETTINGS_MODULE=config.settings.production

EXPOSE 8000
CMD ["gunicorn", "config.wsgi", "--bind", "0.0.0.0:8000", "--threads", "8", "--timeout", "120", "--access-logfile", "-"]
