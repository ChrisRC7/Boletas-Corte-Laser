"""Piezas comunes de las ventanas: encabezado, barra de botones, aviso de lista vacía y tamaño inicial.

Así todas las ventanas se ven y se ordenan igual:
- encabezado de color con el título de la ventana;
- barra de botones abajo: acciones de apoyo a la izquierda y, a la derecha,
  Cerrar/Cancelar seguido de la acción principal (siempre en la esquina);
- un mensaje dentro de la tabla cuando no hay nada que mostrar;
- un tamaño inicial que nunca es mayor que la pantalla (laptops de 768 px).
"""

import customtkinter as ctk

from . import theme

# Espacio que se deja libre para la barra de tareas de Windows y el título de la ventana.
MARGEN_ANCHO = 40
MARGEN_ALTO = 90


def ajustar_a_pantalla(ventana, ancho, alto, min_ancho, min_alto):
    """Da a `ventana` el tamaño pedido, recortado para que quepa en la pantalla.

    CustomTkinter escala la geometría con el zoom de Windows; la pantalla se
    mide en píxeles reales, así que se convierte a las mismas unidades.
    """
    escala = ctk.ScalingTracker.get_window_scaling(ventana) or 1
    disponible_ancho = int(ventana.winfo_screenwidth() / escala) - MARGEN_ANCHO
    disponible_alto = int(ventana.winfo_screenheight() / escala) - MARGEN_ALTO
    ancho, alto = min(ancho, disponible_ancho), min(alto, disponible_alto)
    ventana.geometry(f"{ancho}x{alto}")
    ventana.minsize(min(min_ancho, ancho), min(min_alto, alto))


def encabezado(ventana, titulo, color):
    """Franja de color con el título; devuelve el marco para añadir más datos a la derecha."""
    marco = ctk.CTkFrame(ventana, fg_color=color, corner_radius=0)
    marco.pack(fill="x")
    ctk.CTkLabel(marco, text=titulo, font=theme.font(16, "bold"),
                 text_color="white").pack(side="left", padx=16, pady=8)
    return marco


def barra_botones(ventana):
    """Barra blanca al pie de la ventana para los botones (se empaca antes que el contenido)."""
    barra = ctk.CTkFrame(ventana, fg_color=theme.PAPER, corner_radius=0)
    barra.pack(side="bottom", fill="x")
    return barra


def barras_desplazamiento(marco, tabla):
    """Barras vertical y horizontal para una tabla (`ttk.Treeview`) dentro de `marco`.

    La horizontal solo aparece cuando las columnas no caben (p. ej. en una
    laptop) y deja ver las de la derecha. Se empacan antes que la tabla, que
    luego se empaca con `expand=True`.
    """
    vertical = ctk.CTkScrollbar(marco, command=tabla.yview)
    horizontal = ctk.CTkScrollbar(marco, orientation="horizontal", command=tabla.xview)

    def desplazamiento_horizontal(inicio, fin):
        horizontal.set(inicio, fin)
        cabe = float(inicio) <= 0 and float(fin) >= 1
        if cabe and horizontal.winfo_manager():
            horizontal.pack_forget()
        elif not cabe and not horizontal.winfo_manager():
            # Antes que la tabla en el orden de empaque, para que quede debajo y no la tape.
            antes = {"before": tabla} if tabla.winfo_manager() else {}
            horizontal.pack(side="bottom", fill="x", padx=(6, 0), pady=(0, 4), **antes)

    tabla.configure(yscrollcommand=vertical.set, xscrollcommand=desplazamiento_horizontal)
    vertical.pack(side="right", fill="y", pady=6)


class AvisoVacio:
    """Mensaje centrado sobre una tabla vacía que explica por qué no hay filas y qué hacer."""

    def __init__(self, contenedor):
        self.label = ctk.CTkLabel(contenedor, text="", font=theme.font(13), text_color=theme.HINT,
                                  fg_color=theme.PAPER, justify="center")

    def actualizar(self, vacia, texto=""):
        """Muestra `texto` si la tabla está `vacia`; si no, oculta el aviso."""
        if vacia:
            self.label.configure(text=texto)
            self.label.place(relx=0.5, rely=0.45, anchor="center")
        else:
            self.label.place_forget()
