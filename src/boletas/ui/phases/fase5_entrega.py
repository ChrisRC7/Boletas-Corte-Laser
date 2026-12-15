"""Fase 5: Entrega de Piezas.

«↩ Regresar a Impresión» devuelve la pieza a la Impresión con un motivo
(p. ej. si el usuario la rechaza).
"""

from ..regresar_impresion import fila_regresar_impresion
from .base import PhaseSection


class Phase5Entrega(PhaseSection):
    index = 4

    def build_widgets(self, frame):
        self.operator_row()

        row = self.new_row()
        self.poner(self.checkbox('Verificacion_Cobro', "Verificación del cobro", alerta=True), row, 0, colspan=2)
        self.poner(self.checkbox('Recibido_Conforme', "Recibido conforme"), row, 2, colspan=2)

        fila_regresar_impresion(self)
