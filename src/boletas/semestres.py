"""Semestres cerrados: copias completas de las boletas (sin UI).

Al cerrar un semestre, sus boletas se guardan con un nombre en un archivo
SQLite propio, en la carpeta `semestres/` junto a la base de datos, y la base
actual empieza de cero. Este módulo solo crea, lista y ubica esos archivos;
`repository.BoletaRepository.cerrar_semestre` hace el cierre completo (copia +
vaciado) bajo el bloqueo de escritura.

- El archivo se llama `semestre-<fecha>-<hora>.db` (solo ASCII); el nombre que
  eligió el usuario va dentro, en la tabla `archivo`. Así se aceptan tildes sin
  depender del sistema y un nombre nunca se usa como ruta.
- Se escribe en un temporal, se vuelve a leer para comprobar que tiene las
  mismas boletas y solo entonces toma su nombre definitivo.
- El archivo de un semestre cerrado no se modifica nunca: se abre en modo de
  solo lectura. Al **reabrirlo**, sus boletas vuelven a la base de datos y el
  archivo se aparta (`.db.reabierto-<fecha>`): deja de salir en la lista, pero
  queda como respaldo.

Compatible con Python 3.6 (lo importa el servidor de la Jetson): por eso no se
usa `sqlite3.Connection.backup` (3.7).
"""

import os
import re
import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path

CARPETA = "semestres"
LARGO_MAXIMO_NOMBRE = 60
FORMATO_CERRADO = "%d/%m/%Y %I:%M %p"

_ID_VALIDO = re.compile(r"semestre-[0-9]{8}-[0-9]{6}")


class ErrorSemestre(Exception):
    """No se pudo guardar o leer un semestre. El mensaje es apto para mostrarse."""


def revisar_nombre(nombre):
    """Nombre limpio (sin espacios de más). Lanza `ErrorSemestre` si no sirve."""
    nombre = " ".join(str(nombre or "").split())
    if not nombre:
        raise ErrorSemestre("Escriba un nombre para el semestre.")
    if len(nombre) > LARGO_MAXIMO_NOMBRE:
        raise ErrorSemestre("El nombre del semestre es muy largo (máximo %d caracteres)." % LARGO_MAXIMO_NOMBRE)
    if not nombre.isprintable():
        raise ErrorSemestre("El nombre del semestre tiene caracteres que no se pueden usar.")
    return nombre


def sugerir_nombre(usados=(), hoy=None):
    """'I Semestre 2026' (enero a junio) o 'II Semestre 2026'; con ' (2)', ' (3)'... si ya está en `usados`."""
    hoy = hoy or datetime.now()
    base = nombre = "{} Semestre {}".format("I" if hoy.month <= 6 else "II", hoy.year)
    usados = {u.lower() for u in usados}
    numero = 2
    while nombre.lower() in usados:
        nombre = "{} ({})".format(base, numero)
        numero += 1
    return nombre


class ArchivoSemestres:
    """Los semestres cerrados de la base de datos que está en `carpeta`."""

    def __init__(self, carpeta):
        self.carpeta = os.path.join(carpeta, CARPETA)

    def ruta(self, semestre_id):
        """Ruta del archivo de un semestre. Lanza `ErrorSemestre` si no existe."""
        semestre_id = str(semestre_id)
        ruta = os.path.join(self.carpeta, semestre_id + ".db")
        if not _ID_VALIDO.fullmatch(semestre_id) or not os.path.isfile(ruta):
            raise ErrorSemestre("Ese semestre no existe.")
        return ruta

    def listar(self):
        """[{'id', 'nombre', 'cerrado', 'boletas'}], del más reciente al más antiguo.

        Un archivo dañado también sale (con `boletas` = None), para que se note.
        """
        if not os.path.isdir(self.carpeta):
            return []
        semestres = []
        for archivo in sorted(os.listdir(self.carpeta), reverse=True):
            semestre_id, extension = os.path.splitext(archivo)
            if extension != ".db" or not _ID_VALIDO.fullmatch(semestre_id):
                continue
            try:
                semestres.append(self._datos(semestre_id))
            except (sqlite3.Error, TypeError):
                semestres.append({"id": semestre_id, "nombre": semestre_id + " (no se puede leer)",
                                  "cerrado": "", "boletas": None})
        return semestres

    def _datos(self, semestre_id):
        uri = Path(os.path.abspath(os.path.join(self.carpeta, semestre_id + ".db"))).as_uri() + "?mode=ro"
        with closing(sqlite3.connect(uri, uri=True)) as conexion:
            nombre, cerrado = conexion.execute("SELECT nombre, cerrado FROM archivo").fetchone()
            boletas = conexion.execute("SELECT COUNT(*) FROM boletas").fetchone()[0]
        return {"id": semestre_id, "nombre": nombre, "cerrado": cerrado, "boletas": int(boletas)}

    def guardar(self, origen, nombre):
        """Copia la tabla `boletas` de la conexión `origen` a un archivo nuevo. Devuelve sus datos.

        Quien llama debe tener la transacción de escritura abierta en `origen`,
        para que nadie cambie las boletas mientras se copian.
        """
        nombre = revisar_nombre(nombre)
        if any(s["nombre"].lower() == nombre.lower() for s in self.listar()):
            raise ErrorSemestre("Ya hay un semestre guardado con el nombre «%s». Use otro nombre." % nombre)
        filas = [tuple(fila) for fila in origen.execute('SELECT * FROM boletas ORDER BY "ID Boleta"')]
        if not filas:
            raise ErrorSemestre("No hay boletas que guardar: el semestre actual está vacío.")
        esquema = origen.execute(
            "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'boletas'").fetchone()[0]
        ahora = datetime.now()
        semestre_id = ahora.strftime("semestre-%Y%m%d-%H%M%S")
        definitivo = os.path.join(self.carpeta, semestre_id + ".db")
        temporal = definitivo + ".tmp"
        try:
            os.makedirs(self.carpeta, exist_ok=True)
            if os.path.exists(definitivo):
                raise ErrorSemestre("Se acaba de guardar otro semestre. Vuelva a intentarlo.")
            if os.path.exists(temporal):
                os.remove(temporal)
            with closing(sqlite3.connect(temporal)) as copia:
                copia.execute(esquema)
                copia.executemany("INSERT INTO boletas VALUES (%s)" % ", ".join("?" * len(filas[0])), filas)
                copia.execute("CREATE TABLE archivo (nombre TEXT, cerrado TEXT)")
                copia.execute("INSERT INTO archivo VALUES (?, ?)", (nombre, ahora.strftime(FORMATO_CERRADO)))
                copia.commit()
            # Se vuelve a leer desde el disco: solo se acepta si es idéntica.
            with closing(sqlite3.connect(temporal)) as copia:
                if copia.execute('SELECT * FROM boletas ORDER BY "ID Boleta"').fetchall() != filas:
                    raise ErrorSemestre("La copia del semestre no quedó completa. No se cambió nada.")
            os.rename(temporal, definitivo)
        except (OSError, sqlite3.Error) as error:
            raise ErrorSemestre("No se pudo guardar el semestre: %s" % error) from None
        finally:
            if os.path.exists(temporal):
                os.remove(temporal)
        return {"id": semestre_id, "nombre": nombre, "cerrado": ahora.strftime(FORMATO_CERRADO),
                "boletas": len(filas)}

    def apartar(self, semestre_id):
        """Saca de la lista un semestre que ya se reabrió, sin borrar su archivo."""
        ruta = self.ruta(semestre_id)
        try:
            os.rename(ruta, ruta + datetime.now().strftime(".reabierto-%Y%m%d-%H%M%S"))
        except OSError as error:
            raise ErrorSemestre("El semestre se reabrió, pero su copia sigue en la lista: %s" % error) from None

    def descartar(self, semestre_id):
        """Borra la copia de un cierre que no llegó a completarse (la base actual sigue entera)."""
        try:
            os.remove(self.ruta(semestre_id))
        except (OSError, ErrorSemestre):
            pass
