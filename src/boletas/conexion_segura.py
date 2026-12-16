"""HTTPS con el servidor de la Jetson, reconocido por la huella de su certificado (sin UI).

El certificado de la Jetson lo crea ella misma (`certificado.py`), así que no
se puede comprobar con las entidades que conoce Windows. En su lugar la app
guarda su huella (`config.SERVIDOR_HUELLA`) cuando el operador la confirma y,
desde entonces, `ConexionFijada` corta la conexión **antes de enviar nada** si
el certificado es otro: nadie en la red puede hacerse pasar por la Jetson.
"""

import http.client
import socket
import ssl
from urllib.parse import urlsplit, urlunsplit

from .certificado import huella as huella_de


class CertificadoDistinto(OSError):
    """El servidor presentó un certificado que no es el confirmado."""


def _contexto_sin_entidad():
    """Cifra sin comprobar quién firma: quien lo use debe comparar la huella."""
    contexto = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    contexto.check_hostname = False
    contexto.verify_mode = ssl.CERT_NONE
    return contexto


class ConexionFijada(http.client.HTTPSConnection):
    """HTTPSConnection que solo acepta el certificado con la huella dada."""

    def __init__(self, servidor, huella, timeout):
        super().__init__(servidor, timeout=timeout, context=_contexto_sin_entidad())
        self._huella = huella

    def connect(self):
        super().connect()
        if huella_de(self.sock.getpeercert(binary_form=True)) != self._huella:
            self.close()
            raise CertificadoDistinto("el certificado del servidor no es el que se confirmó en esta PC")


# --- Direcciones ------------------------------------------------------------------
def normalizar_url(url):
    """'equipo:8765/' -> 'http://equipo:8765' (sin esquema se entiende http, como siempre)."""
    url = str(url or "").strip().rstrip("/")
    return url if not url or "://" in url else "http://" + url


def con_https(url):
    """La misma dirección con https. Sin puerto escrito se conserva el de http (80)."""
    partes = urlsplit(normalizar_url(url))
    servidor = partes.netloc
    if partes.scheme == "http" and partes.port is None:
        servidor += ":80"
    return urlunsplit(("https", servidor, partes.path, "", ""))


def mismo_servidor(url, otra):
    """True si las dos direcciones son del mismo equipo y puerto (aunque cambie http/https)."""
    try:
        return urlsplit(con_https(url)).netloc.lower() == urlsplit(con_https(otra)).netloc.lower()
    except ValueError:  # Puerto mal escrito.
        return False


def direccion_valida(url):
    """False si no puede ser la dirección de un servidor (sin equipo, un número suelto, puerto mal escrito)."""
    try:
        partes = urlsplit(normalizar_url(url))
        equipo, _puerto = partes.hostname or "", partes.port
    except ValueError:
        return False
    return (partes.scheme.lower() in ("http", "https") and bool(equipo) and not equipo.isdigit()
            and not any(c.isspace() for c in equipo))


# --- Primera conexión ---------------------------------------------------------------
def _abrir(url, espera):
    partes = urlsplit(con_https(url))
    return socket.create_connection((partes.hostname, partes.port or 443), timeout=espera), partes.hostname


def huella_del_servidor(url, espera=5):
    """Huella del certificado que presenta el servidor, o None si no habla HTTPS.

    Solo hace el saludo TLS: no envía la clave ni ningún dato. Lanza `OSError`
    si no se puede conectar.
    """
    conexion, equipo = _abrir(url, espera)
    with conexion:
        try:
            with _contexto_sin_entidad().wrap_socket(conexion, server_hostname=equipo) as segura:
                return huella_de(segura.getpeercert(binary_form=True))
        except OSError:  # Respondió otra cosa (un servidor anterior, solo HTTP) o no respondió.
            return None


def certificado_reconocido(url, espera=5):
    """True si el certificado lo firma una entidad que el sistema ya reconoce (p. ej. tras un proxy)."""
    try:
        conexion, equipo = _abrir(url, espera)
        with conexion, ssl.create_default_context().wrap_socket(conexion, server_hostname=equipo):
            return True
    except OSError:
        return False
