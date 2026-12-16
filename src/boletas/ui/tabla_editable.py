"""Tabla editable genérica (filas de campos con botones para agregar y quitar).

La usa la ventana de Configuración para editar listas de registros como los
usos, las impresoras o los colores de un material. Cada columna se describe con
un diccionario:

    {"clave": "numero", "titulo": "Número", "tipo": "entero", "ancho": 80}

Tipos: "texto", "entero", "decimal", "bool" (casilla) y "opcion" (lista
desplegable editable; `opciones` es una función que devuelve los valores, así
se pueden refrescar con `actualizar_opciones()`). Con `"opcional": True` la celda
se puede dejar vacía (valor None).
"""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QCheckBox, QComboBox, QHBoxLayout, QLineEdit, QVBoxLayout, QWidget

from . import theme
from .componentes import boton, texto


class TablaEditable(QWidget):

    cambio = Signal()  # Se agregó o quitó una fila, o cambió una casilla.

    def __init__(self, columnas, filas, color, padre=None, con_agregar=True):
        """`con_agregar=False` omite el botón «Agregar fila» (si quien la usa tiene el suyo)."""
        super().__init__(padre)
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
        if con_agregar:
            fila_boton = QHBoxLayout()
            fila_boton.addWidget(boton("+  Agregar fila", lambda: self.agregar(), "primario", color))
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
                widget.toggled.connect(lambda _marcada: self.cambio.emit())
                theme.marcar(widget, color=self.color)
            elif tipo == "opcion":
                widget = QComboBox()
                widget.setEditable(True)
                widget.setInsertPolicy(QComboBox.NoInsert)
                widget.addItems([str(o) for o in columna["opciones"]()])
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
        self.cambio.emit()

    def _quitar(self, registro):
        registro[0].deleteLater()
        self.filas.remove(registro)
        self.cambio.emit()

    def actualizar_opciones(self):
        """Vuelve a leer las opciones de las columnas desplegables (sin cambiar lo escrito)."""
        for _marco, widgets in self.filas:
            for columna in self.columnas:
                if columna["tipo"] == "opcion":
                    combo = widgets[columna["clave"]]
                    actual = combo.currentText()
                    combo.clear()
                    combo.addItems([str(o) for o in columna["opciones"]()])
                    combo.setEditText(actual)

    # --- Lectura ------------------------------------------------------------
    @staticmethod
    def _texto(widget):
        return widget.currentText() if isinstance(widget, QComboBox) else widget.text()

    def escritos(self, clave):
        """Textos no vacíos de una columna, tal como están ahora (sin validar)."""
        textos = [self._texto(widgets[clave]).strip() for _marco, widgets in self.filas]
        return [t for t in textos if t]

    def desmarcados(self, clave):
        """Cuántas filas tienen sin marcar la casilla `clave`."""
        return sum(not widgets[clave].isChecked() for _marco, widgets in self.filas)

    def filas_escritas(self):
        """Filas tal como están ahora, sin validar ni convertir."""
        return [{clave: w.isChecked() if isinstance(w, QCheckBox) else self._texto(w).strip()
                 for clave, w in widgets.items()} for _marco, widgets in self.filas]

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
