"""Tabla editable genérica (filas de campos con botones para agregar y quitar).

La usa la ventana de Configuración para editar listas de registros como los
usos, las impresoras o los colores de filamento. Cada columna se describe con
un diccionario:

    {"clave": "numero", "titulo": "Número", "tipo": "entero", "ancho": 80}

Tipos: "texto", "entero", "decimal", "bool" (casilla) y "opcion" (lista
desplegable editable; `opciones` es una función que devuelve los valores, así
se pueden refrescar con `actualizar_opciones()`). Con `"opcional": True` la celda
se puede dejar vacía (valor None).

Con `unicas` (claves de columnas) la combinación de esas celdas no se debe
repetir: al terminar de escribir una fila igual a otra (sin distinguir
mayúsculas ni tildes) se llama a `al_repetir(textos, número de la otra fila)`.
"""

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QHBoxLayout, QLineEdit, QVBoxLayout,
                               QWidget)

from .. import textos
from . import theme
from .componentes import boton, texto
from .desplegable import DesplegableFiltrable


class TablaEditable(QWidget):

    def __init__(self, columnas, filas, color, padre=None, unicas=(), al_repetir=None):
        super().__init__(padre)
        self.unicas = unicas
        self.al_repetir = al_repetir
        self._avisadas = {}  # marco -> combinación repetida de la que ya se avisó.
        self.columnas = columnas
        self.color = color  # Nombre de color de `theme.COLORES`.
        self.filas = []  # [(marco, {clave: widget})]

        columna = QVBoxLayout(self)
        columna.setContentsMargins(0, 0, 0, 0)
        columna.setSpacing(4)

        encabezado = QHBoxLayout()
        encabezado.setSpacing(8)
        for col in columnas:
            titulo = texto(col["titulo"], "etiquetaCampo")
            titulo.setFixedWidth(col.get("ancho", 120))
            encabezado.addWidget(titulo)
        encabezado.addStretch(1)
        columna.addLayout(encabezado)

        self.cuerpo = QVBoxLayout()
        self.cuerpo.setSpacing(4)
        columna.addLayout(self.cuerpo)
        agregar = boton("+  Agregar fila", lambda: self.agregar(), "primario", color)
        fila_boton = QHBoxLayout()
        fila_boton.addWidget(agregar)
        fila_boton.addStretch(1)
        columna.addSpacing(4)
        columna.addLayout(fila_boton)

        for fila in filas:
            self.agregar(fila)

    # --- Filas --------------------------------------------------------------
    def agregar(self, valores=None):
        valores = valores or {}
        marco = QWidget()
        fila = QHBoxLayout(marco)
        fila.setContentsMargins(0, 0, 0, 0)
        fila.setSpacing(8)
        widgets = {}
        for columna in self.columnas:
            clave, tipo, ancho = columna["clave"], columna["tipo"], columna.get("ancho", 120)
            if tipo == "bool":
                widget = QCheckBox()
                widget.setChecked(bool(valores.get(clave, columna.get("defecto", True))))
                theme.marcar(widget, color=self.color)
            elif tipo == "opcion":
                widget = DesplegableFiltrable(columna["opciones"]())
                widget.setEditText(str(valores.get(clave, columna.get("defecto", ""))))
            else:
                widget = QLineEdit(str(valores.get(clave, columna.get("defecto", ""))))
            widget.setFixedWidth(ancho)
            fila.addWidget(widget)
            widgets[clave] = widget

        registro = (marco, widgets)
        quitar = boton("✕", lambda: self._quitar(registro), "delicado")
        theme.marcar(quitar, compacto=True)
        quitar.setFixedWidth(34)
        quitar.setToolTip("Quitar esta fila")
        fila.addWidget(quitar)
        fila.addStretch(1)
        self.cuerpo.addWidget(marco)
        self.filas.append(registro)
        if self.al_repetir:
            self._vigilar_repetida(registro)

    def _quitar(self, registro):
        registro[0].deleteLater()
        self.filas.remove(registro)
        self._avisadas.pop(registro[0], None)

    def actualizar_opciones(self):
        """Vuelve a leer las opciones de las columnas desplegables (sin cambiar lo escrito)."""
        for _marco, widgets in self.filas:
            for columna in self.columnas:
                if columna["tipo"] == "opcion":
                    widgets[columna["clave"]].poner_opciones(columna["opciones"]())

    # --- Filas repetidas ----------------------------------------------------
    def _vigilar_repetida(self, registro):
        def revisar(*_):
            QTimer.singleShot(0, self, lambda: self._revisar_repetida(registro))

        for clave in self.unicas:
            widget = registro[1][clave]
            campo = widget.lineEdit() if isinstance(widget, QComboBox) else widget
            campo.editingFinished.connect(revisar)
            if campo.completer():  # Elegir de la lista no termina la edición.
                campo.completer().activated.connect(revisar)

    def _revisar_repetida(self, registro):
        """Avisa (una sola vez por combinación) si la fila es igual a otra."""
        if QApplication.mouseButtons():
            # El campo perdió el foco por un clic (p. ej. en ✕): que termine antes de avisar.
            QTimer.singleShot(50, self, lambda: self._revisar_repetida(registro))
            return
        if registro not in self.filas or not self.isVisible() or QApplication.activeModalWidget():
            return
        combinacion = self._combinacion(registro)
        otra = next((n for n, fila in enumerate(self.filas, 1)
                     if fila is not registro and self._combinacion(fila) == combinacion), None)
        if otra is None or not all(combinacion):
            self._avisadas.pop(registro[0], None)
        elif self._avisadas.get(registro[0]) != combinacion:
            self._avisadas[registro[0]] = combinacion
            self.al_repetir([self._texto(registro[1][clave]).strip() for clave in self.unicas], otra)

    def _combinacion(self, registro):
        return tuple(textos.simplificar(self._texto(registro[1][clave])) for clave in self.unicas)

    # --- Lectura ------------------------------------------------------------
    @staticmethod
    def _texto(widget):
        return widget.currentText() if isinstance(widget, QComboBox) else widget.text()

    def escritos(self, clave):
        """Textos no vacíos de una columna, tal como están ahora (sin validar)."""
        textos = [self._texto(widgets[clave]).strip() for _marco, widgets in self.filas]
        return [t for t in textos if t]

    def valores(self):
        """Lista de diccionarios con los valores convertidos. Lanza ValueError si hay errores."""
        resultado = []
        for n, (_marco, widgets) in enumerate(self.filas, 1):
            fila = {}
            for columna in self.columnas:
                clave, tipo, titulo = columna["clave"], columna["tipo"], columna["titulo"]
                if tipo == "bool":
                    fila[clave] = widgets[clave].isChecked()
                    continue
                valor = self._texto(widgets[clave]).strip()
                if not valor and columna.get("opcional"):
                    fila[clave] = None
                    continue
                if not valor:
                    raise ValueError(f"Fila {n}: falta «{titulo}».")
                try:
                    if tipo == "entero":
                        fila[clave] = int(valor)
                    elif tipo == "decimal":
                        fila[clave] = float(valor.replace(",", "."))
                    else:
                        fila[clave] = valor
                except ValueError:
                    raise ValueError(f"Fila {n}: «{titulo}» debe ser un número.") from None
            resultado.append(fila)
        return resultado
