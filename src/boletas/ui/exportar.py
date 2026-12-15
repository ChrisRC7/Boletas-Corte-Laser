"""Exportar a Excel las boletas de un repositorio (el semestre actual o uno cerrado).

Pregunta dónde guardar, genera el reporte con `reporte.generar` y ofrece
abrirlo. Los errores se muestran sobre la ventana que lo pidió.
"""

import os
import re
import sys
from datetime import datetime

from .. import reporte
from ..repositorio_base import ErrorDatos
from . import dialogos


def exportar_reporte(padre, repo, nombre=None):
    """Genera el reporte en Excel (resumen, gráficos y detalle) donde elija el operador.

    `nombre`: semestre al que corresponde (para el nombre del archivo); sin
    él se usa la fecha de hoy.
    """
    ahora = datetime.now()
    sufijo = re.sub(r'[<>:"/\\|?*\s]+', "_", nombre) if nombre else ahora.strftime('%Y-%m-%d')
    ruta = dialogos.guardar_archivo(padre, "Guardar reporte", f"Reporte_impresiones_{sufijo}.xlsx",
                                    [("Libro de Excel", "*.xlsx")])
    if not ruta:
        return
    try:
        reporte.generar(repo.registros(), ruta, generado=ahora)
    except ErrorDatos as error:
        dialogos.error(padre, "Reporte", str(error))
        return
    except PermissionError:
        dialogos.error(padre, "Reporte", f"No se pudo escribir '{ruta}'.\n"
                                         "Si ese archivo está abierto en Excel, ciérrelo y vuelva a intentarlo.")
        return
    except OSError as error:
        dialogos.error(padre, "Reporte", f"No se pudo guardar el reporte: {error}")
        return
    ofrecer_abrir(padre, "Reporte", "Reporte guardado", ruta)


def ofrecer_abrir(padre, titulo, guardado, ruta):
    """Avisa dónde quedó un archivo recién creado y, en Windows, ofrece abrirlo."""
    mensaje = f"{guardado} en:\n{ruta}"
    if sys.platform != "win32":
        dialogos.info(padre, titulo, mensaje)
    elif dialogos.confirmar(padre, titulo, f"{mensaje}\n\n¿Abrir el archivo ahora?"):
        try:
            os.startfile(ruta)
        except OSError as error:
            dialogos.error(padre, titulo, f"No se pudo abrir el archivo: {error}")
