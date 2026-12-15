"""Botón «↩ Regresar a Impresión» (Despegado y Entrega).

Abre un diálogo que pide el operador y el **motivo** (obligatorio: uno de
`config.MOTIVOS_REIMPRESION`, con un detalle opcional, u «Otro») y, al
confirmar:

1. Archiva el intento actual en la lista de reimpresiones de la fase de
   Impresión (`reimpresion.nueva_entrada`).
2. Vacía los campos del intento anterior (`reimpresion.valores_vacios`).
3. Regresa la boleta a la Impresión (`BoletaForm.regresar_a_fase`).

Todo queda en el formulario: se guarda con «Guardar Cambios» (si se cierra sin
guardar, el aviso de cambios sin guardar lo advierte y la boleta no cambia).
"""

from .. import config, reimpresion
from . import dialogos
from .componentes import boton, texto
from .dialogo_registro import pedir_registro

TEXTO_BOTON = "↩  Regresar a Impresión"


def fila_regresar_impresion(section):
    """Fila con el botón y una ayuda, al final de la fase `section`."""
    row = section.new_row()
    section.label(row, 0, "REIMPRESIÓN", "Volver a imprimir la pieza\n(se pide el motivo)")
    celda = section.cell(row, 1, colspan=3, sticky="ew")
    celda.poner(boton(TEXTO_BOTON, lambda: _abrir_dialogo(section), "delicado"))
    celda.poner(texto("El intento actual queda en el historial; se borran los datos de "
                      "Impresión, Despegado y Entrega para registrar la nueva.", "ayuda", ajustar=True),
                estirar=True)
    return row


def _fase_impresion(form):
    return form.phases[config.FASES.index(config.FASE_REIMPRESION)]


def aplicar_reimpresion(form, motivo, operador, fase_origen):
    """Archiva el intento actual, vacía sus campos y regresa la boleta a la Impresión."""
    datos = {clave: var.get() for clave, var in form.vars.items()}
    entrada = reimpresion.nueva_entrada(datos, motivo, operador, fase_origen)
    _fase_impresion(form).agregar_reimpresion(entrada)
    for clave, valor in reimpresion.valores_vacios().items():
        if clave in form.vars:
            form.vars[clave].set(valor)
    form.regresar_a_fase(config.FASES.index(config.FASE_REIMPRESION))


def _abrir_dialogo(section):
    form = section.form
    fase_origen = config.FASES[section.index]
    if not reimpresion.puede_reimprimir(fase_origen):
        return

    operador_actual = form.vars.get(f'F{section.index + 1}_Operador')
    registro = pedir_registro(
        form, "Regresar a Impresión", operador_actual.get().strip() if operador_actual else '',
        "Motivo de la reimpresión", "Queda guardado en la boleta y en el historial; no se puede eliminar.\n"
        "El estudiante lo ve en el portal.",
        "Regresar a Impresión", "peligro",
        falta_texto="Escriba el motivo de la reimpresión.", falta_operador="Indique el operador.",
        opciones=config.MOTIVOS_REIMPRESION)
    if registro is None:
        return
    operador, motivo = registro
    aplicar_reimpresion(form, motivo, operador, fase_origen)
    dialogos.info(form, "Regresar a Impresión",
                  "La pieza regresó a la Impresión y el intento anterior quedó en el historial.\n\n"
                  "Pulse «Guardar cambios» para confirmarlo.")
