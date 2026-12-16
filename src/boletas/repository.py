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
- El número de una boleta nueva se **reserva** al abrir el formulario
  (`reservar_numero`) con un contador en la tabla `numeracion`, dentro de una
  transacción: dos PCs que crean una boleta al mismo tiempo reciben números
  distintos desde el primer momento. Un número reservado que no se guarda se
  libera siempre (`liberar_numero`, tabla `numeros_libres`): la próxima
  reserva toma el menor número libre y, al guardar, si hay un número libre
  menor que el reservado, la boleta se guarda con ese (`add` lo indica para
  que la interfaz avise al operador).
- La primera vez, si no existe la base de datos pero sí el Excel anterior
  (`config.EXCEL_FILE`), se importa (ver `excel_antiguo.py`). El Excel no se
  modifica: queda como respaldo.

- Al **cerrar el semestre** (`cerrar_semestre`) las boletas se copian a un
  archivo aparte (`semestres.py`), se comprueba la copia y la base empieza de
  cero. La tabla `semestre` guarda una clave que cambia en cada cierre: una
  boleta abierta antes del cierre no se puede guardar en el semestre nuevo.
  `reabrir_semestre` hace lo contrario: guarda lo actual y recupera uno cerrado.

Los errores de SQLite se relanzan como `ErrorDatos`, con un mensaje apto para
mostrarse; la capa de UI lo traduce a un diálogo.

Las consultas derivadas (búsqueda, orden por prioridad...) están en
`repositorio_base.py`, compartidas con el repositorio remoto. `crear()` elige
entre este repositorio y el servidor de la Jetson según la configuración.

Compatible con Python 3.6: el servidor de la Jetson (`servidor.py`) lo usa
para guardar las boletas.

Con `solo_lectura=True` (lo usa el portal web de los estudiantes) la conexión se
abre en modo de solo lectura: SQLite rechaza cualquier escritura y nunca crea
el archivo si no existe.
"""

import os
import sqlite3
import uuid
from contextlib import closing
from pathlib import Path

from . import config, excel_antiguo
from .configuracion_compartida import AlmacenConfiguracion, ContrasenaIncorrecta, ErrorConfiguracion
from .repositorio_base import (ID, BoletaCambiada, ContrasenaRechazada, ErrorDatos, RepositorioBase,
                               huella_boleta, nombre_pieza, numero_de)
from .semestres import ArchivoSemestres, ErrorSemestre

TABLA = "boletas"
# Tabla de una sola fila con el último número de boleta reservado.
TABLA_NUMERACION = "numeracion"
# Números que se reservaron y se liberaron sin guardar (se vuelven a usar, el menor primero).
TABLA_LIBRES = "numeros_libres"
# Tabla de una sola fila con la clave del semestre en curso y su nombre (solo si es uno reabierto).
TABLA_SEMESTRE = "semestre"
# Segundos que se espera si otro equipo está escribiendo en ese instante.
ESPERA_BLOQUEO = 10


MENSAJE_OTRO_SEMESTRE = ("Mientras esta boleta estaba abierta se cerró el semestre y la numeración empezó de "
                         "cero, así que no se puede guardar con este número. Cierre esta ventana y, si la "
                         "boleta es del semestre nuevo, vuelva a crearla.")


def _q(nombre):
    """Nombre de columna entre comillas (tienen espacios y tildes: "ID Boleta", "Carné")."""
    return '"' + str(nombre).replace('"', '""') + '"'


class BoletaRepository(RepositorioBase):
    """Boletas en un archivo SQLite (en esta PC, en una carpeta compartida o en el servidor)."""

    def __init__(self, db_file=None, excel_file=None, solo_lectura=False):
        # Se leen aquí (no como valor por defecto del parámetro) para respetar
        # las rutas cambiadas desde la Configuración.
        self.db_file = db_file or config.DB_FILE
        self.excel_file = excel_file or config.EXCEL_FILE
        self.ubicacion = self.db_file
        # True = solo consultas (portal web): `load` y todo lo que escribe falla con ErrorDatos.
        self.solo_lectura = solo_lectura
        # Boletas importadas del Excel anterior en este arranque (None = no hubo importación).
        self.importadas = None

    # --- Conexión -----------------------------------------------------------
    def _conectar(self):
        if self.solo_lectura:
            uri = Path(os.path.abspath(self.db_file)).as_uri() + "?mode=ro"
            conexion = sqlite3.connect(uri, uri=True, timeout=ESPERA_BLOQUEO, isolation_level=None)
        else:
            conexion = sqlite3.connect(self.db_file, timeout=ESPERA_BLOQUEO, isolation_level=None)
        conexion.row_factory = sqlite3.Row
        return conexion

    def _error(self, error):
        if isinstance(error, sqlite3.OperationalError) and 'locked' in str(error).lower():
            return ErrorDatos(f"La base de datos '{self.db_file}' está ocupada por otro equipo o programa.\n"
                              "Espere un momento y vuelva a intentarlo.")
        if isinstance(error, sqlite3.OperationalError) and 'readonly' in str(error).lower():
            return ErrorDatos(f"No hay permiso para escribir en '{self.db_file}'.")
        if self.solo_lectura and 'unable to open' in str(error).lower():
            return ErrorDatos(f"No se encontró o no se puede abrir la base de datos '{self.db_file}'.")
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
        # Contador de números reservados (bases de datos de versiones anteriores
        # no lo tienen: empieza en el número más alto que ya existe).
        conexion.execute(f"CREATE TABLE IF NOT EXISTS {TABLA_NUMERACION} (ultimo INTEGER NOT NULL)")
        if conexion.execute(f"SELECT COUNT(*) FROM {TABLA_NUMERACION}").fetchone()[0] == 0:
            conexion.execute(f"INSERT INTO {TABLA_NUMERACION} (ultimo) VALUES (?)", (self._ultimo(conexion),))
        conexion.execute(f"CREATE TABLE IF NOT EXISTS {TABLA_LIBRES} (numero INTEGER PRIMARY KEY)")
        conexion.execute(f"CREATE TABLE IF NOT EXISTS {TABLA_SEMESTRE} "
                         "(clave TEXT NOT NULL, nombre TEXT NOT NULL DEFAULT '')")
        if 'nombre' not in [fila[1] for fila in conexion.execute(f"PRAGMA table_info({TABLA_SEMESTRE})")]:
            conexion.execute(f"ALTER TABLE {TABLA_SEMESTRE} ADD COLUMN nombre TEXT NOT NULL DEFAULT ''")
        if conexion.execute(f"SELECT COUNT(*) FROM {TABLA_SEMESTRE}").fetchone()[0] == 0:
            conexion.execute(f"INSERT INTO {TABLA_SEMESTRE} (clave) VALUES (?)", (uuid.uuid4().hex,))

    @staticmethod
    def _ultimo(conexion):
        """Último número usado: el mayor entre el contador de reservas y las boletas guardadas.

        Se toman los dos porque una versión anterior del programa (o la
        importación del Excel) puede guardar boletas sin pasar por el contador.
        """
        guardado = conexion.execute(f"SELECT COALESCE(MAX({_q(ID)}), 0) FROM {TABLA}").fetchone()[0]
        reservado = 0
        if conexion.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?",
                            (TABLA_NUMERACION,)).fetchone():
            fila = conexion.execute(f"SELECT MAX(ultimo) FROM {TABLA_NUMERACION}").fetchone()
            reservado = fila[0] or 0
        return max(int(guardado), int(reservado))

    @staticmethod
    def _fijar_ultimo(conexion, numero):
        conexion.execute(f"UPDATE {TABLA_NUMERACION} SET ultimo = ?", (int(numero),))

    @staticmethod
    def _menor_libre(conexion):
        """Menor número liberado que todavía no se volvió a usar (o None)."""
        return conexion.execute(f"SELECT MIN(numero) FROM {TABLA_LIBRES}").fetchone()[0]

    @staticmethod
    def _marcar_libre(conexion, numero, libre):
        if libre:
            conexion.execute(f"INSERT OR IGNORE INTO {TABLA_LIBRES} (numero) VALUES (?)", (int(numero),))
        else:
            conexion.execute(f"DELETE FROM {TABLA_LIBRES} WHERE numero = ?", (int(numero),))

    def _tomar_numero(self, conexion):
        """Toma el menor número libre o, si no hay, el siguiente del contador."""
        libre = self._menor_libre(conexion)
        if libre is not None:
            self._marcar_libre(conexion, libre, False)
            return int(libre)
        nuevo = self._ultimo(conexion) + 1
        self._fijar_ultimo(conexion, nuevo)
        return nuevo

    @staticmethod
    def _existe(conexion, boleta_id):
        return conexion.execute(f"SELECT 1 FROM {TABLA} WHERE {_q(ID)} = ?",
                                (int(boleta_id),)).fetchone() is not None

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
        try:
            with closing(self._conectar()) as conexion:
                return self._ultimo(conexion) + 1
        except sqlite3.Error as error:
            raise self._error(error) from None

    def por_carne(self, carne):
        """Boletas de un carné (el número exacto, sin espacios alrededor), por número de boleta."""
        carne = str(carne).strip()
        if not carne:
            return []
        return self._leer(f'SELECT * FROM {TABLA} WHERE TRIM("Carné") = ? ORDER BY {_q(ID)}', (carne,))

    def numero_impresion(self, carne, boleta_id):
        """Cuenta las boletas del mismo carné con un ID menor que `boleta_id` (+1)."""
        carne = str(carne).strip()
        if not carne:
            return 1
        filas = self._leer(f'SELECT COUNT(*) AS n FROM {TABLA} WHERE TRIM("Carné") = ? AND {_q(ID)} < ?',
                           (carne, int(boleta_id)))
        return int(filas[0]['n']) + 1

    # --- Numeración -------------------------------------------------------
    def reservar_numero(self):
        """Reserva el número de una boleta nueva (ver `RepositorioBase.reservar_numero`).

        Toma el menor número liberado o, si no hay, sube el contador.
        `BEGIN IMMEDIATE` bloquea las demás escrituras mientras tanto, así que
        dos reservas simultáneas (de esta u otra PC, o del servidor) nunca
        reciben el mismo número.
        """
        return self._escribir(self._tomar_numero)

    def liberar_numero(self, boleta_id, semestre=None):
        """Devuelve un número reservado que no se guardó (ver `RepositorioBase.liberar_numero`)."""
        boleta_id = int(boleta_id)

        def liberar(conexion):
            if self._es_otro_semestre(conexion, semestre):
                return False  # Ese número era del semestre que ya se cerró.
            if boleta_id < 1 or boleta_id > self._ultimo(conexion) or self._existe(conexion, boleta_id):
                return False  # Nunca se reservó, o ya se guardó una boleta con ese número.
            self._marcar_libre(conexion, boleta_id, True)
            return True

        return self._escribir(liberar)

    # --- Modificaciones (se guardan en la base de datos al momento) --------
    def add(self, record, semestre=None):
        """Guarda una boleta nueva y devuelve su número (ver `RepositorioBase.add`).

        Si `record` trae el número que se reservó al abrir el formulario, se
        guarda con ese, salvo que haya un número libre menor: entonces se usa
        el menor y el reservado queda libre. Si no trae número, se toma uno en
        la misma transacción. `record` se actualiza con el ID y el nombre
        asignados. Los campos que no son columnas de la tabla se ignoran, igual
        que en `update`: un cliente no puede añadir columnas.
        """
        reservado = numero_de(record.get(ID))

        def alta(conexion):
            self._exigir_semestre(conexion, semestre)
            if reservado is None:
                nuevo = self._tomar_numero(conexion)
            else:
                if reservado > self._ultimo(conexion):
                    # Toda reserva sube el contador: este número es de antes de cerrar el semestre.
                    raise ErrorDatos(MENSAJE_OTRO_SEMESTRE)
                if self._existe(conexion, reservado):
                    raise ErrorDatos(f"Ya existe una boleta con el número {reservado}. "
                                     "Cierre esta boleta y vuelva a crearla para recibir un número nuevo.")
                libre = self._menor_libre(conexion)
                if libre is not None and libre < reservado:
                    # Hay un número anterior libre: se usa ese y el reservado queda libre.
                    nuevo = int(libre)
                    self._marcar_libre(conexion, nuevo, False)
                    self._marcar_libre(conexion, reservado, True)
                else:
                    nuevo = reservado
                    self._marcar_libre(conexion, nuevo, False)
            columnas = self._columnas(conexion)
            registro = {c: valor for c, valor in record.items() if c in columnas}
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

    def update(self, boleta_id, form_data, semestre=None, huella=None):
        """Actualiza los campos de una boleta existente.

        Devuelve True si se encontró y actualizó, False si no existe. Si no se
        puede guardar, la boleta queda como estaba y se lanza `ErrorDatos`
        (`BoletaCambiada` si otra PC la cambió; ver `RepositorioBase.update`).
        """
        def cambio(conexion):
            self._exigir_semestre(conexion, semestre)
            existentes = self._columnas(conexion)
            claves = [c for c in form_data if c in existentes and c != ID]
            fila = conexion.execute(f"SELECT * FROM {TABLA} WHERE {_q(ID)} = ?", (int(boleta_id),)).fetchone()
            if fila is None or not claves:
                return fila is not None
            if huella and huella != huella_boleta(dict(fila)):
                if all(self._como_texto(fila[c]) == self._como_texto(form_data[c]) for c in claves):
                    return True
                raise BoletaCambiada("Otra PC cambió esta boleta mientras estaba abierta aquí.")
            if 'Bandejas' not in form_data and self._como_texto(fila['Bandejas']).strip():
                # Una app anterior multiplicaría el precio por las copias, que ya están en las bandejas.
                raise ErrorDatos("Esta boleta se imprime en varias bandejas y esta versión de la aplicación no las "
                                 "conoce. No se guardó nada: actualice la aplicación en esta PC "
                                 "(⚙ Configuración → Buscar actualizaciones…).")
            cursor = conexion.execute(
                f"UPDATE {TABLA} SET {', '.join(f'{_q(c)} = ?' for c in claves)} WHERE {_q(ID)} = ?",
                [self._como_texto(form_data[c]) for c in claves] + [int(boleta_id)])
            return cursor.rowcount > 0

        return self._escribir(cambio)

    # --- Cambios y semestres ------------------------------------------------
    def estado(self):
        try:
            archivo = os.stat(self.db_file)  # SQLite lo escribe en cada transacción.
            huella = "%d-%d" % (archivo.st_mtime_ns, archivo.st_size)
        except OSError:
            huella = None
        filas = self._leer(f"SELECT clave, nombre FROM {TABLA_SEMESTRE}")
        return {'huella': huella, 'semestre': filas[0]['clave'] if filas else None,
                'nombre': filas[0]['nombre'] if filas else ''}

    @staticmethod
    def _es_otro_semestre(conexion, semestre):
        if not semestre:
            return False  # Una versión anterior de la app no lo indica.
        return conexion.execute(f"SELECT clave FROM {TABLA_SEMESTRE}").fetchone()[0] != semestre

    def _exigir_semestre(self, conexion, semestre):
        if self._es_otro_semestre(conexion, semestre):
            raise ErrorDatos(MENSAJE_OTRO_SEMESTRE)

    @property
    def _carpeta(self):
        return os.path.dirname(os.path.abspath(self.db_file))

    def semestres(self):
        return ArchivoSemestres(self._carpeta).listar(), AlmacenConfiguracion(self._carpeta).tiene_contrasena()

    def boletas_de_semestre(self, semestre_id):
        try:
            ruta = ArchivoSemestres(self._carpeta).ruta(semestre_id)
        except ErrorSemestre as error:
            raise ErrorDatos(str(error)) from None
        return BoletaRepository(ruta, solo_lectura=True).all()

    def _empezar_semestre(self, conexion, nombre=''):
        """Vacía la base y cambia la clave: lo abierto antes ya no se puede guardar."""
        conexion.execute(f"DELETE FROM {TABLA}")
        conexion.execute(f"DELETE FROM {TABLA_LIBRES}")
        self._fijar_ultimo(conexion, 0)
        conexion.execute(f"UPDATE {TABLA_SEMESTRE} SET clave = ?, nombre = ?", (uuid.uuid4().hex, nombre))

    def _cambiar_semestre(self, cambio, guardado, contrasena, contrasena_nueva):
        """Ejecuta `cambio(conexion)` en una transacción, si la contraseña es correcta.

        `guardado` es el diccionario donde `cambio` deja los datos del semestre
        que archivó: si el cambio no se completa, esa copia sobra.
        """
        almacen = AlmacenConfiguracion(self._carpeta)
        try:
            almacen.comprobar_contrasena(contrasena, contrasena_nueva)
            if contrasena_nueva:
                almacen.definir_contrasena(contrasena_nueva)
            self._escribir(cambio)
        except ContrasenaIncorrecta as error:
            raise ContrasenaRechazada(str(error)) from None
        except (ErrorConfiguracion, ErrorSemestre) as error:
            raise ErrorDatos(str(error)) from None
        except ErrorDatos:
            # La copia solo se borra si se comprueba que las boletas siguen en la base.
            if guardado and self.all() == self.boletas_de_semestre(guardado['id']):
                ArchivoSemestres(self._carpeta).descartar(guardado['id'])
            raise

    def cerrar_semestre(self, nombre, contrasena, contrasena_nueva=None):
        guardado = {}

        def cierre(conexion):
            # Con la escritura bloqueada: primero la copia (ya comprobada) y solo después se vacía.
            guardado.update(ArchivoSemestres(self._carpeta).guardar(conexion, nombre))
            self._empezar_semestre(conexion)

        self._cambiar_semestre(cierre, guardado, contrasena, contrasena_nueva)
        return guardado

    def reabrir_semestre(self, semestre_id, contrasena, contrasena_nueva=None, nombre_actual=None):
        archivo = ArchivoSemestres(self._carpeta)
        reabierto, guardado = {}, {}

        def reapertura(conexion):
            archivo.ruta(semestre_id)  # Lanza ErrorSemestre si no existe.
            reabierto.update(next(s for s in archivo.listar() if s['id'] == semestre_id))
            boletas = self.boletas_de_semestre(semestre_id)
            if conexion.execute(f"SELECT 1 FROM {TABLA} LIMIT 1").fetchone():
                if not str(nombre_actual or '').strip():
                    raise ErrorSemestre("El semestre actual tiene boletas: escriba un nombre para guardarlas "
                                        "antes de reabrir otro.")
                guardado.update(archivo.guardar(conexion, nombre_actual))
            self._empezar_semestre(conexion, reabierto['nombre'])
            for boleta in boletas:
                fase = boleta.get('Fase Actual', '')
                self._insertar(conexion, dict(boleta, **{'Fase Actual': config.FASES_RENOMBRADAS.get(fase, fase)}))
            if conexion.execute(f"SELECT COUNT(*) FROM {TABLA}").fetchone()[0] != len(boletas):
                raise ErrorSemestre("No se pudieron recuperar todas las boletas del semestre. No se cambió nada.")
            self._fijar_ultimo(conexion, max([int(b[ID]) for b in boletas] or [0]))

        self._cambiar_semestre(reapertura, guardado, contrasena, contrasena_nueva)
        try:
            archivo.apartar(semestre_id)
        except ErrorSemestre as error:
            raise ErrorDatos(str(error)) from None
        return reabierto, guardado or None


def crear():
    """Repositorio según la configuración: el servidor (`config.SERVIDOR_URL`, con copia local) o SQLite."""
    if str(config.SERVIDOR_URL).strip():
        from .repositorio_remoto import RepositorioRemoto
        from .repositorio_respaldado import RepositorioRespaldado
        from .respaldo_local import RespaldoLocal
        return RepositorioRespaldado(
            RepositorioRemoto(config.SERVIDOR_URL, config.SERVIDOR_CLAVE, config.SERVIDOR_HUELLA),
            RespaldoLocal(config.SERVIDOR_URL, config.SERVIDOR_CLAVE))
    return BoletaRepository()
