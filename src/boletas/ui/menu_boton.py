"""Menús desplegables: un botón «Texto ▾» que agrupa varias acciones y menús contextuales.

Sirve para que la pantalla muestre pocas acciones a la vista y deje las de uso
ocasional (Configuración, reportes, ventanas de consulta...) dentro de un solo
botón. Las opciones se dan como una lista de `(texto, comando)`; `None` pone una
línea separadora entre grupos.
"""

import tkinter as tk

import customtkinter as ctk

from . import theme


def crear_menu(parent, opciones):
    """`tk.Menu` emergente con las `opciones` [(texto, comando) | None]."""
    menu = tk.Menu(parent, tearoff=0, font=(theme.FONT_FAMILY, 11), bg=theme.PAPER, fg=theme.TEXT,
                   activebackground=theme.INK, activeforeground="white", relief="flat", borderwidth=1)
    for opcion in opciones:
        if opcion is None:
            menu.add_separator()
        else:
            texto, comando = opcion
            menu.add_command(label=texto, command=comando)
    return menu


def mostrar_menu(menu, x, y):
    """Abre `menu` en la posición de pantalla (x, y)."""
    try:
        menu.tk_popup(x, y)
    finally:
        menu.grab_release()


class MenuBoton(ctk.CTkButton):
    """Botón que, al pulsarlo, despliega un menú con varias acciones justo debajo."""

    def __init__(self, parent, text, opciones, **kwargs):
        super().__init__(parent, text=f"{text}   ▾", command=self.desplegar, **kwargs)
        self.menu = crear_menu(self, opciones)

    def desplegar(self):
        mostrar_menu(self.menu, self.winfo_rootx(), self.winfo_rooty() + self.winfo_height())
