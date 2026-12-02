"""Enlaces entre widgets de Qt y `Variable` (en ambos sentidos), y ayudas de teclado/foco.

- `enlazar_texto`, `enlazar_texto_largo`, `enlazar_casilla`, `enlazar_combo`:
  lo que se escribe en el widget pasa a la variable y lo que se pone en la
  variable aparece en el widget. Solo se toca el widget si el valor es otro
  (así no se mueve el cursor mientras se escribe).
- `GrupoOpciones`: botones de opción (como las casillas de la boleta) ligados
  a una variable; `al_elegir` se llama solo cuando el operador hace clic.
- `restringir`: solo deja escribir textos que cumplan un patrón.
- `al_perder_foco`: llama a una función cada vez que el campo pierde el foco.
"""

import re

from PySide6.QtCore import QEvent, QObject
from PySide6.QtGui import QValidator
from PySide6.QtWidgets import QButtonGroup, QRadioButton


# --- Texto ---------------------------------------------------------------------------
def enlazar_texto(campo, var):
    """QLineEdit <-> Variable."""
    campo.setText(var.get())

    def desde_variable():
        if campo.text() != var.get():
            validador = campo.validator()
            if isinstance(validador, ValidadorPatron):
                validador.aceptar_siguiente(var.get())
            campo.setText(var.get())

    def desde_campo(texto):
        if texto != var.get():
            var.set(texto)

    var.observar(desde_variable)
    campo.textChanged.connect(desde_campo)
    return campo


def enlazar_texto_largo(cuadro, var):
    """QPlainTextEdit <-> Variable."""
    cuadro.setPlainText(var.get())

    def desde_variable():
        if cuadro.toPlainText() != var.get():
            cuadro.setPlainText(var.get())

    def desde_cuadro():
        texto = cuadro.toPlainText()
        if texto != var.get():
            var.set(texto)

    var.observar(desde_variable)
    cuadro.textChanged.connect(desde_cuadro)
    return cuadro


def enlazar_combo(combo, var):
    """QComboBox editable <-> Variable (el texto escrito o elegido)."""
    combo.setEditText(var.get())

    def desde_variable():
        if combo.currentText() != var.get():
            combo.setEditText(var.get())

    def desde_combo(texto):
        if texto != var.get():
            var.set(texto)

    var.observar(desde_variable)
    combo.editTextChanged.connect(desde_combo)
    return combo


class _FiltroClicCombo(QObject):
    def __init__(self, combo):
        super().__init__(combo)
        self._combo = combo

    def eventFilter(self, _objeto, evento):
        if (evento.type() == QEvent.MouseButtonPress and self._combo.isEnabled()
                and self._combo.lineEdit().isReadOnly()):
            self._combo.showPopup()
            return True
        return False


def abrir_lista_al_pulsar(combo):
    """En un combo editable con el texto de solo lectura, un clic en el texto abre la lista.

    Así se puede mostrar un valor guardado que ya no está en la lista (p. ej.
    un color agotado) sin dejar escribir otro.
    """
    combo.lineEdit().installEventFilter(_FiltroClicCombo(combo))
    return combo


# --- Casillas y opciones ----------------------------------------------------------
def enlazar_casilla(casilla, var):
    """QCheckBox <-> VariableBool."""
    casilla.setChecked(bool(var.get()))

    def desde_variable():
        if casilla.isChecked() != bool(var.get()):
            casilla.setChecked(bool(var.get()))

    def desde_casilla(marcada):
        if marcada != var.get():
            var.set(marcada)

    var.observar(desde_variable)
    casilla.toggled.connect(desde_casilla)
    return casilla


class GrupoOpciones:
    """Botones de opción ligados a `var`: el marcado es el que tiene el valor de la variable.

    Si la variable tiene un valor que no es ninguna opción (o está vacía), no
    se marca ninguno. `al_elegir()` se llama solo con un clic del operador.
    """

    def __init__(self, var, al_elegir=None):
        self.var = var
        self.al_elegir = al_elegir
        self.botones = {}  # valor -> QRadioButton
        self._grupo = QButtonGroup()
        var.observar(self._desde_variable)

    def agregar(self, valor, texto, padre=None):
        boton = QRadioButton(texto, padre)
        self._grupo.addButton(boton)
        self.botones[str(valor)] = boton
        boton.setChecked(self.var.get() == str(valor))
        boton.clicked.connect(lambda _marcado=False, v=str(valor): self._elegido(v))
        return boton

    def _elegido(self, valor):
        if self.var.get() != valor:
            self.var.set(valor)
        if self.al_elegir:
            self.al_elegir()

    def _desde_variable(self):
        valor = self.var.get()
        if valor in self.botones:
            if not self.botones[valor].isChecked():
                self.botones[valor].setChecked(True)
            return
        # Ninguna opción: hay que desmarcar todas (un grupo exclusivo no lo permite).
        self._grupo.setExclusive(False)
        for boton in self.botones.values():
            boton.setChecked(False)
        self._grupo.setExclusive(True)


# --- Restricción de lo que se escribe -----------------------------------------
class ValidadorPatron(QValidator):
    """Acepta lo que cumple `patron` (completo). Borrar siempre se permite.

    Solo afecta a lo que se teclea o se pega: un valor puesto por el programa
    (cargado de la base de datos, del AD...) se acepta siempre. Borrar se
    permite aunque el resultado no cumpla el patrón, para poder corregir un
    valor viejo; reemplazar una selección por texto que no cumple, no.
    """

    def __init__(self, patron, campo):
        super().__init__(campo)
        self._patron = re.compile(patron)
        self._anterior = campo.text()
        self._programado = None
        campo.textChanged.connect(self._recordar)

    def _recordar(self, texto):
        self._anterior = texto

    def aceptar_siguiente(self, texto):
        """El programa va a poner `texto` en el campo: se acepta aunque no cumpla el patrón."""
        self._programado = texto

    @staticmethod
    def _insertado(anterior, nuevo):
        """Lo que se agregó al pasar de `anterior` a `nuevo` (vacío si solo se borró)."""
        inicio = 0
        limite = min(len(anterior), len(nuevo))
        while inicio < limite and anterior[inicio] == nuevo[inicio]:
            inicio += 1
        fin = 0
        while fin < limite - inicio and anterior[-1 - fin] == nuevo[-1 - fin]:
            fin += 1
        return nuevo[inicio:len(nuevo) - fin]

    def validate(self, texto, posicion):
        if self._patron.fullmatch(texto):
            return QValidator.Acceptable, texto, posicion
        if texto == self._programado or not self._insertado(self._anterior, texto):
            # Valor puesto por el programa, o solo se borró: se permite (a medio corregir).
            return QValidator.Intermediate, texto, posicion
        return QValidator.Invalid, texto, posicion


def restringir(campo, patron):
    """Solo deja escribir o pegar en `campo` (QLineEdit) textos que cumplan `patron`."""
    campo.setValidator(ValidadorPatron(patron, campo))
    return campo


# --- Foco ------------------------------------------------------------------------------
class _FiltroFoco(QObject):
    def __init__(self, widget, funcion):
        super().__init__(widget)
        self._funcion = funcion

    def eventFilter(self, _objeto, evento):
        if evento.type() == QEvent.FocusOut:
            self._funcion()
        return False


def al_perder_foco(widget, funcion):
    """Llama a `funcion()` cada vez que `widget` pierde el foco (aunque el texto no cambie)."""
    widget.installEventFilter(_FiltroFoco(widget, funcion))
    return widget
