"""Tabla de solo lectura para los listados (boletas, plan, historial, demanda).

`Tabla` es un `QTableView` con un modelo propio (`ModeloTabla`), así que se
llena de una vez aunque tenga miles de filas y se desplaza con suavidad. Da:

- filas completas seleccionables, con fondo y color de texto por fila;
- orden por columna al hacer clic en el encabezado (opcional), entendiendo
  números, fechas dd/mm/aaaa y horas;
- un aviso centrado cuando no hay filas, que explica por qué y qué hacer;
- la señal `activada(fila)` con doble clic o Enter y un menú de clic derecho.

Las filas se identifican siempre por su posición en la lista que se pasó a
`mostrar()` (aunque la tabla esté ordenada de otra forma).
"""

import re

from PySide6.QtCore import QAbstractTableModel, QModelIndex, QSortFilterProxyModel, Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QAbstractItemView, QHeaderView, QLabel, QStyle, QStyledItemDelegate,
                               QTableView)

from .menu_boton import crear_menu

ROL_ORDEN = Qt.UserRole + 1

_FECHA = re.compile(r"(\d{1,2})/(\d{1,2})/(\d{4})")
_HORA = re.compile(r"(\d{1,2}):(\d{2})\s*([AaPp])\.?\s*[Mm]\.?")
_ALINEACION = {"w": Qt.AlignLeft | Qt.AlignVCenter, "center": Qt.AlignCenter, "e": Qt.AlignRight | Qt.AlignVCenter}


def clave_orden(valor):
    """Texto que ordena bien números, fechas y horas (y el resto sin distinguir mayúsculas)."""
    texto = "" if valor is None else str(valor).strip()
    if not texto:
        return "0"
    numero = texto.replace(",", "")
    try:
        return f"1{float(numero) + 1e12:030.6f}"
    except ValueError:
        pass
    fecha = _FECHA.fullmatch(texto)
    if fecha:
        dia, mes, anio = fecha.groups()
        return f"2{anio}{int(mes):02d}{int(dia):02d}"
    hora = _HORA.fullmatch(texto)
    if hora:
        h, m, sufijo = int(hora.group(1)) % 12, int(hora.group(2)), hora.group(3).lower()
        return f"2{h + (12 if sufijo == 'p' else 0):02d}{m:02d}"
    return "3" + texto.lower()


class _DelegadoFondo(QStyledItemDelegate):
    """Pinta el fondo propio de cada fila (la hoja de estilos de las celdas lo ignoraría)."""

    def paint(self, pintor, opcion, indice):
        fondo = indice.data(Qt.BackgroundRole)
        if fondo is not None and not opcion.state & QStyle.State_Selected:
            pintor.fillRect(opcion.rect, fondo)
        super().paint(pintor, opcion, indice)


class ModeloTabla(QAbstractTableModel):
    """Filas (tuplas) con un fondo y un color de texto opcionales por fila."""

    def __init__(self, columnas, padre=None):
        super().__init__(padre)
        self._titulos = [c[0] for c in columnas]
        self._alineaciones = [_ALINEACION[c[2] if len(c) > 2 else "w"] for c in columnas]
        self._filas = []
        self._fondos = []
        self._textos = []

    def cargar(self, filas, fondos=None, colores_texto=None):
        self.beginResetModel()
        self._filas = [tuple(fila) for fila in filas]
        self._fondos = [QColor(c) if c else None for c in (fondos or [None] * len(self._filas))]
        self._textos = [QColor(c) if c else None for c in (colores_texto or [None] * len(self._filas))]
        self.endResetModel()

    def fila(self, numero):
        return self._filas[numero]

    # --- Interfaz de QAbstractTableModel ---------------------------------------
    def rowCount(self, padre=QModelIndex()):
        return 0 if padre.isValid() else len(self._filas)

    def columnCount(self, padre=QModelIndex()):
        return 0 if padre.isValid() else len(self._titulos)

    def data(self, indice, rol=Qt.DisplayRole):
        if not indice.isValid():
            return None
        fila, columna = indice.row(), indice.column()
        if rol == Qt.DisplayRole:
            valor = self._filas[fila][columna]
            return "" if valor is None else str(valor)
        if rol == ROL_ORDEN:
            return clave_orden(self._filas[fila][columna])
        if rol == Qt.TextAlignmentRole:
            return self._alineaciones[columna]
        if rol == Qt.BackgroundRole:
            return self._fondos[fila]
        if rol == Qt.ForegroundRole:
            return self._textos[fila]
        if rol == Qt.ToolTipRole:
            valor = str(self._filas[fila][columna] or "")
            return valor if len(valor) > 30 else None
        return None

    def headerData(self, seccion, orientacion, rol=Qt.DisplayRole):
        if orientacion == Qt.Horizontal:
            if rol == Qt.DisplayRole:
                return self._titulos[seccion]
            if rol == Qt.TextAlignmentRole:
                return self._alineaciones[seccion]
        return None


class Tabla(QTableView):
    """Listado de solo lectura. `columnas`: [(título, ancho, alineación 'w'|'center'|'e'), ...]."""

    activada = Signal(int)          # Fila (en la lista original) con doble clic o Enter.
    seleccion_cambiada = Signal()

    def __init__(self, columnas, padre=None, ordenable=True, alternar=True, alto_fila=32):
        super().__init__(padre)
        self.modelo = ModeloTabla(columnas, self)
        self._proxy = QSortFilterProxyModel(self)
        self._proxy.setSourceModel(self.modelo)
        self._proxy.setSortRole(ROL_ORDEN)
        self.setModel(self._proxy)
        self.setItemDelegate(_DelegadoFondo(self))

        self.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.setSelectionMode(QAbstractItemView.SingleSelection)
        self.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.setAlternatingRowColors(alternar)
        self.setShowGrid(False)
        self.setWordWrap(False)
        self.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.verticalHeader().hide()
        self.verticalHeader().setDefaultSectionSize(alto_fila)
        encabezado = self.horizontalHeader()
        encabezado.setHighlightSections(False)
        encabezado.setStretchLastSection(True)
        encabezado.setSectionResizeMode(QHeaderView.Interactive)
        for numero, columna in enumerate(columnas):
            self.setColumnWidth(numero, columna[1])
        if ordenable:
            self.setSortingEnabled(True)
            encabezado.setSortIndicator(-1, Qt.AscendingOrder)  # Sin ordenar: el orden de la lista.
            encabezado.setSortIndicatorClearable(True)

        self.doubleClicked.connect(lambda indice: self.activada.emit(self._fila_original(indice)))
        self.selectionModel().selectionChanged.connect(lambda *_: self.seleccion_cambiada.emit())

        self._aviso = QLabel(self)
        self._aviso.setObjectName("avisoVacio")
        self._aviso.setAlignment(Qt.AlignCenter)
        self._aviso.setWordWrap(True)
        self._aviso.setAttribute(Qt.WA_TransparentForMouseEvents)
        self._aviso.hide()
        self._menu = None

    # --- Contenido ---------------------------------------------------------------
    def mostrar(self, filas, fondos=None, colores_texto=None, vacio=""):
        """Reemplaza las filas. Si no hay ninguna, muestra `vacio` en el centro."""
        self.modelo.cargar(filas, fondos, colores_texto)
        self._aviso.setText(vacio)
        self._aviso.setVisible(not filas and bool(vacio))
        self._colocar_aviso()
        self.seleccion_cambiada.emit()

    def cantidad(self):
        return self.modelo.rowCount()

    def fila(self, numero):
        return self.modelo.fila(numero)

    # --- Selección ---------------------------------------------------------------
    def _fila_original(self, indice):
        return self._proxy.mapToSource(indice).row()

    def fila_elegida(self):
        """Fila elegida (posición en la lista de `mostrar()`) o None."""
        filas = self.selectionModel().selectedRows()
        return self._fila_original(filas[0]) if filas else None

    def valor_elegido(self, columna):
        fila = self.fila_elegida()
        return None if fila is None else self.modelo.fila(fila)[columna]

    def elegir(self, fila):
        """Selecciona la fila `fila` (posición en la lista de `mostrar()`)."""
        indice = self._proxy.mapFromSource(self.modelo.index(fila, 0))
        self.selectRow(indice.row())

    # --- Menú y teclado --------------------------------------------------------------
    def menu_contextual(self, opciones):
        """Menú de clic derecho sobre una fila: [(texto, función) | None]."""
        self._menu = crear_menu(self, opciones)
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(self._abrir_menu)

    def _abrir_menu(self, posicion):
        indice = self.indexAt(posicion)
        if not indice.isValid():
            return
        self.selectRow(indice.row())
        self._menu.popup(self.viewport().mapToGlobal(posicion))

    def keyPressEvent(self, evento):
        if evento.key() in (Qt.Key_Return, Qt.Key_Enter):
            fila = self.fila_elegida()
            if fila is not None:
                self.activada.emit(fila)
                return
        super().keyPressEvent(evento)

    # --- Aviso de tabla vacía -----------------------------------------------------
    def resizeEvent(self, evento):
        super().resizeEvent(evento)
        self._colocar_aviso()

    def _colocar_aviso(self):
        self._aviso.setGeometry(self.viewport().geometry().adjusted(24, 0, -24, 0))
