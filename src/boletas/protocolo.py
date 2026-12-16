"""Protocolo HTTP entre la app y el servidor de boletas (sin UI).

Define en un solo lugar las rutas, la cabecera de la clave y la versión que
comparten `servidor.py` (Jetson) y `repositorio_remoto.py` (PCs). Todo viaja
como JSON en UTF-8.

    GET  /salud                        -> {"version": N, "configuracion": true, "semestres": true,
                                           "apertura": true, "autorizado": true, "bandejas": true}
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
    GET  /configuracion                -> {"valores": {...}, "con_contrasena": bool}
    PUT  /configuracion {"valores": {...} o null, "contrasena": "...",
                         "contrasena_nueva": "..." (opcional)}
                                       -> {"valores": {...}}  (403 si la contraseña no coincide)

    GET  /estado                       -> {"huella": "...", "semestre": "...", "nombre": "..."}
                                          (la huella cambia con los datos: permite actualizar
                                          solo si hace falta; nombre = '' si no es uno reabierto)
    POST /apertura {"id" o null, "copiar_de" o null}
                                       -> {"id", "boleta", "origen", "semestre",
                                           "configuracion": [valores, con_contrasena]}
                                          (todo para abrir una boleta en una sola petición; sin
                                          id, reserva el número de una nueva)
    GET  /semestres                    -> {"semestres": [{"id", "nombre", "cerrado", "boletas"}],
                                          "con_contrasena": bool}
    GET  /semestres/<id>/boletas       -> [boleta, ...]  (semestre cerrado, solo lectura)
    POST /semestres {"nombre", "contrasena", "contrasena_nueva" (opcional)}
                                       -> {"semestre": {...}}  (guarda el semestre y empieza de
                                          cero; 403 si la contraseña no coincide)
    POST /semestres/<id>/reabrir {"contrasena", "contrasena_nueva" (opcional),
                                  "nombre_actual" (si hay boletas en curso)}
                                       -> {"semestre": {...}, "guardado": {...} o null}

Los POST, PUT y DELETE de boletas y reservas aceptan `?semestre=<clave>`
(la de /estado al abrir el formulario): si ese semestre ya se cerró, no se
aplican. `/estado`, `/apertura` y `/semestres` también se añadieron sin subir `VERSION`.

`/configuracion` es la configuración compartida entre las PCs
(`configuracion_compartida.py`). Se añadió sin subir `VERSION`: un servidor
anterior no la tiene (su `/salud` no trae "configuracion") y la app sigue
usando la configuración de cada PC; una app anterior simplemente no la usa.

`"autorizado"` en `/salud` indica que el servidor guarda la columna
`Autoriza_Identificacion` y los ajustes compartidos `MOTIVOS_REIMPRESION` y
`DIMENSIONES_IMPRESORA`. Uno anterior descarta la columna sin avisar y rechaza los ajustes, así que la app lo
comprueba antes de enviarlos (`repositorio_remoto.py`). `"bandejas"` indica lo
mismo de la columna `Bandejas`.

Las conexiones se reutilizan (HTTP/1.1) y, si el cliente lo acepta, las
respuestas grandes van comprimidas con gzip.

El PUT de una boleta acepta además `?huella=<huella_boleta de los datos al
abrirla>`: si otra PC la cambió desde entonces responde 409 y no la guarda.
Con demasiadas claves o contraseñas equivocadas, 429 hasta que pase un minuto.

El servidor acepta HTTPS y HTTP por el mismo puerto (`certificado.py`); con
`--solo-https`, sin cifrar responde 426.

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
RUTA_CONFIGURACION = "/configuracion"
RUTA_ESTADO = "/estado"
RUTA_APERTURA = "/apertura"
RUTA_SEMESTRES = "/semestres"
SUFIJO_REABRIR = "/reabrir"
