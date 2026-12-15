"""Menús desplegables: un botón «Texto ▾» que agrupa varias acciones y menús contextuales.

Sirve para que la pantalla muestre pocas acciones a la vista y deje las de uso
ocasional (Configuración, reportes, ventanas de consulta...) dentro de un solo
botón. Las opciones se dan como una lista de `(texto, comando)`; `None` pone una
línea separadora entre grupos.
"""

from PySide6.QtWidgets import QMenu, QPushButton


def crear_menu(padre, opciones):
    """`QMenu` con las `opciones` [(texto, comando) | None]."""
    menu = QMenu(padre)
    for opcion in opciones:
        if opcion is None:
            menu.addSeparator()
        else:
            texto, comando = opcion
            menu.addAction(texto).triggered.connect(lambda _marcado=False, c=comando: c())
    return menu


class MenuBoton(QPushButton):
    """Botón que, al pulsarlo, despliega un menú con varias acciones justo debajo."""

    def __init__(self, texto, opciones, padre=None):
        super().__init__(f"{texto}   ▾", padre)
        self.setMenu(crear_menu(self, opciones))
