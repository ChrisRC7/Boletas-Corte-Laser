"""Reglas para juntar lo hecho sin conexión con lo que hay en el servidor (sin UI ni red).

Funciones puras que usa `repositorio_respaldado.py`:

- `fusionar`: compara campo por campo una boleta cambiada sin conexión con la
  del servidor. Si la otra PC cambió campos distintos se conservan ambos
  cambios; si cambió los mismos, es un conflicto que decide el operador.
- `buscar_enviada`: reconoce una boleta nueva que sí llegó al servidor aunque
  se perdiera la respuesta, para no crearla dos veces.
- `es_misma_boleta`: si se cerró el semestre, dice si el número sigue siendo de
  la misma boleta (p. ej. porque se reabrió).
"""

import re

from .repositorio_base import ID

# Campos que no cambian en la vida de una boleta y la distinguen de otra con el mismo número.
_IDENTIDAD = ('F1_Fecha', 'F1_Hora', 'Cuenta', 'Carné')


def como_texto(valor):
    """El valor tal como lo guarda el servidor (todo es texto: True -> 'True', None -> '')."""
    return '' if valor is None else str(valor)


def campos_de(registro):
    """Los campos de una boleta como texto, sin su número."""
    return {campo: como_texto(valor) for campo, valor in registro.items() if campo != ID}


def diferencias(nuevos, anteriores):
    """Los campos de `nuevos` cuyo valor no es el de `anteriores`."""
    return {campo: valor for campo, valor in campos_de(nuevos).items()
            if valor != como_texto(anteriores.get(campo))}


def fusionar(base, mios, servidor):
    """Junta los cambios `mios` (hechos sobre `base`) con la boleta que hay ahora en el `servidor`.

    Devuelve (campos que hay que guardar, campos en conflicto). Están en
    conflicto los que cambiaron en los dos lados con valores distintos.
    """
    aplicar, conflictos = {}, []
    for campo, mio in mios.items():
        original, actual = como_texto(base.get(campo)), como_texto(servidor.get(campo))
        if mio in (original, actual):
            continue  # No cambió, o la otra PC puso lo mismo.
        if actual == original:
            aplicar[campo] = mio
        else:
            conflictos.append(campo)
    return aplicar, conflictos


def buscar_enviada(enviado, conocidas, servidor):
    """Número con el que el servidor guardó `enviado`, o None si no llegó.

    `conocidas`: números que ya existían al enviarla (una copia idéntica
    anterior no es esta). `servidor`: {número: boleta}. El nombre de la pieza
    se ignora si se envió vacío, porque lo genera el servidor.
    """
    campos = {campo: valor for campo, valor in campos_de(enviado).items()
              if campo != 'Nombre_Pieza' or valor}
    for numero in sorted(set(servidor) - set(conocidas)):
        boleta = servidor[numero]
        if all(como_texto(boleta[campo]) == valor for campo, valor in campos.items() if campo in boleta):
            return numero
    return None


def es_misma_boleta(una, otra):
    """True si las dos tienen la misma recepción (fecha, hora y usuario)."""
    claves = [[como_texto(boleta.get(campo)).strip() for campo in _IDENTIDAD] for boleta in (una, otra)]
    return any(claves[0]) and claves[0] == claves[1]


def es_nombre_generado(registro, numero):
    """True si el nombre de la pieza es el automático de ese número (NNN-carné-NN), no uno escrito a mano."""
    carne = como_texto(registro.get('Carné')).strip()
    nombre = como_texto(registro.get('Nombre_Pieza')).strip()
    return not nombre or bool(re.fullmatch(r"%03d-%s-\d+" % (int(numero), re.escape(carne)), nombre))


def nombre_definitivo(registro, anterior, definitivo, asignado):
    """Nombre de la pieza tras cambiar el número de la boleta de `anterior` a `definitivo`.

    Uno escrito a mano se respeta. Uno automático pasa a ser el `asignado` por el
    servidor, salvo que después se haya corregido el carné.
    """
    nombre = como_texto(registro.get('Nombre_Pieza')).strip()
    if not es_nombre_generado(registro, anterior):
        return nombre
    if not nombre or es_nombre_generado(dict(registro, Nombre_Pieza=asignado), definitivo):
        return asignado
    return "%03d-%s" % (int(definitivo), nombre.split('-', 1)[1])
