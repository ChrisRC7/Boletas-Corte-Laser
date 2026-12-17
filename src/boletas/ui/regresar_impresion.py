"""Botón «↩ Volver a imprimir» (Despegado y Entrega).

Abre un diálogo que pide el operador y el **motivo** (obligatorio: uno de
`config.MOTIVOS_REIMPRESION`, con un detalle opcional, u «Otro») y, al
confirmar:

1. Archiva el intento actual en la lista de reimpresiones de la fase de
   Impresión (`reimpresion.nueva_entrada`).
2. Vacía los campos del intento anterior (`reimpresion.valores_vacios`).
3. Regresa la boleta a `config.FASE_TRAS_REIMPRESION` (`BoletaForm.regresar_a_fase`):
   queda como una pieza revisada que espera impresora. Al volver a ponerla a
   imprimir se pasa a la Impresión como siempre.

Si la boleta tiene bandejas, se elige cuáles repetir: solo esas quedan
pendientes y las demás conservan su impresora y su estado; la boleta sigue en la
Impresión si queda alguna iniciada
(`reimprimir_bandejas`). La fase de Impresión usa lo mismo cuando falla una.

Todo queda en el formulario: se guarda con «Guardar Cambios» (si se cierra sin
guardar, el aviso de cambios sin guardar lo advierte y la boleta no cambia).
"""

from PySide6.QtWidgets import QCheckBox, QVBoxLayout, QWidget

from .. import bandejas, config, reimpresion
from . import dialogos, theme
from .componentes import boton, texto
from .dialogo_registro import pedir_registro

TEXTO_BOTON = "↩  Volver a imprimir"


def fila_regresar_impresion(section):
    """Fila con el botón y una ayuda, al final de la fase `section`."""
    row = section.new_row()
    section.label(row, 0, "REIMPRESIÓN", "Volver a imprimir la pieza\n(se pide el motivo)")
    celda = section.cell(row, 1, colspan=3, sticky="ew")
    celda.poner(boton(TEXTO_BOTON, lambda: _abrir_dialogo(section), "delicado"))
    celda.poner(texto("El intento actual queda en el historial; se borran los datos de "
                      "Impresión, Despegado y Entrega para registrar la nueva. Con varias bandejas, se "
                      "repiten solo las que elija.", "ayuda", ajustar=True),
                estirar=True)
    return row


def _fase_impresion(form):
    return form.phases[config.FASES.index(config.FASE_REIMPRESION)]


def _poner_valores(form, valores):
    for clave, valor in valores.items():
        if clave in form.vars:
            form.vars[clave].set(valor)


def aplicar_reimpresion(form, motivo, operador, fase_origen):
    """Archiva el intento actual, vacía sus campos y regresa la boleta a la Revisión."""
    datos = {clave: var.get() for clave, var in form.vars.items()}
    entrada = reimpresion.nueva_entrada(datos, motivo, operador, fase_origen)
    _fase_impresion(form).agregar_reimpresion(entrada)
    _poner_valores(form, reimpresion.valores_vacios())
    form.regresar_a_fase(config.FASES.index(config.FASE_TRAS_REIMPRESION))


def reimprimir_bandejas(form, numeros, motivo, operador, fase_origen):
    """Archiva el intento de esas bandejas (1, 2...) y las deja pendientes; las demás no cambian."""
    datos = {clave: var.get() for clave, var in form.vars.items()}
    lista = bandejas.de(datos)
    for numero in numeros:
        _fase_impresion(form).agregar_reimpresion(
            reimpresion.entrada_de_bandeja(datos, numero, motivo, operador, fase_origen))
        lista = bandejas.reiniciar(lista, numero - 1)
    form.vars['Bandejas'].set(bandejas.a_texto(lista))
    # Los datos de la Impresión salen de las bandejas que siguen iniciadas; si no queda ninguna, se vacían.
    quedan = bandejas.resumen_impresion(lista)
    _poner_valores(form, dict(reimpresion.valores_vacios(conservar_impresion=quedan is not None), **(quedan or {})))
    destino = config.FASES.index(config.FASE_REIMPRESION if quedan else config.FASE_TRAS_REIMPRESION)
    if form.fase_maxima > destino:
        form.regresar_a_fase(destino)


# --- Diálogo ------------------------------------------------------------------
def _selector_bandejas(lista):
    """Casillas para elegir las bandejas. Devuelve (widget, función que da los números elegidos)."""
    zona = QWidget()
    columna = QVBoxLayout(zona)
    columna.setContentsMargins(0, 0, 0, 0)
    columna.setSpacing(2)
    columna.addWidget(texto("¿Qué bandejas hay que repetir?", "etiquetaCampo"))
    casillas = []
    for numero, bandeja in enumerate(lista, 1):
        if bandeja["estado"] == bandejas.PENDIENTE:
            continue
        contenido = f" · {bandeja['contenido']}" if bandeja["contenido"] else ""
        casilla = QCheckBox(f"Bandeja {numero}{contenido} (impresora {bandeja['impresora']})".replace("&", "&&"))
        theme.marcar(casilla, color="peligro")
        casilla.setChecked(len(lista) == 1)
        casillas.append((numero, casilla))
        columna.addWidget(casilla)
    return zona, lambda: [numero for numero, casilla in casillas if casilla.isChecked()]


def pedir_reimpresion(section, numero=None):
    """Pide el motivo y deja la pieza lista para volver a imprimirse. `numero`: la bandeja, si ya se sabe cuál."""
    form = section.form
    fase_origen = config.FASES[section.index]
    lista = bandejas.leer(form.vars['Bandejas'].get())
    elegidas = {}
    extra = None
    if lista and numero is None:
        zona, marcadas = _selector_bandejas(lista)

        def falta():
            elegidas['numeros'] = marcadas()  # Se lee aquí: al cerrar el diálogo las casillas se destruyen.
            return "" if elegidas['numeros'] else "Marque al menos una bandeja."

        extra = (zona, falta)

    titulo = f"Volver a imprimir la bandeja {numero}" if numero else "Volver a imprimir"
    operador_actual = form.vars.get(f'F{section.index + 1}_Operador')
    registro = pedir_registro(
        form, titulo, operador_actual.get().strip() if operador_actual else '',
        "Motivo de la reimpresión", "Queda guardado en la boleta y en el historial; no se puede eliminar.\n"
        "El estudiante lo ve en el portal.",
        "Volver a imprimir", "peligro",
        falta_texto="Escriba el motivo de la reimpresión.", falta_operador="Indique el operador.",
        opciones=config.MOTIVOS_REIMPRESION, extra=extra)
    if registro is None:
        return
    operador, motivo = registro
    if lista:
        numeros = [numero] if numero else elegidas['numeros']
        reimprimir_bandejas(form, numeros, motivo, operador, fase_origen)
        cuales = (f"La bandeja {numeros[0]} quedó pendiente" if len(numeros) == 1
                  else f"Las bandejas {', '.join(map(str, numeros))} quedaron pendientes")
        mensaje = f"{cuales} de volver a imprimirse y el intento anterior quedó en el historial."
    else:
        aplicar_reimpresion(form, motivo, operador, fase_origen)
        mensaje = "El intento anterior y el motivo quedaron en el historial."
    if config.FASES.index(config.FASE_TRAS_REIMPRESION) == form.fase_maxima:
        mensaje += (f"\n\nLa boleta regresó a «{config.FASE_TRAS_REIMPRESION}». Cuando la ponga a imprimir, "
                    "pase a la Impresión y llene los datos.")
    dialogos.info(form, titulo, f"{mensaje}\n\nPulse «Guardar cambios» para confirmarlo.")


def _abrir_dialogo(section):
    if reimpresion.puede_reimprimir(config.FASES[section.index]):
        pedir_reimpresion(section)
