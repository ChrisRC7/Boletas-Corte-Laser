"""Límite de consultas por cliente (sin dependencias de la web ni de la base de datos).

El portal identifica a cada estudiante solo con su carné, así que alguien
podría probar carnés al azar. `LimiteConsultas` permite como máximo
`por_minuto` consultas por cliente (dirección IP) en cualquier ventana de 60
segundos y dice cuánto falta para poder volver a consultar.
"""

import threading
import time
from collections import deque

VENTANA_SEGUNDOS = 60
# Cada cuántos clientes distintos se limpian los que ya no tienen consultas recientes.
_LIMPIAR_CADA = 500


class LimiteConsultas:
    """Ventana deslizante de 60 s por cliente. Es segura entre hilos."""

    def __init__(self, por_minuto, reloj=time.monotonic):
        self.por_minuto = int(por_minuto)
        self._reloj = reloj
        self._consultas = {}          # cliente -> deque con los instantes de sus consultas
        self._candado = threading.Lock()

    def espera(self, cliente):
        """Registra una consulta de `cliente`.

        Devuelve 0 si se permite, o los segundos (enteros, al menos 1) que
        faltan para que se permita; en ese caso la consulta no se registra.
        Con `por_minuto` <= 0 no hay límite.
        """
        if self.por_minuto <= 0:
            return 0
        ahora = self._reloj()
        with self._candado:
            if len(self._consultas) >= _LIMPIAR_CADA:
                self._limpiar(ahora)
            instantes = self._consultas.setdefault(cliente, deque())
            while instantes and ahora - instantes[0] >= VENTANA_SEGUNDOS:
                instantes.popleft()
            if len(instantes) >= self.por_minuto:
                return max(1, int(VENTANA_SEGUNDOS - (ahora - instantes[0]) + 0.999))
            instantes.append(ahora)
            return 0

    def _limpiar(self, ahora):
        """Olvida a los clientes sin consultas en la última ventana (para no crecer sin fin)."""
        for cliente in [c for c, i in self._consultas.items() if not i or ahora - i[-1] >= VENTANA_SEGUNDOS]:
            del self._consultas[cliente]
