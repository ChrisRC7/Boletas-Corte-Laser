"""Cursos que se ofrecen en INDICAR según la carrera del estudiante (sin UI).

La carrera viene del Active Directory (o de las boletas anteriores). El AD no
guarda cursos, así que la lista sale de los planes de estudio públicos del TEC
(`cursos_tec.py`). Son solo sugerencias: siempre se puede escribir otro curso.
"""

import re

from . import cursos_tec
from .textos import simplificar

# Palabras que no distinguen una carrera de otra.
_SIN_VALOR = {"ingenieria", "ing", "licenciatura", "bachillerato", "maestria", "enfasis",
              "en", "de", "del", "la", "las", "el", "los", "con", "y", "e"}
# El AD sigue usando el nombre anterior de la carrera de Ingeniería Electromecánica.
_TAMBIEN = {"Mantenimiento Industrial": "Ingeniería Electromecánica"}


def _clave(carrera):
    """Palabras que identifican la carrera, sin tildes, plurales ni el carné y la sede del AD."""
    carrera = str(carrera or "").rsplit(" - ", 1)[-1]
    palabras = re.findall(r"[a-z]+", simplificar(carrera))
    return frozenset(p.rstrip("s") for p in palabras if p not in _SIN_VALOR)


def carreras_de(carrera):
    """Nombres en `cursos_tec.CARRERAS` que corresponden a `carrera` ([] si no se reconoce).

    Vale la que tenga más palabras en común, siempre que estén todas las suyas:
    'CIENCIA E ING. DE LOS MATERIALES' -> 'Ingeniería en Materiales'.
    """
    buscada = _clave(carrera)
    posibles = {nombre: _clave(nombre) for nombre in cursos_tec.CARRERAS}
    posibles = {nombre: clave for nombre, clave in posibles.items() if clave <= buscada}
    if not posibles:
        return []
    mejor = max(len(clave) for clave in posibles.values())
    nombres = [nombre for nombre, clave in posibles.items() if len(clave) == mejor]
    return nombres + [_TAMBIEN[nombre] for nombre in nombres if nombre in _TAMBIEN]


def cursos_de(carrera):
    """Cursos de la carrera como 'CE1101 - Introducción a la programación', por código.

    Si la carrera está vacía o no se reconoce, devuelve los de todas.
    """
    nombres = carreras_de(carrera)
    codigos = {codigo for nombre in nombres for codigo in cursos_tec.CARRERAS[nombre]} or cursos_tec.CURSOS
    return [f"{codigo} - {cursos_tec.CURSOS[codigo]}" for codigo in sorted(codigos)]
