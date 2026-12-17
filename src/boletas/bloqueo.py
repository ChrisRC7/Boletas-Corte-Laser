"""Archivo `.lock` que indica que otro archivo está en uso por una ventana de la aplicación (sin UI).

El bloqueo lo da el sistema operativo, no la existencia del archivo: si el
programa termina mal, el `.lock` queda en el disco pero ya no bloquea nada. Al
soltarlo se borra; los que hayan quedado sueltos los quita `borrar_sueltos`.
"""

import glob
import os


class EnUso(Exception):
    """Otra ventana de la aplicación tiene el bloqueo."""


class Bloqueo:

    def __init__(self, ruta):
        """`ruta`: el archivo que se protege (el bloqueo es `ruta` + '.lock')."""
        self.ruta = ruta + ".lock"
        self._archivo = None

    def tomar(self):
        """Toma el bloqueo sin esperar. Lanza `EnUso`, u `OSError` si no se puede crear el archivo."""
        if self._archivo is not None:
            return
        archivo = open(self.ruta, "a+b")
        try:
            if os.name == "nt":
                import msvcrt
                archivo.seek(0)
                msvcrt.locking(archivo.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(archivo, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            archivo.close()
            raise EnUso() from None
        self._archivo = archivo

    def soltar(self):
        """Suelta el bloqueo y borra su archivo."""
        if self._archivo is not None:
            self._archivo.close()
            self._archivo = None
            _borrar(self.ruta)


def borrar_sueltos(patron):
    """Borra los `.lock` que cumplen `patron` y que nadie está usando."""
    for ruta in glob.glob(patron + ".lock"):
        _borrar(ruta)


def _borrar(ruta):
    # Windows no deja borrar un archivo abierto, así que nunca se quita el de otra ventana. Los
    # demás sistemas sí dejarían, y dos ventanas podrían creer que tienen el bloqueo: ahí se queda.
    if os.name != "nt":
        return
    try:
        os.remove(ruta)
    except OSError:
        pass  # Lo tiene otra ventana, o ya no está.
