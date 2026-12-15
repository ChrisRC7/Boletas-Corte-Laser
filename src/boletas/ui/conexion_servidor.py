"""Pasa la conexión con la Jetson a HTTPS y confirma su certificado (diálogos).

Se llama una vez al arrancar, antes de enviar la clave. Igual que SSH: la
primera vez se muestra la huella del certificado para que el operador la
compare con la de la Jetson; después se reconoce sola y, si un día cambia, se
avisa. Una vez confirmada, la app no vuelve a conectarse sin cifrar.

La comunicación está en `boletas/conexion_segura.py`.
"""

from .. import ajustes, config
from ..conexion_segura import certificado_reconocido, con_https, huella_del_servidor, normalizar_url
from . import dialogos

TITULO = "Conexión segura con el servidor"


def preparar_conexion():
    """True si se puede seguir arrancando; False si el operador no confía en el servidor."""
    url, guardada = normalizar_url(config.SERVIDOR_URL), config.SERVIDOR_HUELLA
    if not url:
        return True
    try:
        huella = huella_del_servidor(url)
    except (OSError, ValueError):
        return True  # No responde (o la dirección está mal): lo explica quien carga los datos.
    if huella is None:
        # Servidor anterior, solo HTTP. Si la dirección es https la conexión fallará: no se baja a HTTP.
        return True
    cifrada = url.lower().startswith("https://")
    if cifrada and (huella == guardada or (not guardada and certificado_reconocido(url))):
        return True
    if huella != guardada and not _confiar(url, huella, cambio=bool(guardada)):
        return False

    nuevos = {'SERVIDOR_URL': con_https(url), 'SERVIDOR_HUELLA': huella}
    try:
        ajustes.guardar(nuevos)
    except OSError as error:
        ajustes.aplicar(nuevos)
        dialogos.aviso(None, TITULO, f"No se pudo guardar el certificado: {error}\n\n"
                                     "La conexión es segura, pero se volverá a preguntar la próxima vez.")
    return True


def _confiar(url, huella, cambio):
    pares = huella.split(":")
    partes = ":".join(pares[:16]) + "\n" + ":".join(pares[16:])
    if cambio:
        inicio = ("⚠ El certificado del servidor CAMBIÓ. Si nadie reinstaló el servidor en la Jetson, otro equipo "
                  "puede estar haciéndose pasar por él: responda «No» y avise al encargado.")
    else:
        inicio = "La conexión con el servidor de boletas ahora va cifrada. Esta pregunta se hace una sola vez."
    return dialogos.confirmar(
        None, TITULO,
        f"{inicio}\n\nServidor: {con_https(url)}\nHuella del certificado:\n{partes}\n\n"
        "Debe ser igual a la que muestra la Jetson al arrancar el servidor (ver README, «Conexión cifrada»).\n\n"
        "¿Es la misma y confía en este servidor?", advertencia=True)
