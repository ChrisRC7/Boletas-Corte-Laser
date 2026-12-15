#!/bin/sh
# Inicia el servidor de boletas en la Jetson.
# La base de datos queda en <programa>/datos/control_impresiones.db.
# La clave (opcional) se toma de la variable BOLETAS_CLAVE o del archivo
# <programa>/datos/clave (una sola línea). Argumentos extra se pasan al servidor;
# p. ej. --definir-contrasena-config pide la contraseña nueva de la
# configuración compartida, la guarda en datos/ y termina.
# La conexión va cifrada (HTTPS, certificado en datos/tls/). También se aceptan
# PCs con la app anterior, sin cifrar, hasta que exista el archivo datos/solo_https.
set -e
RAIZ="$(cd "$(dirname "$0")/.." && pwd)"
mkdir -p "$RAIZ/datos"
if [ -z "$BOLETAS_CLAVE" ] && [ -f "$RAIZ/datos/clave" ]; then
    BOLETAS_CLAVE="$(head -n 1 "$RAIZ/datos/clave")"
    export BOLETAS_CLAVE
fi
if [ -f "$RAIZ/datos/solo_https" ]; then
    set -- --solo-https "$@"
fi
cd "$RAIZ/src"
exec python3 -u -m boletas.servidor --db "$RAIZ/datos/control_impresiones.db" \
    --excel "$RAIZ/datos/control_impresiones.xlsx" --puerto 8765 --https "$@"
