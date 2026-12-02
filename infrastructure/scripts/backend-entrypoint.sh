#!/bin/sh
# Punto de entrada seguro del contenedor backend de NexoFlow
set -eu

if [ "${RUN_MIGRATIONS:-0}" = "1" ]; then
  echo "Ejecutando migraciones de Django..."
  python manage.py migrate --noinput
fi

exec "$@"
