"""Tareas lentas en segundo plano (AD, Outlook, PrusaSlicer) sin congelar la ventana.

`en_segundo_plano(dueno, tarea, al_terminar)` ejecuta `tarea()` en un hilo y
luego `al_terminar(resultado)` en el hilo de la interfaz (Qt no permite tocar
widgets desde otro hilo). Si `dueno` (la ventana que lo pidió) ya se cerró, el
resultado se descarta. Si la tarea falla con una excepción inesperada, el
resultado es None (y el error se imprime en la consola).
"""

import threading
import traceback

import shiboken6
from PySide6.QtCore import QObject, Qt, Signal


class _Puente(QObject):
    """Lleva el resultado del hilo de trabajo al hilo de la interfaz."""

    terminado = Signal(object)


# Puentes de tareas en curso (si no se guardan, Python los borraría antes de tiempo).
_en_curso = set()


def en_segundo_plano(dueno, tarea, al_terminar):
    """Ejecuta `tarea()` en un hilo y luego `al_terminar(resultado)` en la interfaz."""
    puente = _Puente()
    _en_curso.add(puente)

    def terminar(resultado):
        _en_curso.discard(puente)
        if dueno is not None and not shiboken6.isValid(dueno):
            return  # La ventana se cerró mientras tanto.
        al_terminar(resultado)

    puente.terminado.connect(terminar, Qt.QueuedConnection)

    def trabajar():
        try:
            resultado = tarea()
        except Exception:  # noqa: BLE001 - una tarea que falla no debe dejar la ventana esperando.
            traceback.print_exc()
            resultado = None
        puente.terminado.emit(resultado)

    threading.Thread(target=trabajar, daemon=True).start()
