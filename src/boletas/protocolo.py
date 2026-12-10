"""Protocolo HTTP entre la app y el servidor de boletas (sin UI).

Define en un solo lugar las rutas, la cabecera de la clave y la versión que
comparten `servidor.py` (Jetson) y `repositorio_remoto.py` (PCs). Todo viaja
como JSON en UTF-8.

    GET  /salud                        -> {"version": N}
    GET  /boletas                      -> [boleta, ...]
    GET  /boletas?fase=<fase>          -> [boleta, ...]
    GET  /boletas/<id>                 -> boleta  (404 si no existe)
    GET  /siguiente                    -> {"id": N}  (solo informativo)
    GET  /numero_impresion?carne=&id=  -> {"numero": N}
    POST /reservas                     -> {"id": N}  (reserva el número de una boleta nueva:
                                          el menor libre o el siguiente)
    DELETE /reservas/<id>              -> {"liberada": bool}  (boleta cerrada sin guardar)
    POST /boletas      {registro}      -> {"id": N, "registro": {...}}  (con el ID reservado; si
                                          hay uno libre menor, N es ese. Sin ID, el
                                          servidor asigna uno)
    PUT  /boletas/<id> {campos}        -> {"encontrada": bool}

Los errores responden {"error": "<mensaje apto para mostrarse>"}.

Compatible con Python 3.6 (lo importa el servidor de la Jetson).
"""

# Se sube si cambian las rutas o los datos, para que la app avise si el
# servidor es de otra versión.
VERSION = 2

CABECERA_CLAVE = "X-Boletas-Clave"

RUTA_SALUD = "/salud"
RUTA_BOLETAS = "/boletas"
RUTA_SIGUIENTE = "/siguiente"
RUTA_RESERVAS = "/reservas"
RUTA_NUMERO_IMPRESION = "/numero_impresion"
