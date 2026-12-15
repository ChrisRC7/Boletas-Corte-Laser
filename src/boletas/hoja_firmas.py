"""Hoja de firmas: qué boletas van en cada página (sin UI).

La hoja se imprime para que los usuarios firmen a mano la autorización y el
recibido de cada boleta. Aquí solo se decide qué números lleva cada página (siempre
`config.BOLETAS_POR_HOJA_FIRMAS`, nunca una a medias); el PDF lo dibuja
`ui/hoja_firmas_pdf.py`. Los números no tienen que existir
todavía: lo normal es imprimir la hoja antes de que lleguen las boletas. La
primera columna lleva el mismo código que la boleta (NNN-carné-NN); lo que aún
no se sabe queda en blanco para escribirlo a mano.
"""

from . import config
from .repositorio_base import ID, contar_impresion, nombre_pieza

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


def codigos(hojas, boletas):
    """{número: 'NNN-carné-NN'} de todas las `hojas`, con los datos de `boletas` (las guardadas).

    Una boleta que no existe o no tiene carné lleva rayas: '091-________________-____'.
    """
    carnes = {int(b[ID]): str(b.get('Carné', '') or '').strip() for b in boletas}
    resultado = {}
    for numero in (n for hoja in hojas for n in hoja):
        carne = carnes.get(numero)
        resultado[numero] = (nombre_pieza(numero, carne, contar_impresion(boletas, carne, numero)) if carne
                             else "{:03d}-{}-{}".format(numero, "_" * 16, "_" * 4))
    return resultado


def inicio_sugerido(siguiente):
    """Primera boleta de la página a la que pertenece la próxima: 1 -> 1; 63 -> 61."""
    por_pagina = config.BOLETAS_POR_HOJA_FIRMAS
    return (max(1, siguiente) - 1) // por_pagina * por_pagina + 1
