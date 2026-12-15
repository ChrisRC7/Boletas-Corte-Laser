"""Arranque del portal de seguimiento y opciones de la línea de comandos.

    python web.py                         # puerto y base de datos de config.py / configuracion.json
    python web.py --puerto 8000 --db ../datos/control_impresiones.db
    python web.py --detras-de-proxy       # si se publica con un túnel o proxy (Cloudflare, nginx...)

Si `waitress` está instalado se usa como servidor (más robusto); si no, el
servidor WSGI de la biblioteca estándar con un hilo por petición. En los dos
casos no hace falta nada más que Python 3.8 o superior.
"""

import argparse
import logging
import socket
import socketserver
import sys
from wsgiref.simple_server import WSGIRequestHandler, WSGIServer, make_server

from .. import ajustes, config
from ..repository import BoletaRepository, ErrorDatos
from .app import PortalApp

bitacora = logging.getLogger(__name__)


class _ServidorConHilos(socketserver.ThreadingMixIn, WSGIServer):
    """Servidor WSGI de la biblioteca estándar que atiende cada petición en su propio hilo."""
    daemon_threads = True
    # Conexiones en espera (por defecto son 5: pocas si varios estudiantes entran a la vez).
    request_queue_size = 128


class _ManejadorSilencioso(WSGIRequestHandler):
    """Registra solo las peticiones con error (las normales llenarían la bitácora)."""

    # Segundos sin recibir nada antes de cortar: sin esto, una petición a medias retiene su hilo para siempre.
    timeout = 10

    def log_request(self, code="-", size="-"):
        if str(code).isdigit() and int(code) >= 400:
            super().log_request(code, size)


def _opciones(argv):
    analizador = argparse.ArgumentParser(
        prog="web.py", description="Portal web para que los estudiantes consulten sus impresiones (solo lectura).")
    analizador.add_argument("--host", help=f"dirección donde escuchar (por defecto {config.PORTAL_HOST})")
    analizador.add_argument("--puerto", type=int, help=f"puerto (por defecto {config.PORTAL_PUERTO})")
    analizador.add_argument("--db", help="ruta de la base de datos SQLite (por defecto la de la Configuración)")
    analizador.add_argument("--configuracion", default=ajustes.ARCHIVO_AJUSTES,
                            help=f"archivo de ajustes de la app de escritorio (por defecto {ajustes.ARCHIVO_AJUSTES})")
    analizador.add_argument("--detras-de-proxy", action="store_true",
                            help="tomar la IP del estudiante de X-Forwarded-For (solo detrás de un proxy o túnel)")
    return analizador.parse_args(argv)


def _ip_local():
    """IP de este equipo en la red local (para mostrar la dirección del portal), o None."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as prueba:
            prueba.connect(("10.255.255.255", 1))  # UDP: no se envía nada, solo elige la interfaz.
            return prueba.getsockname()[0]
    except OSError:
        return None


def _servir(app, host, puerto, detras_de_proxy):
    try:
        from waitress import serve
    except ImportError:
        servidor = make_server(host, puerto, app, server_class=_ServidorConHilos,
                               handler_class=_ManejadorSilencioso)
        bitacora.info("Servidor: wsgiref con hilos (instale 'waitress' para uno más robusto).")
        with servidor:
            servidor.serve_forever()
    else:
        bitacora.info("Servidor: waitress.")
        # waitress borra X-Forwarded-For si no se le dice que hay un proxy; la app la necesita
        # para el límite de consultas por estudiante (ver PortalApp._cliente).
        serve(app, host=host, port=puerto, threads=8, clear_untrusted_proxy_headers=not detras_de_proxy)


def ejecutar(argv=None):
    """Arranca el portal. Devuelve el código de salida del proceso."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    opciones = _opciones(sys.argv[1:] if argv is None else argv)

    aviso = ajustes.cargar(opciones.configuracion)
    if aviso:
        bitacora.warning(aviso)
    host = opciones.host or config.PORTAL_HOST
    puerto = opciones.puerto or config.PORTAL_PUERTO
    repositorio = BoletaRepository(opciones.db or config.DB_FILE, solo_lectura=True)
    try:
        repositorio.get_next_id()
    except ErrorDatos as error:
        # Se arranca igual: la base de datos puede aparecer después (p. ej. una carpeta de red que tarda).
        bitacora.warning("%s Las consultas responderán «no disponible» hasta que se pueda leer.", error)

    app = PortalApp(repositorio, detras_de_proxy=opciones.detras_de_proxy)
    direcciones = [f"http://localhost:{puerto}/"]
    ip_local = _ip_local() if host in ("0.0.0.0", "") else None
    if ip_local:
        direcciones.append(f"http://{ip_local}:{puerto}/")
    elif host not in ("0.0.0.0", "", "localhost", "127.0.0.1"):
        direcciones = [f"http://{host}:{puerto}/"]
    bitacora.info("Base de datos (solo lectura): %s", repositorio.db_file)
    bitacora.info("Portal de seguimiento en %s  (Ctrl+C para detenerlo)", "  ".join(direcciones))
    try:
        _servir(app, host, puerto, opciones.detras_de_proxy)
    except OSError as error:
        bitacora.error("No se pudo abrir el puerto %s: %s", puerto, error)
        return 1
    except KeyboardInterrupt:
        bitacora.info("Portal detenido.")
    return 0
