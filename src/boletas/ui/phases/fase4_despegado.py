"""Fase 4: Despegado de Piezas.

El botón «Correo de finalización» abre en Outlook el aviso de que la pieza
está lista para retirar y marca la casilla de notificación de finalización.
«↩ Regresar a Impresión» devuelve la pieza a la Impresión con un motivo.
"""

from ... import correos
from ..enviar_correo import boton_correo
from ..regresar_impresion import fila_regresar_impresion
from .base import PhaseSection


class Phase4Despegado(PhaseSection):
    index = 3

    def build_widgets(self, frame):
        self.operator_row()

        row = self.new_row()
        self.field(row, 0, 'Observaciones_Despegado', "OBSERVACIONES", "Fecha - Hora - Observación", colspan=3)

        row = self.new_row()
        self.poner(self.checkbox('F4_Imprimio_Correctamente', "Se imprimió correctamente"), row, 0, colspan=2)
        # Igual que el aviso de inicio de la Impresión: botón y, al lado, la casilla que marca.
        correo = self.cell(row, 2, colspan=2)
        correo.poner(boton_correo(self, correos.FINALIZACION, "✉  Correo de finalización",
                                  al_abrir=lambda: self.vars['F4_Envio_Correo'].set(True)))
        correo.poner(self.checkbox('F4_Envio_Correo', "Envío de correo de notificación de finalización",
                                   alerta=True))

        fila_regresar_impresion(self)
