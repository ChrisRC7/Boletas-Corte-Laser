"""Cliente HTTP que reutiliza las conexiones (sin UI ni reglas del dominio).

Abrir una conexión cuesta una ida y vuelta por la red (y resolver el nombre del
servidor), tanto como la petición misma. `ClienteHTTP` guarda las conexiones
abiertas y las vuelve a usar, así cada petición tarda la mitad. Se puede usar
desde varios hilos: cada petición toma una conexión libre o abre otra.

Con un servidor que cierra la conexión en cada respuesta (HTTP/1.0) funciona
igual, solo que sin esa ventaja.
"""

import gzip
import http.client
import select
import threading
import time
from urllib.parse import urlsplit

from .conexion_segura import ConexionFijada

# Una conexión sin usar más tiempo que esto se descarta: el servidor, el router
# o la VPN pudieron cerrarla sin avisar. Debe ser menor que la espera del
# servidor (`servidor._Manejador.timeout`).
SEGUNDOS_LIBRE = 30
MAXIMO_LIBRES = 4


class ClienteHTTP:
    """Peticiones a un servidor fijo (`url`: "http://equipo:puerto", también https).

    Con https y `huella` solo se acepta el certificado que tenga esa huella
    (el que crea la Jetson); sin ella se comprueba como en un navegador.
    """

    def __init__(self, url, huella=""):
        partes = urlsplit(url)
        self._segura = partes.scheme == "https"
        self._huella = huella
        self._servidor = partes.netloc
        self._prefijo = partes.path.rstrip("/")
        self._libres = []  # [(conexión, momento en que quedó libre)]
        self._candado = threading.Lock()

    def pedir(self, metodo, ruta, cuerpo=None, cabeceras=None, espera=10, repetible=False):
        """Hace la petición. Devuelve (código de estado, cuerpo en bytes).

        Lanza `OSError` o `http.client.HTTPException` si no se pudo. Si una
        conexión reutilizada resulta estar cortada, solo se reintenta cuando la
        petición es `repetible` (hacerla dos veces da lo mismo): un alta podría
        haberse hecho aunque no llegara la respuesta.
        """
        cabeceras = dict(cabeceras or {}, **{"Accept-Encoding": "gzip"})
        conexion = self._tomar()
        if conexion is not None:
            try:
                return self._enviar(conexion, metodo, ruta, cuerpo, cabeceras, espera)
            except (ConnectionError, http.client.HTTPException):
                if not repetible:
                    raise
        return self._enviar(self._nueva(espera), metodo, ruta, cuerpo, cabeceras, espera)

    def _nueva(self, espera):
        if not self._segura:
            return http.client.HTTPConnection(self._servidor, timeout=espera)
        if self._huella:
            return ConexionFijada(self._servidor, self._huella, espera)
        return http.client.HTTPSConnection(self._servidor, timeout=espera)

    def _enviar(self, conexion, metodo, ruta, cuerpo, cabeceras, espera):
        try:
            if conexion.sock is not None:
                conexion.sock.settimeout(espera)
            conexion.request(metodo, self._prefijo + ruta, body=cuerpo, headers=cabeceras)
            respuesta = conexion.getresponse()
            contenido = respuesta.read()
        except BaseException:
            conexion.close()
            raise
        if respuesta.will_close:
            conexion.close()
        else:
            self._devolver(conexion)
        if respuesta.getheader("Content-Encoding", "") == "gzip":
            contenido = gzip.decompress(contenido)
        return respuesta.status, contenido

    # --- Conexiones libres ------------------------------------------------------
    def _tomar(self):
        """Una conexión libre que siga viva, o None."""
        while True:
            with self._candado:
                if not self._libres:
                    return None
                conexion, desde = self._libres.pop()
            if time.monotonic() - desde < SEGUNDOS_LIBRE and self._viva(conexion):
                return conexion
            conexion.close()

    @staticmethod
    def _viva(conexion):
        """Una conexión libre no debe tener nada por leer: si lo tiene, es que el servidor la cerró."""
        try:
            return conexion.sock is not None and not select.select([conexion.sock], [], [], 0)[0]
        except (OSError, ValueError):
            return False

    def _devolver(self, conexion):
        with self._candado:
            if len(self._libres) < MAXIMO_LIBRES:
                self._libres.append((conexion, time.monotonic()))
                return
        conexion.close()
