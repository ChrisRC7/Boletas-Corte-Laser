"""Consultas comunes a los repositorios de boletas (local y remoto), sin UI.

Hay dos formas de guardar las boletas:

- `repository.BoletaRepository`: archivo SQLite en esta PC (o carpeta compartida).
- `repositorio_remoto.RepositorioRemoto`: el servidor de la Jetson
  (`servidor.py`), que es el único que toca la base de datos.

Ambos heredan de `RepositorioBase`, que arma las consultas *derivadas*
(búsqueda, orden por prioridad, datos del usuario) a partir de unas pocas
operaciones básicas. Estas consultas se hacen siempre en la PC que las pide,
porque dependen de las opciones editables de esa PC (`config.USOS`...).

Se mantiene compatible con Python 3.6: el servidor de la Jetson importa este
módulo.
"""

from datetime import datetime

from . import catalogo, config
from .fechas import leer_fecha_hora

ID = 'ID Boleta'


class ErrorDatos(Exception):
    """No se pudo leer o escribir la base de datos. El mensaje es apto para mostrarse."""


class RepositorioBase:
    """Interfaz pública de los repositorios. Las subclases implementan las operaciones básicas."""

    # Boletas importadas del Excel anterior en este arranque (None = no hubo importación).
    importadas = None
    # Texto que identifica dónde están los datos (ruta del archivo o dirección del servidor).
    ubicacion = ''

    # --- Operaciones básicas (las implementa cada subclase) ------------------
    def load(self):
        """Prepara los datos para usarlos. Lanza `ErrorDatos` si no se puede."""
        raise NotImplementedError

    def all(self):
        """Todas las boletas (lista de diccionarios, vacíos -> ''), por número de boleta."""
        raise NotImplementedError

    def _de_fase(self, fase):
        """Boletas cuya `Fase Actual` es `fase`, por número de boleta."""
        raise NotImplementedError

    def get_by_id(self, boleta_id):
        """Datos de una boleta como diccionario (vacíos -> ''), o None."""
        raise NotImplementedError

    def get_next_id(self):
        """Número que *probablemente* tendrá la próxima boleta (solo para mostrarlo).

        El número definitivo lo asigna `add` al guardar: si otra PC guarda antes,
        la boleta recibe el siguiente.
        """
        raise NotImplementedError

    def numero_impresion(self, carne, boleta_id):
        """Número de impresión del usuario para una boleta: 1 si es su primera."""
        raise NotImplementedError

    def add(self, record):
        """Guarda una boleta nueva y devuelve el número que se le asignó.

        El número se asigna dentro de la misma transacción que la guarda, así
        dos PCs que guardan a la vez nunca reciben el mismo. Si `Nombre_Pieza`
        viene vacío y hay carné, se genera con ese número definitivo. Lanza
        `ErrorDatos` si no se pudo guardar.
        """
        raise NotImplementedError

    def update(self, boleta_id, form_data):
        """Actualiza una boleta. True si existía; lanza `ErrorDatos` si no se pudo guardar."""
        raise NotImplementedError

    # --- Consultas derivadas ------------------------------------------------
    def registros(self):
        """Todas las boletas como lista de diccionarios (valores vacíos -> '')."""
        return self.all()

    def search(self, field, term):
        """Filtra boletas por un campo y un término.

        - "ID Boleta": el número exacto (buscar 1 no devuelve la 10 ni la 11).
        - "Operador": busca en las columnas de operador de todas las fases.
        - El resto: el texto tal cual, en cualquier parte, sin distinguir mayúsculas.
        """
        term = str(term).strip()
        if field == ID:
            try:
                numero = int(term.lstrip('#'))
            except ValueError:
                return []
            boleta = self.get_by_id(numero)
            return [boleta] if boleta else []
        columnas = config.COLUMNAS_OPERADOR if field == "Operador" else [field]
        buscado = term.lower()
        return [boleta for boleta in self.all()
                if any(buscado in str(boleta.get(columna, '')).lower() for columna in columnas)]

    def filter_by_phase(self, fase):
        """Devuelve las boletas de una fase.

        En las fases con prioridad de impresión (Revisión e Impresión), el
        resultado se ordena por prioridad de uso y luego por fecha de recepción.
        """
        boletas = self._de_fase(fase)
        if fase in config.FASES_CON_PRIORIDAD:
            boletas.sort(key=lambda b: (
                catalogo.prioridad_uso(str(b.get('Uso', '')).strip()),
                leer_fecha_hora(b.get('F1_Fecha', ''), b.get('F1_Hora', '')) or datetime.max,
                int(b[ID])))
        return boletas

    def buscar_datos_usuario(self, campo, valor):
        """Datos del usuario (nombre, cuenta, carrera, carné, teléfono) de su boleta más reciente.

        `campo` es 'Carné' o 'Cuenta'. La comparación ignora mayúsculas y
        espacios. Devuelve un diccionario solo con los campos que tienen valor,
        o None si el usuario no tiene boletas anteriores.
        """
        valor = str(valor).strip().lower()
        if not valor or campo not in ('Carné', 'Cuenta'):
            return None
        coincidencias = [b for b in self.all() if str(b.get(campo, '')).strip().lower() == valor]
        if not coincidencias:
            return None
        ultima = coincidencias[-1]
        datos = {columna: str(ultima.get(columna, '')).strip() for columna in config.CAMPOS_DATOS_USUARIO}
        return {columna: dato for columna, dato in datos.items() if dato} or None


def nombre_pieza(boleta_id, carne, numero):
    """Nombre del archivo de la pieza: '<boleta>-<carné>-<n.º de impresión del usuario>'."""
    return "{}-{}-{}".format(boleta_id, carne, numero)
