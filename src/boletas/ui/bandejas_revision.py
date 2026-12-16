"""Editor de las bandejas de una boleta (Revisión): contenido, gramos y tiempo de cada una.

Lee y escribe la variable `Bandejas` (JSON, ver `boletas/bandejas.py`), que
también cambian «Desde PrusaSlicer…» y la fase de Impresión. Sin bandejas solo
se ve un botón para dividir la impresión. Cada bandeja se puede llenar con su
G-code («PrusaSlicer…») o a mano.
"""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QLineEdit, QVBoxLayout, QWidget

from .. import bandejas
from . import theme
from .componentes import boton, texto
from .duracion import CampoDuracion
from .enlaces import restringir
from .variables import Variable

PATRON_GRAMOS = r"\d{0,6}([.,]\d{0,2})?"
# (clave, título, ancho mínimo, texto de ayuda, patrón). El tiempo va aparte (`CampoDuracion`).
_CAMPOS = (("contenido", "Contenido", 110, "Qué piezas lleva", None),
           ("gramos", "Gramos", 76, "g", PATRON_GRAMOS))
COLUMNA_TIEMPO, COLUMNA_IMPORTAR, COLUMNA_QUITAR = 3, 4, 5


class EditorBandejas(QWidget):

    editado = Signal()  # Cambio hecho por el operador (no por el programa).

    def __init__(self, var, primera, boton_importar, padre=None):
        """`primera()` devuelve la bandeja con la que se empieza a dividir una boleta normal.

        `boton_importar(indice)` crea el botón que llena esa bandeja desde PrusaSlicer.
        """
        super().__init__(padre)
        self.var = var
        self.primera = primera
        self.boton_importar = boton_importar
        self._tiempos = []      # [Variable "H:MM"] por bandeja
        self._campos = []       # [{clave: QLineEdit}] por bandeja
        self._forma = None      # Con qué se dibujó: si cambia, se vuelve a dibujar.
        self._escribiendo = False

        columna = QVBoxLayout(self)
        columna.setContentsMargins(0, 0, 0, 0)
        columna.setSpacing(6)
        self._zona = QVBoxLayout()
        columna.addLayout(self._zona)
        self._tabla = None
        fila = QHBoxLayout()
        fila.setSpacing(10)
        self.boton_agregar = boton("", self.agregar)
        fila.addWidget(self.boton_agregar)
        self.ayuda = texto("", "ayuda", ajustar=True)
        fila.addWidget(self.ayuda, 1)
        columna.addLayout(fila)

        var.observar(self.refrescar)
        self.refrescar()

    # --- Cambios del operador ---------------------------------------------------
    def agregar(self):
        lista = bandejas.leer(self.var.get()) or [self.primera()]
        self._guardar(lista + [bandejas.nueva()])
        self._campos[-1]["contenido"].setFocus()

    def _quitar(self, indice):
        lista = bandejas.leer(self.var.get())
        self._guardar(lista[:indice] + lista[indice + 1:])

    def _escribir(self, indice, clave, valor):
        lista = bandejas.leer(self.var.get())
        lista[indice][clave] = valor
        # Mientras se teclea no se toca el campo (si no, se perderían los espacios y el cursor).
        self._escribiendo = True
        try:
            self._guardar(lista)
        finally:
            self._escribiendo = False

    def _escribir_tiempo(self, indice, valor):
        # La variable también avisa cuando el programa pone el valor que ya está guardado.
        if bandejas.leer(self.var.get())[indice]["tiempo"] != valor:
            self._escribir(indice, "tiempo", valor)

    def _guardar(self, lista):
        self.var.set(bandejas.a_texto(lista))
        self.editado.emit()

    # --- Dibujo -------------------------------------------------------------------
    def refrescar(self):
        lista = bandejas.leer(self.var.get())
        forma = [bandejas.puede_quitar(lista, i) for i in range(len(lista))]
        if forma != self._forma:
            self._dibujar(lista, forma)
        elif not self._escribiendo:
            for campos, bandeja in zip(self._campos, lista):
                for clave, campo in campos.items():
                    if campo.text() != bandeja[clave]:
                        campo.setText(bandeja[clave])
            for tiempo, bandeja in zip(self._tiempos, lista):
                if tiempo.get() != bandeja["tiempo"]:
                    tiempo.set(bandeja["tiempo"])
        if lista:
            self.boton_agregar.setText("+  Agregar bandeja")
            self.ayuda.setText("Llene cada bandeja con su G-code («PrusaSlicer…») o escriba el peso y el tiempo completos, "
                               "con todas las piezas y copias que trae.")
        else:
            self.boton_agregar.setText("Dividir en bandejas…")
            self.ayuda.setText("Solo si las piezas no caben en una sola impresión.")

    def _dibujar(self, lista, forma):
        self._forma = forma
        if self._tabla is not None:
            self._tabla.hide()
            self._tabla.deleteLater()
            self._tabla = None
        self._campos, self._tiempos = [], []
        if not lista:
            return
        self._tabla = QWidget()
        grid = QGridLayout(self._tabla)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(4)
        grid.setColumnStretch(1, 1)  # El contenido ocupa lo que sobra.
        for columna, (_clave, titulo, _ancho, _ayuda, _patron) in enumerate(_CAMPOS, 1):
            grid.addWidget(texto(titulo, "etiquetaCampo"), 0, columna)
        grid.addWidget(texto("Tiempo de impresión", "etiquetaCampo"), 0, COLUMNA_TIEMPO)
        for indice, bandeja in enumerate(lista):
            grid.addWidget(texto(f"Bandeja {indice + 1}", "etiquetaCampo"), indice + 1, 0)
            campos = {}
            for columna, (clave, _titulo, ancho, ayuda, patron) in enumerate(_CAMPOS, 1):
                campo = QLineEdit(bandeja[clave])
                if clave == "contenido":
                    campo.setMinimumWidth(ancho)
                else:
                    campo.setFixedWidth(ancho)
                campo.setPlaceholderText(ayuda)
                if patron:
                    restringir(campo, patron)
                campo.textEdited.connect(lambda valor, i=indice, c=clave: self._escribir(i, c, valor))
                grid.addWidget(campo, indice + 1, columna)
                campos[clave] = campo
            tiempo = Variable(bandeja["tiempo"])
            grid.addWidget(CampoDuracion(tiempo, espacio=5), indice + 1, COLUMNA_TIEMPO)
            tiempo.observar(lambda i=indice, v=tiempo: self._escribir_tiempo(i, v.get()))
            self._tiempos.append(tiempo)
            grid.addWidget(self.boton_importar(indice), indice + 1, COLUMNA_IMPORTAR)
            self._campos.append(campos)
            quitar = boton("✕", lambda i=indice: self._quitar(i), "delicado")
            theme.marcar(quitar, compacto=True)
            quitar.setFixedWidth(34)
            quitar.setEnabled(forma[indice])
            quitar.setToolTip("Quitar esta bandeja" if forma[indice] else
                              "No se puede quitar: esta bandeja (o una posterior) ya se puso a imprimir")
            grid.addWidget(quitar, indice + 1, COLUMNA_QUITAR)
        self._zona.addWidget(self._tabla)
