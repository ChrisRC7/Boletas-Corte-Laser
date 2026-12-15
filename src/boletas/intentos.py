"""Freno a quien prueba claves o contraseñas al azar (sin red ni UI).

`FrenoIntentos` cuenta los intentos fallidos de cada cliente (dirección IP) en
los últimos `VENTANA_SEGUNDOS`. Al llegar a `maximo`, `espera()` dice cuántos
segundos faltan para que pueda volver a intentarlo; mientras tanto hay que
rechazarlo sin mirar siquiera si la clave es correcta.

Compatible con Python 3.6 (lo importa el servidor de la Jetson).
"""

import threading
import time
from collections import deque

VENTANA_SEGUNDOS = 60
MAXIMO_FALLOS = 10
# Al llegar a esta cantidad de clientes se olvidan los que ya no tienen fallos recientes.
_LIMPIAR_DESDE = 500


class FrenoIntentos:
    """Fallos recientes por cliente. Es seguro entre hilos."""

    def __init__(self, maximo=MAXIMO_FALLOS, reloj=time.monotonic):
        self.maximo = maximo
        self._reloj = reloj
        self._fallos = {}  # cliente -> deque con los instantes de sus fallos
        self._candado = threading.Lock()

    def espera(self, cliente):
        """0 si `cliente` puede intentarlo, o los segundos (al menos 1) que debe esperar."""
        ahora = self._reloj()
        with self._candado:
            fallos = self._recientes(cliente, ahora)
            if len(fallos) < self.maximo:
                return 0
            return max(1, int(VENTANA_SEGUNDOS - (ahora - fallos[0]) + 0.999))

    def registrar_fallo(self, cliente):
        ahora = self._reloj()
        with self._candado:
            if len(self._fallos) >= _LIMPIAR_DESDE:
                for otro in list(self._fallos):
                    self._recientes(otro, ahora)
            fallos = self._recientes(cliente, ahora)
            fallos.append(ahora)
            self._fallos[cliente] = fallos

    def _recientes(self, cliente, ahora):
        """Fallos de `cliente` dentro de la ventana; si no le queda ninguno, se olvida."""
        fallos = self._fallos.get(cliente) or deque()
        while fallos and ahora - fallos[0] >= VENTANA_SEGUNDOS:
            fallos.popleft()
        if not fallos:
            self._fallos.pop(cliente, None)
        return fallos
