"""Diálogo «operador + texto» para registros que no se pueden eliminar.

Lo usan «+ Registrar fallo» (Impresión) y «↩ Regresar a Impresión»
(Despegado y Entrega): piden quién lo registra y una descripción o motivo,
ambos obligatorios. Con `opciones` (reimpresiones) el motivo se elige de una
lista y el texto es un detalle opcional, salvo con «Otro».
"""

from PySide6.QtWidgets import QDialog, QLineEdit, QPlainTextEdit, QVBoxLayout

from .. import config, reimpresion
from . import dialogos
from .componentes import barra_botones, boton, texto
from .desplegable import Desplegable


def pedir_registro(padre, titulo, operador, etiqueta, ayuda, accion, color, falta_texto, falta_operador,
                   opciones=None, extra=None):
    """Muestra el diálogo y devuelve (operador, texto) ya sin espacios, o None si se canceló.

    `operador` es el valor inicial del campo; `accion` el texto del botón
    principal (relleno de `color`); `falta_texto`/`falta_operador` los
    avisos cuando el campo correspondiente está vacío. `opciones` (opcional):
    motivos para elegir; siempre se añade `config.MOTIVO_OTRO`. `extra`
    (opcional): (widget que se muestra arriba, función que devuelve el aviso
    de lo que le falta o ''); lo elegido en él lo lee quien lo creó.
    """
    dialogo = QDialog(padre)
    dialogo.setWindowTitle(titulo)
    dialogo.resize(480, 340)
    columna = QVBoxLayout(dialogo)
    columna.setContentsMargins(0, 0, 0, 0)
    columna.setSpacing(0)
    contenido = QVBoxLayout()
    contenido.setContentsMargins(18, 16, 18, 12)
    contenido.setSpacing(6)
    columna.addLayout(contenido, 1)

    if extra:
        contenido.addWidget(extra[0])
        contenido.addSpacing(6)
    contenido.addWidget(texto("Operador", "etiquetaCampo"))
    campo_operador = QLineEdit(operador)
    contenido.addWidget(campo_operador)
    contenido.addSpacing(6)
    contenido.addWidget(texto(etiqueta, "etiquetaCampo"))
    contenido.addWidget(texto(ayuda, "ayuda"))
    combo = None
    if opciones:
        combo = Desplegable()
        combo.addItems([*opciones, config.MOTIVO_OTRO])
        combo.setCurrentIndex(-1)  # Nada elegido: el operador debe escoger.
        combo.setPlaceholderText("Elija el motivo")
        contenido.addWidget(combo)
        contenido.addSpacing(6)
        contenido.addWidget(texto("Detalle", "etiquetaCampo"))
        contenido.addWidget(texto(f"Opcional (obligatorio si elige «{config.MOTIVO_OTRO}»)", "ayuda"))
    cuadro = QPlainTextEdit()
    cuadro.setTabChangesFocus(True)
    contenido.addWidget(cuadro, 1)

    resultado = {}

    def confirmar():
        falta_extra = extra[1]() if extra else ''
        if falta_extra:
            dialogos.aviso(dialogo, "Campo vacío", falta_extra)
            return
        descripcion = cuadro.toPlainText().strip()
        quien = campo_operador.text().strip()
        if combo is not None:
            if combo.currentIndex() < 0:
                dialogos.aviso(dialogo, "Campo vacío", "Elija el motivo de la lista.")
                return
            descripcion = reimpresion.texto_motivo(combo.currentText(), descripcion)
        if not descripcion:
            dialogos.aviso(dialogo, "Campo vacío", falta_texto)
            return
        if not quien:
            dialogos.aviso(dialogo, "Campo vacío", falta_operador)
            return
        resultado['valor'] = (quien, descripcion)
        dialogo.accept()

    barra, botones = barra_botones()
    botones.addStretch(1)
    botones.addWidget(boton("Cancelar", dialogo.reject))
    botones.addWidget(boton(accion, confirmar, "primario", color))
    columna.addWidget(barra)
    (combo or cuadro).setFocus()
    dialogo.exec()
    return resultado.get('valor')
