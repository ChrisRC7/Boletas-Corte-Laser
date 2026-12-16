"""Preguntas al operador por lo que no se pudo sincronizar solo.

Recorre `repo.problemas()` y, para cada boleta, muestra qué pasó y qué se puede
hacer. La decisión la aplica `repo.resolver()`; si no se elige nada, queda
pendiente y se puede resolver después.
"""

from .. import config
from ..envio_pendientes import CONFLICTO, SEMESTRE
from ..repositorio_base import ErrorDatos
from . import dialogos

TITULO = "Resolver cambios hechos sin conexión"
MAXIMO_CAMPOS = 10
LARGO_VALOR = 60
DESPUES = "Decidir después"


def resolver_problemas(padre, repo):
    """Pregunta por cada problema pendiente."""
    for problema in repo.problemas():
        conservar = _preguntar(padre, problema)
        if conservar is None:
            continue
        try:
            repo.resolver(problema, conservar)
        except ErrorDatos as error:
            dialogos.error(padre, TITULO, str(error))
            return


def _preguntar(padre, problema):
    """True = conservar lo de esta PC, False = descartarlo, None = después."""
    usuario = f" ({problema['usuario']})" if problema['usuario'] else ""
    inicio = f"Boleta {problema['numero']}{usuario}\n\n{problema['mensaje']}\n\n"
    if problema['tipo'] == CONFLICTO:
        opciones = [("Usar lo de esta PC", True), ("Dejar lo del servidor", False)]
        explicacion = (_tabla(problema['campos'])
                       + "\n\nLos demás cambios que hizo en esta boleta se conservan solo si elige «Usar lo de esta PC».")
    elif problema['tipo'] == SEMESTRE and problema['nueva']:
        opciones = [("Registrarla en el semestre actual", True), ("Descartarla", False)]
        explicacion = "¿Registrarla en el semestre actual, con un número nuevo?"
    else:
        opciones = [("Volver a intentarlo", True), ("Descartar el cambio", False)]
        explicacion = ("Si el semestre se reabre, o se corrige lo que indica el mensaje, se puede volver a intentar. "
                       "También puede corregir la boleta en la lista.")
    textos = [nombre for nombre, _conservar in opciones]
    elegida = dialogos.elegir(padre, TITULO, inicio + explicacion, textos + [DESPUES])
    if elegida is None or elegida == len(opciones):
        return None
    conservar = opciones[elegida][1]
    if not conservar and problema['nueva'] and not dialogos.confirmar(
            padre, TITULO, f"La boleta {problema['numero']} solo existe en esta PC. Si la descarta no se puede "
                           "recuperar.\n\n¿Descartarla?", advertencia=True):
        return None
    return conservar


def _tabla(campos):
    """Cada campo con su valor en esta PC y en el servidor."""
    lineas = [f"• {config.FIELD_NAMES.get(campo, campo.replace('_', ' '))}\n"
              f"      Esta PC: {_valor(mio)}\n      Servidor: {_valor(suyo)}"
              for campo, mio, suyo in campos[:MAXIMO_CAMPOS]]
    if len(campos) > MAXIMO_CAMPOS:
        lineas.append(f"• y {len(campos) - MAXIMO_CAMPOS} más")
    return "\n".join(lineas)


def _valor(valor):
    """Texto legible: los detalles en JSON (bandejas, fallos...) no se muestran tal cual."""
    if not valor:
        return "(vacío)"
    if valor[0] in "[{":
        return "(otro detalle)"
    valor = {"True": "Sí", "False": "No"}.get(valor, " ".join(valor.split()))
    return valor if len(valor) <= LARGO_VALOR else valor[:LARGO_VALOR] + "…"
