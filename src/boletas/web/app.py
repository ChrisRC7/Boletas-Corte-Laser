"""Aplicación WSGI del portal de seguimiento (rutas, API JSON y archivos de la página).

Rutas:
    GET  /                      -> la página (estatico/index.html)
    GET  /estilos.css, /app.js, /icono.svg, /manifest.webmanifest
    POST /api/consulta          -> {"carne": "..."} -> estado e historial (JSON)
    GET  /api/salud             -> {"ok": true} si la base de datos se puede leer

El carné viaja en el cuerpo de un POST (no en la dirección) para que no quede
en los registros del servidor ni en el historial del navegador. La API solo
lee: no hay ninguna ruta que modifique boletas.

Funciona con cualquier servidor WSGI (el de `servidor.py`, waitress, gunicorn...).
"""

import json
import logging
import os

from .. import config, seguimiento
from ..repository import ErrorDatos
from .limite import LimiteConsultas

bitacora = logging.getLogger(__name__)

CARPETA_ESTATICA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "estatico")

# Ruta -> (archivo, tipo de contenido). Solo se sirven estos archivos.
ARCHIVOS = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/estilos.css": ("estilos.css", "text/css; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/icono.svg": ("icono.svg", "image/svg+xml"),
    "/manifest.webmanifest": ("manifest.webmanifest", "application/manifest+json; charset=utf-8"),
}

# El cuerpo de una consulta es solo un carné: más que esto no es una consulta válida.
MAXIMO_CUERPO = 1024

_SEGURIDAD = [
    ("X-Content-Type-Options", "nosniff"),
    ("Referrer-Policy", "no-referrer"),
    ("X-Frame-Options", "DENY"),
    ("Content-Security-Policy",
     "default-src 'self'; img-src 'self' data:; style-src 'self'; script-src 'self'; "
     "connect-src 'self'; manifest-src 'self'; base-uri 'none'; form-action 'self'; "
     "frame-ancestors 'none'"),
]

_ESTADOS_HTTP = {
    200: "200 OK", 400: "400 Bad Request", 404: "404 Not Found", 405: "405 Method Not Allowed",
    408: "408 Request Timeout",
    413: "413 Payload Too Large", 415: "415 Unsupported Media Type", 429: "429 Too Many Requests",
    500: "500 Internal Server Error", 503: "503 Service Unavailable",
}

MENSAJE_SIN_SERVICIO = ("En este momento no se pueden consultar las impresiones. "
                        "Intente de nuevo en unos minutos.")


class _Respuesta(Exception):
    """Corta el manejo de una petición con una respuesta de error JSON."""

    def __init__(self, codigo, mensaje, cabeceras=()):
        super().__init__(mensaje)
        self.codigo = codigo
        self.mensaje = mensaje
        self.cabeceras = list(cabeceras)


def _leer_archivos():
    archivos = {}
    for ruta, (nombre, tipo) in ARCHIVOS.items():
        with open(os.path.join(CARPETA_ESTATICA, nombre), "rb") as archivo:
            archivos[ruta] = (archivo.read(), tipo)
    return archivos


class PortalApp:
    """Aplicación WSGI. `repositorio` debe ser un `BoletaRepository` (de preferencia de solo lectura).

    `detras_de_proxy`: True si las peticiones llegan a través de un proxy o
    túnel de confianza (Cloudflare Tunnel, nginx...). Entonces la IP del
    estudiante se toma de `X-Forwarded-For` para el límite de consultas.
    """

    def __init__(self, repositorio, detras_de_proxy=False, limite=None):
        self.repositorio = repositorio
        self.detras_de_proxy = detras_de_proxy
        self.limite = limite or LimiteConsultas(config.PORTAL_CONSULTAS_POR_MINUTO)
        self.archivos = _leer_archivos()

    # --- WSGI ---------------------------------------------------------------
    def __call__(self, environ, start_response):
        metodo = environ.get("REQUEST_METHOD", "GET").upper()
        ruta = environ.get("PATH_INFO", "") or "/"
        try:
            codigo, cuerpo, cabeceras = self._atender(environ, metodo, ruta)
        except _Respuesta as respuesta:
            codigo, cuerpo, cabeceras = self._json(respuesta.codigo, {"error": respuesta.mensaje})
            cabeceras += respuesta.cabeceras
        except Exception:  # Último recurso: la página recibe un error legible y queda registrado.
            bitacora.exception("Error al atender %s %s", metodo, ruta)
            codigo, cuerpo, cabeceras = self._json(500, {"error": MENSAJE_SIN_SERVICIO})
        cabeceras = cabeceras + _SEGURIDAD + [("Content-Length", str(len(cuerpo)))]
        start_response(_ESTADOS_HTTP[codigo], cabeceras)
        return [b"" if metodo == "HEAD" else cuerpo]

    def _atender(self, environ, metodo, ruta):
        if ruta == "/api/consulta":
            self._exigir_metodo(metodo, ("POST",))
            return self._consulta(environ)
        if ruta == "/api/salud":
            self._exigir_metodo(metodo, ("GET", "HEAD"))
            return self._salud()
        if ruta in self.archivos:
            self._exigir_metodo(metodo, ("GET", "HEAD"))
            contenido, tipo = self.archivos[ruta]
            return 200, contenido, [("Content-Type", tipo), ("Cache-Control", "no-cache")]
        if ruta.startswith("/api/"):
            raise _Respuesta(404, "Esa consulta no existe.")
        return 404, "No encontrado.".encode("utf-8"), [("Content-Type", "text/plain; charset=utf-8")]

    @staticmethod
    def _exigir_metodo(metodo, permitidos):
        if metodo not in permitidos:
            raise _Respuesta(405, "Método no permitido.", [("Allow", ", ".join(permitidos))])

    @staticmethod
    def _json(codigo, datos):
        cuerpo = json.dumps(datos, ensure_ascii=False).encode("utf-8")
        return codigo, cuerpo, [("Content-Type", "application/json; charset=utf-8"),
                                ("Cache-Control", "no-store")]

    # --- API ------------------------------------------------------------------
    def _consulta(self, environ):
        carne = self._carne_pedido(environ)
        espera = self.limite.espera(self._cliente(environ))
        if espera:
            raise _Respuesta(429, f"Demasiadas consultas seguidas. Intente de nuevo en {espera} s.",
                             [("Retry-After", str(espera))])
        try:
            registros = self.repositorio.por_carne(carne)
        except ErrorDatos as error:
            bitacora.error("No se pudo leer la base de datos: %s", error)
            raise _Respuesta(503, MENSAJE_SIN_SERVICIO) from None
        return self._json(200, dict(carne=carne, **seguimiento.armar(registros)))

    def _salud(self):
        try:
            self.repositorio.get_next_id()
        except ErrorDatos as error:
            bitacora.error("No se pudo leer la base de datos: %s", error)
            return self._json(503, {"ok": False})
        return self._json(200, {"ok": True})

    @staticmethod
    def _carne_pedido(environ):
        """Carné normalizado del cuerpo JSON; `_Respuesta` 4xx si no es válido."""
        tipo = environ.get("CONTENT_TYPE", "").split(";")[0].strip().lower()
        if tipo != "application/json":
            raise _Respuesta(415, "La consulta debe enviarse como JSON.")
        try:
            largo = int(environ.get("CONTENT_LENGTH") or 0)
        except ValueError:
            largo = -1
        if largo < 0:  # read(-1) leería sin límite.
            raise _Respuesta(400, "La consulta no tiene el formato esperado.")
        if largo > MAXIMO_CUERPO:
            raise _Respuesta(413, "La consulta es demasiado grande.")
        try:
            datos = json.loads(environ["wsgi.input"].read(largo).decode("utf-8") if largo else "")
        except (ValueError, UnicodeDecodeError):
            raise _Respuesta(400, "La consulta no tiene el formato esperado.") from None
        except OSError:  # Se agotó la espera o se cortó la conexión.
            raise _Respuesta(408, "La consulta llegó incompleta.") from None
        carne = seguimiento.normalizar_carne(datos.get("carne") if isinstance(datos, dict) else "")
        if not seguimiento.carne_valido(carne):
            raise _Respuesta(400, "Escriba un carné válido: solo números, sin letras.")
        return carne

    def _cliente(self, environ):
        """Dirección IP del estudiante (la que agregó el proxy de confianza, si lo hay)."""
        if self.detras_de_proxy:
            reenviado = environ.get("HTTP_X_FORWARDED_FOR", "")
            direcciones = [d.strip() for d in reenviado.split(",") if d.strip()]
            if direcciones:
                return direcciones[-1]
        return environ.get("REMOTE_ADDR", "")
