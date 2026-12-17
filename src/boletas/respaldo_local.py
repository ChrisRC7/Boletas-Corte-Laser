"""Copia local cifrada de las boletas, para seguir trabajando si la Jetson no responde (sin UI).

`RespaldoLocal` guarda en un solo archivo, cifrado con la clave del servidor
(`cifrado.py`):

- lo último que se leyó del servidor: boletas, semestre, configuración
  compartida y próximo número;
- lo que se hizo sin conexión y falta enviar: boletas nuevas (`altas`),
  cambios a boletas existentes (`cambios`) y números reservados por liberar.

Solo guarda y recupera: qué hacer con esos datos lo deciden
`repositorio_respaldado.py` y `sincronizacion.py`.

- Hay un archivo por servidor (`respaldo_local-<resumen de la dirección>.dat`, en la
  subcarpeta `config.CARPETA_RESPALDO`): lo pendiente de un servidor nunca se envía a otro.
  Las copias que versiones anteriores dejaban junto a la aplicación se mueven ahí al abrir.
- Se escribe en un temporal y se reemplaza: si se va la luz queda la copia anterior.
- Mientras la aplicación está abierta tiene el archivo `.lock` bloqueado (`bloqueo.py`): una
  segunda ventana no puede pisar los cambios pendientes. Al cerrar se borra.
"""

import copy
import glob
import hashlib
import json
import os
import time
from datetime import datetime
from urllib.parse import urlsplit

from . import config
from .bloqueo import Bloqueo, EnUso, borrar_sueltos
from .cifrado import Cofre, ErrorCifrado
from .conexion_segura import con_https
from .repositorio_base import ID, ErrorDatos

_PATRON = "respaldo_local-*"
_EN_USO = "La aplicación ya está abierta en otra ventana, que es la que usa la copia local."

_VACIO = {
    'momento': None,        # Última vez que se comprobó con el servidor (ISO).
    'boletas': None,        # Lo último leído (None = todavía no hay copia).
    'semestre': None, 'nombre': '', 'siguiente': 1,
    'configuracion': None,  # [valores compartidos, hay contraseña] o None.
    'altas': [], 'cambios': [], 'liberar': [],
    'provisional': 0,       # Último número provisional usado: no se repite aunque ya se haya enviado.
}


class ErrorRespaldo(ErrorDatos):
    """No se pudo leer o escribir la copia local. El mensaje es apto para mostrarse."""


class RespaldoLocal:

    def __init__(self, url, clave, carpeta=None):
        self._carpeta = config.CARPETA_RESPALDO if carpeta is None else carpeta
        self.ruta = self._ruta_de(url)
        self._cofre = Cofre(clave)
        self._bloqueo = Bloqueo(self.ruta)
        self._escrito = 0.0       # Momento (monotonic) de la última escritura.
        self._cerrado = False
        self.disponible = False   # False = otra ventana la usa, o no se pudo leer.
        self.ilegible = False     # El archivo existe pero no se pudo descifrar.
        self.datos = copy.deepcopy(_VACIO)

    def _ruta_de(self, url):
        servidor = urlsplit(con_https(url)).netloc.lower()
        resumen = hashlib.sha256(servidor.encode('utf-8')).hexdigest()[:8]
        return os.path.join(self._carpeta, f"respaldo_local-{resumen}.dat")

    # --- Abrir y cerrar -----------------------------------------------------
    def abrir(self):
        """Bloquea y lee la copia. Lanza `ErrorRespaldo` si no se puede usar."""
        self._bloquear()
        self._traer_anteriores()
        borrar_sueltos(os.path.join(self._carpeta, _PATRON))
        try:
            with open(self.ruta, "rb") as archivo:
                contenido = archivo.read()
        except FileNotFoundError:
            self.disponible = True
            return
        except OSError as error:
            raise ErrorRespaldo(f"No se pudo leer la copia local '{self.ruta}': {error}") from None
        try:
            leidos = json.loads(self._cofre.descifrar(contenido).decode('utf-8'))
            self.datos = dict(copy.deepcopy(_VACIO), **leidos)
        except (ErrorCifrado, ValueError, TypeError) as error:
            self.ilegible = True
            mensaje = str(error) if isinstance(error, ErrorCifrado) else "La copia local está dañada."
            raise ErrorRespaldo(f"{mensaje} ({self.ruta})") from None
        self.disponible = True

    def apartar(self):
        """Guarda aparte una copia ilegible (puede tener cambios sin enviar) y empieza otra. Devuelve su ruta."""
        destino = f"{self.ruta}.ilegible-{datetime.now():%Y%m%d-%H%M%S}"
        try:
            os.replace(self.ruta, destino)
        except OSError as error:
            raise ErrorRespaldo(f"No se pudo apartar la copia local '{self.ruta}': {error}") from None
        self.ilegible, self.disponible = False, True
        return destino

    def _bloquear(self):
        try:
            os.makedirs(self._carpeta or ".", exist_ok=True)
            self._bloqueo.tomar()
        except EnUso:
            raise ErrorRespaldo(_EN_USO) from None
        except OSError as error:
            raise ErrorRespaldo(f"No se puede guardar la copia local en esta carpeta: {error}") from None

    def _traer_anteriores(self):
        """Pasa a la carpeta las copias que las versiones anteriores dejaban junto a la aplicación.

        Nunca reemplaza una copia que ya esté en la carpeta. Si la de este servidor no se puede
        traer lanza `ErrorRespaldo`: empezar otra dejaría olvidados sus cambios sin enviar.
        """
        origen = os.path.dirname(os.path.normpath(self._carpeta))
        if not self._carpeta:
            return
        for anterior in glob.glob(os.path.join(origen, _PATRON)):
            destino = os.path.join(self._carpeta, os.path.basename(anterior))
            if anterior.endswith((".lock", ".tmp")) or os.path.exists(destino):
                continue
            bloqueo = Bloqueo(anterior)  # Puede tenerla abierta una ventana de la versión anterior.
            try:
                bloqueo.tomar()
                os.replace(anterior, destino)
            except (EnUso, OSError) as error:
                if os.path.basename(destino) == os.path.basename(self.ruta):
                    raise ErrorRespaldo(_EN_USO if isinstance(error, EnUso) else
                                        f"No se pudo mover la copia local '{anterior}': {error}") from None
            finally:
                bloqueo.soltar()
        borrar_sueltos(os.path.join(origen, _PATRON))

    def cerrar(self):
        """Suelta el bloqueo y borra su archivo (si el programa termina mal, lo suelta el sistema)."""
        self._bloqueo.soltar()
        self._cerrado, self.disponible = True, False

    # --- Guardar --------------------------------------------------------------
    def guardar(self):
        """Escribe todo, cifrado. Lanza `ErrorRespaldo` si no se puede (el archivo anterior queda intacto)."""
        if self._cerrado:
            # Un envío en curso debe detenerse: no se podría anotar y la boleta se crearía dos veces.
            raise ErrorRespaldo("La aplicación se está cerrando.")
        if not self.disponible:
            return
        temporal = self.ruta + ".tmp"
        try:
            contenido = self._cofre.cifrar(json.dumps(self.datos, ensure_ascii=False).encode('utf-8'))
            with open(temporal, "wb") as archivo:
                archivo.write(contenido)
                archivo.flush()
                os.fsync(archivo.fileno())
            os.replace(temporal, self.ruta)
        except (OSError, ErrorCifrado) as error:
            raise ErrorRespaldo(f"No se pudo guardar la copia local: {error}") from None
        self._escrito = time.monotonic()

    def se_puede_mudar(self, url):
        """True si lo pendiente puede pasar a otra dirección: nunca se llegó a conectar con la de ahora."""
        return self.disponible and self.datos['momento'] is None and not os.path.exists(self._ruta_de(url))

    def mudar(self, url):
        """Pasa la copia a otra dirección (ver `se_puede_mudar`)."""
        anterior, self.ruta = self.ruta, self._ruta_de(url)
        try:
            self.guardar()
        except ErrorRespaldo:
            self.ruta = anterior
            raise
        if os.path.exists(anterior):
            os.remove(anterior)

    def cambiar_clave(self, clave):
        """Vuelve a cifrar la copia con otra clave (se cambió en la Configuración)."""
        anterior, self._cofre = self._cofre, Cofre(clave)
        try:
            self.guardar()
        except ErrorRespaldo:
            self._cofre = anterior
            raise

    # --- Lo leído del servidor ----------------------------------------------------
    @property
    def tiene_copia(self):
        return self.disponible and self.datos['boletas'] is not None

    def actualizar(self, **nuevos):
        """Guarda lo leído del servidor y la hora. Solo escribe si cambió algo o pasó `SEGUNDOS_RESPALDO`."""
        cambio = any(self.datos[nombre] != valor for nombre, valor in nuevos.items())
        self.datos.update(nuevos)
        self.datos['momento'] = datetime.now().isoformat(timespec='seconds')
        if cambio or not self._escrito or time.monotonic() - self._escrito >= config.SEGUNDOS_RESPALDO:
            self.guardar()

    def poner(self, boleta):
        """Añade o reemplaza una boleta de la copia (ya guardada en el servidor)."""
        if not self.tiene_copia:
            return
        numero = int(boleta[ID])
        otras = [b for b in self.datos['boletas'] if int(b[ID]) != numero]
        self.actualizar(boletas=sorted(otras + [boleta], key=lambda b: int(b[ID])))
