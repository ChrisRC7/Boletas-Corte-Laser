"""Botón «↩ Regresar a Impresión» (Despegado y Entrega).

Abre un diálogo que pide el operador y el **motivo** (obligatorio) y, al
confirmar:

1. Archiva el intento actual en la lista de reimpresiones de la fase de
   Impresión (`reimpresion.nueva_entrada`).
2. Vacía los campos del intento anterior (`reimpresion.valores_vacios`).
3. Regresa la boleta a la Impresión (`BoletaForm.regresar_a_fase`).

Todo queda en el formulario: se guarda con «Guardar Cambios» (si se cierra sin
guardar, el aviso de cambios sin guardar lo advierte y la boleta no cambia).
"""

import tkinter as tk
from tkinter import messagebox

import customtkinter as ctk

from .. import config, reimpresion
from . import theme

TEXTO_BOTON = "↩  Regresar a Impresión"


def fila_regresar_impresion(section):
    """Fila con el botón y una ayuda, al final de la fase `section`."""
    row = section.new_row()
    section.label(row, 0, "REIMPRESIÓN", "Volver a imprimir la pieza\n(se pide el motivo)")
    celda = section.cell(row, 1, colspan=3)
    ctk.CTkButton(celda, text=TEXTO_BOTON, width=190, fg_color=theme.DANGER,
                  hover_color=theme.darken(theme.DANGER),
                  command=lambda: _abrir_dialogo(section)).pack(side="left")
    ctk.CTkLabel(celda, text="El intento actual queda en el historial; se borran los datos de "
                             "Impresión, Despegado y Entrega para registrar la nueva.",
                 font=theme.font(10), text_color=theme.HINT, wraplength=420,
                 justify="left").pack(side="left", padx=(10, 0))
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

    dialog = ctk.CTkToplevel(form)
    dialog.title("Regresar a Impresión")
    dialog.geometry("460x330")
    dialog.configure(fg_color=theme.PAPER)
    dialog.transient(form)
    # CTkToplevel aún no es visible al crearse: el grab se hace un instante después.
    dialog.after(150, dialog.grab_set)

    ctk.CTkLabel(dialog, text="Operador:", font=theme.font(12, "bold")).pack(pady=(10, 0), padx=10, anchor="w")
    operador_actual = form.vars.get(f'F{section.index + 1}_Operador')
    operador_var = tk.StringVar(value=operador_actual.get().strip() if operador_actual else '')
    ctk.CTkEntry(dialog, textvariable=operador_var, font=theme.font(12),
                 border_color=theme.SEPARATOR).pack(padx=10, fill="x")

    ctk.CTkLabel(dialog, text="Motivo de la reimpresión:", font=theme.font(12, "bold")).pack(
        pady=(10, 0), padx=10, anchor="w")
    ctk.CTkLabel(dialog, text="Queda guardado en la boleta y en el historial; no se puede eliminar.",
                 font=theme.font(10), text_color=theme.HINT).pack(padx=10, anchor="w")
    motivo_text = ctk.CTkTextbox(dialog, height=110, wrap="word", border_width=1,
                                 border_color=theme.SEPARATOR, font=theme.font(12))
    motivo_text.pack(pady=5, padx=10, fill="both", expand=True)
    dialog.after(200, motivo_text.focus_set)

    def confirmar():
        motivo = motivo_text.get("1.0", "end-1c").strip()
        operador = operador_var.get().strip()
        if not motivo:
            messagebox.showwarning("Campo vacío", "Escriba el motivo de la reimpresión.", parent=dialog)
            return
        if not operador:
            messagebox.showwarning("Campo vacío", "Indique el operador.", parent=dialog)
            return
        dialog.destroy()
        aplicar_reimpresion(form, motivo, operador, fase_origen)
        messagebox.showinfo(
            "Regresar a Impresión",
            "La pieza regresó a la Impresión y el intento anterior quedó en el historial.\n\n"
            "Pulse «Guardar Cambios» para confirmarlo.", parent=form)

    botones = ctk.CTkFrame(dialog, fg_color="transparent")
    botones.pack(pady=10)
    ctk.CTkButton(botones, text="Regresar", width=110, fg_color=theme.DANGER,
                  hover_color=theme.darken(theme.DANGER), command=confirmar).pack(side="left", padx=5)
    ctk.CTkButton(botones, text="Cancelar", width=100, fg_color=theme.NEUTRAL,
                  hover_color=theme.darken(theme.NEUTRAL), command=dialog.destroy).pack(side="left", padx=5)
