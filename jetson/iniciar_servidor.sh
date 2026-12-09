#!/bin/sh
# Inicia el servidor de boletas en la Jetson.
# La base de datos queda en <programa>/datos/control_impresiones.db.
# La clave (opcional) se toma de la variable BOLETAS_CLAVE o del archivo
# <programa>/datos/clave (una sola línea). Argumentos extra se pasan al servidor.
set -e
RAIZ="$(cd "$(dirname "$0")/.." && pwd)"
mkdir -p "$RAIZ/datos"
if [ -z "$BOLETAS_CLAVE" ] && [ -f "$RAIZ/datos/clave" ]; then
    BOLETAS_CLAVE="$(head -n 1 "$RAIZ/datos/clave")"
    export BOLETAS_CLAVE
fi
cd "$RAIZ/src"
exec python3 -u -m boletas.servidor --db "$RAIZ/datos/control_impresiones.db" \
    --excel "$RAIZ/datos/control_impresiones.xlsx" --puerto 8765 "$@"
