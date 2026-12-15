#!/bin/sh
# Inicia el portal web de los estudiantes en la Jetson (solo lectura).
# Lee la misma base de datos que el servidor de boletas:
# <programa>/datos/control_impresiones.db. El puerto es config.PORTAL_PUERTO;
# los argumentos extra se pasan al portal (p. ej. --puerto 8767 o
# --detras-de-proxy). Necesita Python 3.8: el python3 de la Jetson es 3.6.
set -e
RAIZ="$(cd "$(dirname "$0")/.." && pwd)"
cd "$RAIZ/src"
exec python3.8 -u web.py --db "$RAIZ/datos/control_impresiones.db" "$@"
