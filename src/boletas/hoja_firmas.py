"""Hoja de firmas: qué boletas van en cada página (sin UI).

La hoja se imprime para que los usuarios firmen a mano la autorización y el
recibido de cada boleta. Aquí solo se decide qué números lleva cada página (siempre
`config.BOLETAS_POR_HOJA_FIRMAS`, nunca una a medias); el PDF lo dibuja
`ui/hoja_firmas_pdf.py`. Los números no tienen que existir
todavía: lo normal es imprimir la hoja antes de que lleguen las boletas.
"""

from . import config

# Páginas que se pueden pedir en un solo PDF.
MAXIMO_HOJAS = 20

# Títulos de las tres columnas. «(correo)»: la autorización también puede darse por correo.
COLUMNAS = ("Boleta", "Firma de autorización (correo)", "Firma de recibido")


def revisar_inicio(desde):
    """La primera boleta como entero. Lanza `ValueError` con un mensaje legible si no sirve."""
    try:
        desde = int(str(desde).strip())
    except ValueError:
        raise ValueError("Escriba el número de la primera boleta.") from None
    if desde < 1:
        raise ValueError("La primera boleta debe ser la 1 o una posterior.")
    return desde


def paginas(desde, hojas):
    """Números de boleta de cada página, siempre completas: (61, 2) -> [[61..90], [91..120]]."""
    por_pagina = config.BOLETAS_POR_HOJA_FIRMAS
    return [list(range(inicio, inicio + por_pagina))
            for inicio in range(desde, desde + hojas * por_pagina, por_pagina)]


def inicio_sugerido(siguiente):
    """Primera boleta de la página a la que pertenece la próxima: 1 -> 1; 63 -> 61."""
    por_pagina = config.BOLETAS_POR_HOJA_FIRMAS
    return (max(1, siguiente) - 1) // por_pagina * por_pagina + 1
