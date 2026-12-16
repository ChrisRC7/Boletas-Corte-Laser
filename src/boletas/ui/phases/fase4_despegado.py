"""Fase 4: Despegado de Piezas.

El botón «Correo de finalización» abre en Outlook el aviso de que la pieza
está lista para retirar y marca la casilla de notificación de finalización.
La casilla «Verificar la cantidad de piezas» recuerda contar que se
imprimieron la original y todas las copias pedidas en la Recepción (o, si la
boleta tiene bandejas, las piezas de todas ellas).
«↩ Regresar a Impresión» devuelve la pieza a la Impresión con un motivo.
"""

from ... import bandejas, correos
from ...services import PricingService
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
        self.casilla_piezas = self.poner(self.checkbox('F4_Piezas_Verificadas', "", alerta=True), row, 2, colspan=2)
        self.vars['Cantidad_Copias'].observar(self._actualizar_piezas)
        self.vars['Bandejas'].observar(self._actualizar_piezas)
        self._actualizar_piezas()

        row = self.new_row()
        # Igual que el aviso de inicio de la Impresión: botón y, al lado, la casilla que marca.
        correo = self.cell(row, 0, colspan=4)
        correo.poner(boton_correo(self, correos.FINALIZACION, "✉  Correo de finalización",
                                  al_abrir=lambda: self.vars['F4_Envio_Correo'].set(True)))
        correo.poner(self.checkbox('F4_Envio_Correo', "Envío de correo de notificación de finalización",
                                   alerta=True))

        fila_regresar_impresion(self)

    def _actualizar_piezas(self):
        """El texto de la casilla dice cuántas piezas contar (la original + las copias)."""
        lista = bandejas.leer(self.vars['Bandejas'].get())
        if lista:
            self.casilla_piezas.setText(f"Verificar las piezas de las {len(lista)} bandejas" if len(lista) > 1
                                        else "Verificar las piezas de la bandeja")
            return
        piezas = PricingService.describir_piezas(self.vars['Cantidad_Copias'].get())
        self.casilla_piezas.setText(f"Verificar la cantidad de piezas: {piezas}")
