#!/bin/sh
set -eu

: "${DATABASE_URL:?DATABASE_URL debe apuntar a PostgreSQL con search_path nomina,public}"
: "${PAYROLL_PROXY_SECRET:?PAYROLL_PROXY_SECRET debe coincidir con Ninvento}"

case "$DATABASE_URL" in
  postgresql:*|postgresql+psycopg2:*) ;;
  *) echo 'DATABASE_URL debe usar PostgreSQL.' >&2; exit 1 ;;
esac

if [ "${#PAYROLL_PROXY_SECRET}" -lt 32 ]; then
  echo 'PAYROLL_PROXY_SECRET debe tener al menos 32 caracteres.' >&2
  exit 1
fi

exec gunicorn --bind 0.0.0.0:5004 --workers 1 --threads 4 --timeout 180 app:app
