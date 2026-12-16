"""Comparación de textos escritos a mano, sin distinguir mayúsculas ni tildes (sin UI)."""

import unicodedata


def simplificar(texto):
    """'  Cálculo Superior ' -> 'calculo superior'."""
    descompuesto = unicodedata.normalize("NFD", str(texto or ""))
    return "".join(c for c in descompuesto if not unicodedata.combining(c)).casefold().strip()


def filtrar(opciones, buscado):
    """Opciones que contienen todas las palabras de `buscado`, en cualquier orden.

    Primero las que empiezan por lo escrito ('blue' -> 'Blue', 'Blue Grey', 'Transparent Blue').
    """
    buscado = simplificar(buscado)
    palabras = buscado.split()
    halladas = [o for o in opciones if all(p in simplificar(o) for p in palabras)]
    return sorted(halladas, key=lambda o: not simplificar(o).startswith(buscado))


def opcion_igual(opciones, escrito):
    """La opción que es igual a `escrito` salvo mayúsculas y tildes, o None."""
    escrito = simplificar(escrito)
    return next((o for o in opciones if simplificar(o) == escrito), None)
