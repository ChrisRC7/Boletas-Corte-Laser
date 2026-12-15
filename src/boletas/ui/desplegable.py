"""Listas desplegables de la aplicación. Usar siempre estas en lugar de `QComboBox`.

- `Desplegable`: lista normal que **no cambia con la rueda del ratón** (la rueda
  sigue desplazando la ventana, así no se cambia un dato sin querer).
- `DesplegableFiltrable`: además se puede escribir. Lo escrito filtra la lista
  (sin distinguir mayúsculas ni tildes) y se acepta aunque no esté en ella.
"""

from PySide6.QtCore import QEvent, QStringListModel, Qt, QTimer
from PySide6.QtWidgets import QComboBox, QCompleter

from .. import textos

OPCIONES_VISIBLES = 12
ANCHO_MAXIMO_LISTA = 520


class Desplegable(QComboBox):
    """QComboBox que ignora la rueda del ratón."""

    def __init__(self):
        super().__init__()
        self.setFocusPolicy(Qt.StrongFocus)  # Por defecto, la rueda también le da el foco.

    def wheelEvent(self, evento):
        evento.ignore()  # Llega a la ventana, que se desplaza.


class DesplegableFiltrable(Desplegable):
    """Campo de texto con una lista de opciones que se filtra al escribir.

    Las opciones se ponen con `poner_opciones` (no con `addItems`): la lista
    que se ve es la del autocompletado, que deja seguir escribiendo.
    """

    def __init__(self, opciones=()):
        super().__init__()
        self.setEditable(True)
        self.setInsertPolicy(QComboBox.NoInsert)
        self._opciones = []
        self._editado = False       # El operador escribió algo desde la última revisión.
        self._recien_enfocado = False
        self._modelo = QStringListModel(self)
        completador = QCompleter(self._modelo, self)
        # El filtro es propio (`textos.filtrar`): QCompleter no ignora las tildes.
        completador.setCompletionMode(QCompleter.UnfilteredPopupCompletion)
        completador.setMaxVisibleItems(OPCIONES_VISIBLES)
        completador.popup().setObjectName("listaDesplegable")
        # En el campo y no en el QComboBox, que buscaría lo elegido en su propia lista (vacía).
        self.lineEdit().setCompleter(completador)
        self.lineEdit().textEdited.connect(self._al_escribir)
        self.lineEdit().editingFinished.connect(self._al_terminar)
        self.lineEdit().installEventFilter(self)
        self.poner_opciones(opciones)

    # --- Opciones -------------------------------------------------------------
    def poner_opciones(self, opciones):
        """Cambia la lista sin tocar lo que ya está escrito."""
        self._opciones = [str(o) for o in opciones]
        self._modelo.setStringList(self._opciones)
        lista = self.lineEdit().completer().popup()
        ancho = max((lista.fontMetrics().horizontalAdvance(o) for o in self._opciones), default=0)
        lista.setMinimumWidth(min(ancho + 48, ANCHO_MAXIMO_LISTA))

    def showPopup(self):
        """Muestra todas las opciones, aunque ya haya algo escrito."""
        if not self.isEnabled() or self.lineEdit().isReadOnly() or not self._opciones:
            return
        self._modelo.setStringList(self._opciones)
        self.setFocus()
        if self._recien_enfocado:
            self.lineEdit().selectAll()  # Escribir reemplaza lo que había.
        self._recien_enfocado = False
        self.lineEdit().completer().complete()

    # --- Eventos --------------------------------------------------------------
    def _al_escribir(self, escrito):
        self._editado = True
        self._modelo.setStringList(textos.filtrar(self._opciones, escrito))

    def _al_terminar(self):
        """'white' pasa a 'White': si es una opción, queda escrita igual que en la lista."""
        if self._editado:
            self._editado = False
            igual = textos.opcion_igual(self._opciones, self.currentText())
            if igual and igual != self.currentText():
                self.setEditText(igual)

    def keyPressEvent(self, evento):
        if evento.key() in (Qt.Key_Down, Qt.Key_Up, Qt.Key_F4):
            self.showPopup()
        else:
            super().keyPressEvent(evento)

    def focusInEvent(self, evento):
        # El foco del campo de texto lo recibe el QComboBox (es su `focusProxy`).
        self._recien_enfocado = evento.reason() == Qt.MouseFocusReason
        super().focusInEvent(evento)

    def eventFilter(self, objeto, evento):
        """Un clic en el texto abre la lista; el primero también lo selecciona."""
        if (objeto is self.lineEdit() and evento.type() == QEvent.MouseButtonRelease
                and evento.button() == Qt.LeftButton):
            QTimer.singleShot(0, self, self.showPopup)
        return super().eventFilter(objeto, evento)
