FROM python:3.14-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

RUN useradd --uid 10001 --create-home nomina

COPY requirements.txt ./
RUN python -m pip install --no-cache-dir -r requirements.txt \
    && python -m pip check

COPY app.py ./
COPY payroll/ ./payroll/
COPY static/ ./static/
COPY templates/ ./templates/
COPY plantilla_sueldos_feriados_dias.xlsx ./
COPY docker/start.sh ./docker/start.sh
RUN mkdir -p /app/instance/pending && chown -R nomina:nomina /app/instance

USER nomina
EXPOSE 5004

CMD ["sh", "/app/docker/start.sh"]
