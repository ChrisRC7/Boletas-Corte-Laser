"""Hoja de firmas: qué boletas van en cada página (sin UI).

La hoja se imprime para que los usuarios firmen a mano la autorización y el
recibido de cada boleta. Aquí solo se decide el rango y su reparto en páginas;
el PDF lo dibuja `ui/hoja_firmas_pdf.py`. Los números no tienen que existir
todavía: lo normal es imprimir la hoja antes de que lleguen las boletas.
"""

from . import config

# Tope para que un número mal escrito (p. ej. 1 a 100000) no genere miles de páginas.
MAXIMO_BOLETAS = 2000

# Títulos de las tres columnas. «(correo)»: la autorización también puede darse por correo.
COLUMNAS = ("N.º de boleta", "Firma de autorización (correo)", "Firma de recibido")


def revisar_rango(desde, hasta):
    """(desde, hasta) como enteros. Lanza `ValueError` con un mensaje legible si no sirven."""
    try:
        desde, hasta = int(str(desde).strip()), int(str(hasta).strip())
    except ValueError:
        raise ValueError("Escriba el número de la primera y de la última boleta.") from None
    if desde < 1:
        raise ValueError("La primera boleta debe ser la 1 o una posterior.")
    if hasta < desde:
        raise ValueError("La última boleta no puede ser menor que la primera.")
    if hasta - desde + 1 > MAXIMO_BOLETAS:
        raise ValueError(f"Son demasiadas boletas para un solo PDF (máximo {MAXIMO_BOLETAS}).")
    return desde, hasta


def paginas(desde, hasta):
    """Números de boleta de cada página: [[1..50], [51..100], ...] (la última puede ir incompleta)."""
    por_pagina = config.BOLETAS_POR_HOJA_FIRMAS
    return [list(range(inicio, min(inicio + por_pagina, hasta + 1)))
            for inicio in range(desde, hasta + 1, por_pagina)]


def rango_sugerido(siguiente):
    """Página completa a la que pertenece la próxima boleta: 1 -> (1, 50); 63 -> (51, 100)."""
    por_pagina = config.BOLETAS_POR_HOJA_FIRMAS
    inicio = (max(1, siguiente) - 1) // por_pagina * por_pagina + 1
    return inicio, inicio + por_pagina - 1
