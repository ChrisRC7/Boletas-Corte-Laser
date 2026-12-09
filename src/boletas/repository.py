"""Capa de acceso a datos (patrón Repository) sobre SQLite.

`BoletaRepository` es la *única* parte del programa que sabe que las boletas se
guardan en una base de datos SQLite. Toda la interfaz trabaja contra estos
métodos y recibe diccionarios `{columna: valor}` (los vacíos como '').

- Cada alta o edición es una transacción que se escribe al momento y
  solo toca la fila de esa boleta: dos PCs con la misma base de datos no se
  pisan los cambios de boletas distintas. Cada consulta lee la base de datos,
  así que siempre se ve lo último que guardó cualquier equipo.
- Todas las columnas (menos `ID Boleta`) se guardan como texto, igual que en el
  Excel original (True -> 'True').
- La primera vez, si no existe la base de datos pero sí el Excel anterior
  (`config.EXCEL_FILE`), se importa (ver `excel_antiguo.py`). El Excel no se
  modifica: queda como respaldo.

Los errores de SQLite se relanzan como `ErrorDatos`, con un mensaje apto para
mostrarse; la capa de UI lo traduce a un diálogo.

Las consultas derivadas (búsqueda, orden por prioridad...) están en
`repositorio_base.py`, compartidas con el repositorio remoto. `crear()` elige
entre este repositorio y el servidor de la Jetson según la configuración.

Compatible con Python 3.6: el servidor de la Jetson (`servidor.py`) lo usa
para guardar las boletas.
"""

import os
import sqlite3
from contextlib import closing

from . import config, excel_antiguo
from .repositorio_base import ID, ErrorDatos, RepositorioBase, nombre_pieza

TABLA = "boletas"
# Segundos que se espera si otro equipo está escribiendo en ese instante.
ESPERA_BLOQUEO = 10


def _q(nombre):
    """Nombre de columna entre comillas (tienen espacios y tildes: "ID Boleta", "Carné")."""
    return '"' + str(nombre).replace('"', '""') + '"'


class BoletaRepository(RepositorioBase):
    """Boletas en un archivo SQLite (en esta PC, en una carpeta compartida o en el servidor)."""

    def __init__(self, db_file=None, excel_file=None):
        # Se leen aquí (no como valor por defecto del parámetro) para respetar
        # las rutas cambiadas desde la Configuración.
        self.db_file = db_file or config.DB_FILE
        self.excel_file = excel_file or config.EXCEL_FILE
        self.ubicacion = self.db_file
        self.importadas = None

    # --- Conexión -----------------------------------------------------------
    def _conectar(self):
        conexion = sqlite3.connect(self.db_file, timeout=ESPERA_BLOQUEO, isolation_level=None)
        conexion.row_factory = sqlite3.Row
        return conexion

    def _error(self, error):
        if isinstance(error, sqlite3.OperationalError) and 'locked' in str(error).lower():
            return ErrorDatos(f"La base de datos '{self.db_file}' está ocupada por otro equipo o programa.\n"
                              "Espere un momento y vuelva a intentarlo.")
        if isinstance(error, sqlite3.OperationalError) and 'readonly' in str(error).lower():
            return ErrorDatos(f"No hay permiso para escribir en '{self.db_file}'.")
        return ErrorDatos(f"Error en la base de datos '{self.db_file}': {error}")

    def _leer(self, sql, parametros=()):
        """Ejecuta una consulta y devuelve las filas como diccionarios (vacíos -> '')."""
        try:
            with closing(self._conectar()) as conexion:
                filas = conexion.execute(sql, parametros).fetchall()
        except sqlite3.Error as error:
            raise self._error(error) from None
        return [{clave: ('' if fila[clave] is None else fila[clave]) for clave in fila.keys()}
                for fila in filas]

    def _escribir(self, operacion):
        """Ejecuta `operacion(conexion)` en una transacción: o se guarda todo o nada."""
        try:
            with closing(self._conectar()) as conexion:
                conexion.execute("BEGIN IMMEDIATE")
                try:
                    resultado = operacion(conexion)
                    conexion.execute("COMMIT")
                except BaseException:
                    conexion.execute("ROLLBACK")
                    raise
                return resultado
        except sqlite3.Error as error:
            raise self._error(error) from None

    @staticmethod
    def _columnas(conexion):
        return [fila[1] for fila in conexion.execute(f"PRAGMA table_info({TABLA})")]

    # --- Arranque -----------------------------------------------------------
    def load(self):
        """Prepara la base de datos: la crea, importa el Excel anterior o la actualiza.

        Lanza `ErrorDatos` si la base de datos (o el Excel a importar) no se
        puede leer; en ese caso no se crea ni se modifica nada.
        """
        nueva = not os.path.exists(self.db_file)
        antiguas = None
        if nueva and os.path.exists(self.excel_file):
            try:
                antiguas = excel_antiguo.leer(self.excel_file)
            except excel_antiguo.ErrorExcel as error:
                raise ErrorDatos(str(error)) from None

        try:
            self._escribir(lambda conexion: self._preparar(conexion, antiguas))
        except ErrorDatos:
            if nueva and os.path.exists(self.db_file):
                os.remove(self.db_file)  # No dejar una base de datos vacía a medio crear.
            raise
        self.importadas = len(antiguas) if antiguas is not None else None

    def _preparar(self, conexion, antiguas):
        columnas = ", ".join(f"{_q(c)} TEXT" for c in config.COLUMNAS if c != ID)
        conexion.execute(f"CREATE TABLE IF NOT EXISTS {TABLA} ({_q(ID)} INTEGER PRIMARY KEY, {columnas})")
        # Columnas añadidas en versiones nuevas del programa.
        existentes = self._columnas(conexion)
        for columna in config.COLUMNAS:
            if columna not in existentes:
                conexion.execute(f"ALTER TABLE {TABLA} ADD COLUMN {_q(columna)} TEXT")
        # Fases que cambiaron de nombre (`Fase Actual` guarda el nombre tal cual).
        for vieja, actual in config.FASES_RENOMBRADAS.items():
            conexion.execute(f'UPDATE {TABLA} SET "Fase Actual" = ? WHERE "Fase Actual" = ?', (actual, vieja))
        for registro in antiguas or []:
            self._insertar(conexion, registro)

    def _insertar(self, conexion, registro):
        """Inserta una fila; las columnas que no existan (datos de fases eliminadas) se crean."""
        existentes = self._columnas(conexion)
        for columna in registro:
            if columna not in existentes:
                conexion.execute(f"ALTER TABLE {TABLA} ADD COLUMN {_q(columna)} TEXT")
        claves = list(registro)
        conexion.execute(
            f"INSERT INTO {TABLA} ({', '.join(_q(c) for c in claves)}) VALUES ({', '.join('?' for _ in claves)})",
            [int(registro[c]) if c == ID else self._como_texto(registro[c]) for c in claves])

    @staticmethod
    def _como_texto(valor):
        """Valor listo para guardar: todo se guarda como texto (True -> 'True', None -> '')."""
        return '' if valor is None else str(valor)

    # --- Consultas --------------------------------------------------------
    def all(self):
        return self._leer(f"SELECT * FROM {TABLA} ORDER BY {_q(ID)}")

    def _de_fase(self, fase):
        return self._leer(f'SELECT * FROM {TABLA} WHERE "Fase Actual" = ? ORDER BY {_q(ID)}', (fase,))

    def get_by_id(self, boleta_id):
        filas = self._leer(f"SELECT * FROM {TABLA} WHERE {_q(ID)} = ?", (int(boleta_id),))
        return filas[0] if filas else None

    def get_next_id(self):
        filas = self._leer(f"SELECT MAX({_q(ID)}) AS maximo FROM {TABLA}")
        return int(filas[0]['maximo'] or 0) + 1

    def numero_impresion(self, carne, boleta_id):
        """Cuenta las boletas del mismo carné con un ID menor que `boleta_id` (+1)."""
        carne = str(carne).strip()
        if not carne:
            return 1
        filas = self._leer(f'SELECT COUNT(*) AS n FROM {TABLA} WHERE TRIM("Carné") = ? AND {_q(ID)} < ?',
                           (carne, int(boleta_id)))
        return int(filas[0]['n']) + 1

    # --- Modificaciones (se guardan en la base de datos al momento) --------
    def add(self, record):
        """Guarda una boleta nueva y devuelve su número (ver `RepositorioBase.add`).

        El ID que traiga `record` se ignora: `BEGIN IMMEDIATE` bloquea las demás
        escrituras mientras se calcula `MAX(ID) + 1` y se inserta, así que dos
        altas simultáneas (de esta u otra PC, o del servidor) reciben números
        distintos. `record` se actualiza con el ID y el nombre asignados.
        """
        def alta(conexion):
            fila = conexion.execute(f"SELECT COALESCE(MAX({_q(ID)}), 0) + 1 FROM {TABLA}").fetchone()
            nuevo = int(fila[0])
            registro = dict(record)
            registro[ID] = nuevo
            carne = str(registro.get('Carné', '')).strip()
            if not str(registro.get('Nombre_Pieza', '')).strip() and carne:
                previas = conexion.execute(
                    f'SELECT COUNT(*) FROM {TABLA} WHERE TRIM("Carné") = ? AND {_q(ID)} < ?',
                    (carne, nuevo)).fetchone()[0]
                registro['Nombre_Pieza'] = nombre_pieza(nuevo, carne, int(previas) + 1)
            self._insertar(conexion, registro)
            return registro

        guardado = self._escribir(alta)
        record.update(guardado)
        return guardado[ID]

    def update(self, boleta_id, form_data):
        """Actualiza los campos de una boleta existente.

        Devuelve True si se encontró y actualizó, False si no existe. Si no se
        puede guardar, la boleta queda como estaba y se lanza `ErrorDatos`.
        """
        def cambio(conexion):
            existentes = self._columnas(conexion)
            claves = [c for c in form_data if c in existentes and c != ID]
            if not claves:
                return conexion.execute(f"SELECT 1 FROM {TABLA} WHERE {_q(ID)} = ?",
                                        (int(boleta_id),)).fetchone() is not None
            cursor = conexion.execute(
                f"UPDATE {TABLA} SET {', '.join(f'{_q(c)} = ?' for c in claves)} WHERE {_q(ID)} = ?",
                [self._como_texto(form_data[c]) for c in claves] + [int(boleta_id)])
            return cursor.rowcount > 0

        return self._escribir(cambio)


def crear():
    """Repositorio según la configuración: el servidor (`config.SERVIDOR_URL`) o SQLite local."""
    if str(config.SERVIDOR_URL).strip():
        from .repositorio_remoto import RepositorioRemoto
        return RepositorioRemoto(config.SERVIDOR_URL, config.SERVIDOR_CLAVE)
    return BoletaRepository()
