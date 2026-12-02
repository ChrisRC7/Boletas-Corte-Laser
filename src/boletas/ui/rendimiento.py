"""Ajustes de rendimiento sobre CustomTkinter (sin lógica de la aplicación).

Cada widget de CustomTkinter es un canvas que se redibuja entero cuando cambia
de tamaño o se repinta (1-3 ms cada uno en Windows), así que abrir o
redimensionar una ventana con cientos de widgets (el formulario de una boleta)
es caro. Aquí se reduce ese costo, sin cambiar el aspecto:

1. Esquinas redondeadas con polígonos en vez de con la fuente especial de
   CustomTkinter: con los radios pequeños de la aplicación se ven igual, y
   crear o repintar cada widget es casi el doble de rápido.

2. `CTkScrollbar._draw` termina con `self._canvas.update_idletasks()`. Cada
   vez que una tabla o un `CTkScrollableFrame` avisaba de su posición
   (`yscrollcommand` -> `CTkScrollbar.set`) se obligaba a Tk a recalcular y
   redibujar en ese instante TODA la aplicación, a veces en cascada. Ahora la
   barra se dibuja en el ciclo normal de Tk, junto con el resto.

3. `CTkScrollableFrame` reacomodaba todo su contenido en cada píxel del
   arrastre al redimensionar. Ahora, mientras la ventana se abre, se ajusta al
   momento; después, el contenido se reacomoda una sola vez cuando el tamaño
   deja de cambiar (`ESPERA_REACOMODO_MS`).

Además, `construir_oculta(ventana)` evita que una ventana se vea "armándose a
pedazos": la mantiene invisible mientras se crean y acomodan sus widgets.

`acelerar_customtkinter()` se llama una sola vez, antes de crear cualquier
widget (lo hace `theme.setup()`).
"""

import time
from contextlib import contextmanager

import customtkinter as ctk

# Tiempo sin cambios de tamaño tras el cual se reacomoda el contenido de un marco con desplazamiento.
ESPERA_REACOMODO_MS = 120
# Durante este tiempo desde que un marco con desplazamiento se ve por primera
# vez, su contenido se ajusta al momento (es la apertura de la ventana, no un arrastre).
APERTURA_S = 0.6


def acelerar_customtkinter():
    """Aplica los ajustes a CustomTkinter (idempotente). Debe llamarse antes del primer widget."""
    ctk.DrawEngine.preferred_drawing_method = "polygon_shapes"
    _barra_sin_recalculo_forzado()
    _marco_con_reacomodo_diferido()


# --- Barras de desplazamiento ---------------------------------------------------
def _sin_recalculo_forzado():
    """Sustituto de `update_idletasks` en el canvas de las barras: no hace nada."""


def _barra_sin_recalculo_forzado():
    clase = ctk.CTkScrollbar
    if getattr(clase, "_acelerada_laimi", False):
        return
    dibujar_original = clase._draw

    def _draw(self, no_color_updates=False):
        # Un atributo de la instancia tapa el método del canvas: solo afecta a
        # este canvas, no a `update_idletasks` de las ventanas.
        self._canvas.update_idletasks = _sin_recalculo_forzado
        dibujar_original(self, no_color_updates)

    clase._draw = _draw
    clase._acelerada_laimi = True


# --- Marcos con desplazamiento ----------------------------------------------------
def _marco_con_reacomodo_diferido():
    clase = ctk.CTkScrollableFrame
    if getattr(clase, "_acelerado_laimi", False):
        return
    ajustar_original = clase._fit_frame_dimensions_to_canvas

    def _fit_frame_dimensions_to_canvas(self, event):
        pendiente = getattr(self, "_ajuste_pendiente_laimi", None)
        if pendiente is not None:
            self._root().after_cancel(pendiente)
            self._ajuste_pendiente_laimi = None
        if _abriendose(self):
            ajustar_original(self, event)
            return

        def aplicar():
            self._ajuste_pendiente_laimi = None
            if self.winfo_exists():
                ajustar_original(self, event)

        # Se programa en la ventana raíz: si este marco se destruye antes,
        # `aplicar` no queda apuntando a un comando de Tk ya borrado.
        self._ajuste_pendiente_laimi = self._root().after(ESPERA_REACOMODO_MS, aplicar)

    # El bind se hace en __init__ con `self._fit_frame_dimensions_to_canvas`,
    # así que cambiarlo en la clase basta para los marcos que se creen después.
    clase._fit_frame_dimensions_to_canvas = _fit_frame_dimensions_to_canvas
    clase._acelerado_laimi = True


def _abriendose(marco):
    """True si el marco todavía no se ve o se empezó a ver hace menos de `APERTURA_S`."""
    if not marco.winfo_viewable():
        return True
    visible_desde = getattr(marco, "_visible_desde_laimi", None)
    if visible_desde is None:
        marco._visible_desde_laimi = visible_desde = time.monotonic()
    return time.monotonic() - visible_desde < APERTURA_S


# --- Ventanas que aparecen ya armadas ----------------------------------------------
@contextmanager
def construir_oculta(ventana, antes_de_mostrar=None):
    """Mantiene `ventana` invisible mientras se construye y la muestra ya acomodada.

    Se usa transparencia (alpha 0) con la ventana mostrada, no `withdraw()`:
    una ventana oculta no reparte su tamaño entre los widgets, y al aparecer se
    vería cómo se ensanchan. Así Tk calcula los tamaños y CustomTkinter dibuja
    todo antes de que se vea. `antes_de_mostrar()` (opcional) se llama ya con
    los tamaños calculados, p. ej. para desplazarse a una sección.
    """
    _alpha(ventana, 0.0)
    try:
        yield
    finally:
        if ventana.winfo_exists():
            ventana.deiconify()
            # `update()` y no `update_idletasks()`: en Windows el tamaño real de
            # la ventana llega como evento del sistema al mostrarla.
            ventana.update()
            if antes_de_mostrar is not None:
                antes_de_mostrar()
            _alpha(ventana, 1.0)


def _alpha(ventana, valor):
    try:
        ventana.attributes("-alpha", valor)
    except Exception:  # Algunos gestores de ventanas no admiten transparencia: se muestra igual.
        pass
