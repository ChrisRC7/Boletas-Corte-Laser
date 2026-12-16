"""Piezas comunes de las ventanas: ventana secundaria, encabezado, barra de botones, botones y textos.

Así todas las ventanas se ven y se ordenan igual:
- encabezado de color con el título de la ventana;
- barra de botones abajo: acciones de apoyo a la izquierda y, a la derecha,
  Cerrar/Cancelar seguido de la acción principal (siempre en la esquina);
- un tamaño inicial que nunca es mayor que la pantalla (laptops de 768 px).
"""

from PySide6.QtCore import QEvent, Qt, QTimer
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from . import theme

# Espacio que se deja libre para la barra de tareas de Windows y el título de la ventana.
MARGEN_ANCHO = 40
MARGEN_ALTO = 60


def ajustar_a_pantalla(ventana, ancho, alto, min_ancho, min_alto, referencia=None):
    """Da a `ventana` el tamaño pedido, recortado para que quepa en la pantalla, y la centra.

    Se usa la pantalla de `referencia` (p. ej. la ventana principal) si se da.
    """
    pantalla = (referencia or ventana).screen() or QGuiApplication.primaryScreen()
    zona = pantalla.availableGeometry()
    ancho = min(ancho, zona.width() - MARGEN_ANCHO)
    alto = min(alto, zona.height() - MARGEN_ALTO)
    ventana.resize(ancho, alto)
    ventana.setMinimumSize(min(min_ancho, ancho), min(min_alto, alto))
    ventana.move(zona.x() + (zona.width() - ancho) // 2, zona.y() + (zona.height() - alto) // 2)


class Ventana(QWidget):
    """Ventana secundaria (no modal) que se libera al cerrarse.

    Es independiente de la principal (tiene su botón en la barra de tareas y
    puede quedar detrás de ella), así se pueden tener varias abiertas a la vez
    (p. ej. dos boletas) y cambiar entre ellas. `Ventana.abiertas` las guarda
    mientras existen; `cerrar_todas()` se usa al cerrar la principal. El
    contenido va en `self.layout_principal` (vertical, sin márgenes).

    Con `siempre_maximizada = True` (atributo de la subclase) ocupa toda la
    pantalla menos la barra de tareas y no se puede reducir, solo minimizar.
    Conserva el botón de restaurar (que no la reduce): sin él, Windows maximiza
    la ventana tapando también la barra de tareas.
    """

    abiertas = set()
    siempre_maximizada = False

    def __init__(self, padre, titulo, ancho, alto, min_ancho, min_alto):
        super().__init__(None, Qt.Window)
        self.setAttribute(Qt.WA_DeleteOnClose)
        Ventana.abiertas.add(self)
        self.destroyed.connect(lambda _obj=None, v=self: Ventana.abiertas.discard(v))
        self.setWindowTitle(titulo)
        self.layout_principal = QVBoxLayout(self)
        self.layout_principal.setContentsMargins(0, 0, 0, 0)
        self.layout_principal.setSpacing(0)
        # Se abre en la misma pantalla que `padre` (la ventana principal).
        ajustar_a_pantalla(self, ancho, alto, min_ancho, min_alto, referencia=padre)

    def mostrar(self):
        """Muestra la ventana al frente (en Windows, una ventana nueva puede quedar detrás)."""
        if self.siempre_maximizada:
            self.showMaximized()
        else:
            self.show()
        self.raise_()
        self.activateWindow()

    def changeEvent(self, evento):
        super().changeEvent(evento)
        if self.siempre_maximizada and evento.type() == QEvent.WindowStateChange:
            QTimer.singleShot(0, self, self._volver_a_maximizar)

    def _volver_a_maximizar(self):
        """Si se restauró (con su botón, arrastrando el título...), vuelve a ocupar la pantalla."""
        if self.isVisible() and not self.isMaximized() and not self.isMinimized():
            self.showMaximized()

    @classmethod
    def cerrar_todas(cls):
        """Cierra las ventanas abiertas. False si alguna no se cerró (p. ej. cambios sin guardar)."""
        for ventana in list(cls.abiertas):
            if ventana.isVisible() and not ventana.close():
                ventana.raise_()
                ventana.activateWindow()
                return False
        return True


# --- Zonas --------------------------------------------------------------------------
def encabezado(titulo, color):
    """Franja de color con el título. Devuelve (marco, layout) para añadir datos a la derecha."""
    marco = QFrame()
    marco.setObjectName("encabezadoVentana")
    theme.marcar(marco, color=color)
    layout = QHBoxLayout(marco)
    layout.setContentsMargins(18, 10, 18, 10)
    etiqueta = QLabel(titulo)
    etiqueta.setObjectName("tituloVentana")
    layout.addWidget(etiqueta)
    layout.addStretch(1)
    return marco, layout


def barra_botones():
    """Barra blanca al pie de la ventana. Devuelve (marco, layout horizontal)."""
    marco = QFrame()
    marco.setObjectName("barra")
    layout = QHBoxLayout(marco)
    layout.setContentsMargins(14, 10, 14, 10)
    layout.setSpacing(8)
    return marco, layout


def tarjeta(margen=10):
    """Marco blanco con bordes redondeados. Devuelve (marco, layout vertical)."""
    marco = QFrame()
    theme.marcar(marco, tarjeta=True)
    layout = QVBoxLayout(marco)
    layout.setContentsMargins(margen, margen, margen, margen)
    layout.setSpacing(6)
    return marco, layout


def separador_vertical():
    linea = QFrame()
    linea.setObjectName("separadorVertical")
    linea.setFixedWidth(1)
    return linea


# --- Botones y textos ----------------------------------------------------------------
def boton(texto, al_pulsar=None, variante="secundario", color="tinta", ancho=None, padre=None):
    """Botón con el estilo de la aplicación.

    `variante`: "primario" (relleno de `color`, la acción principal de una
    zona), "secundario" (blanco con borde) o "delicado" (rojo sin relleno, para
    acciones que deshacen trabajo). `color` es un nombre de `theme.COLORES`.
    """
    b = QPushButton(texto, padre)
    b.setCursor(Qt.PointingHandCursor)
    theme.marcar(b, variante=variante, color=color)
    if ancho:
        b.setMinimumWidth(ancho)
    if al_pulsar:
        b.clicked.connect(lambda _marcado=False: al_pulsar())
    return b


def texto(contenido, nombre=None, ajustar=False, padre=None):
    """Etiqueta; `nombre` elige su estilo en la hoja (p. ej. "ayuda", "nota", "alerta")."""
    etiqueta = QLabel(contenido, padre)
    if nombre:
        etiqueta.setObjectName(nombre)
    if ajustar:
        etiqueta.setWordWrap(True)
    return etiqueta
