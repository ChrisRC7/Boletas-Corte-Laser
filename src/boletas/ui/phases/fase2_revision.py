"""Fase 2: Revisión y Preparación.

Registra el material usado y el tiempo (a mano, o llenados desde el botón
«Desde PrusaSlicer…» de la Recepción con el G-code); calcula el precio
automáticamente a partir de los gramos de una pieza por la cantidad de piezas
(la original más las copias de la Recepción). También indica en qué tipo de impresora se debe imprimir
(si `config.USAR_TIPO_IMPRESORA` está activo; si no, el campo se oculta pero se
conserva el valor que ya tuviera la boleta) y las dimensiones de impresión de cada tipo.
"""

from ... import catalogo, config
from ...services import PricingService
from ..componentes import texto
from ..variables import Variable
from .base import PhaseSection, PATRON_DECIMAL

AYUDA_DIMENSIONES = "Ancho × fondo × alto"


class Phase2Revision(PhaseSection):
    index = 1

    def build_widgets(self, frame):
        self.operator_row()

        row = self.new_row()
        self.restringir(self.field(row, 0, 'Uso_Material_g', "USO DE MATERIAL (g)", "De una pieza"),
                        PATRON_DECIMAL)
        self.duration_field(row, 2, 'Tiempo_Impresion_HHMM', "TIEMPO DE IMPRESIÓN")

        row = self.new_row()
        self.field(row, 0, 'Precio', "PRECIO (₡)", "Calculado automáticamente", estado='readonly')
        self.piezas_label = self.poner(texto("", "ayuda"), row, 2, colspan=2)
        # El precio cuenta todas las piezas: cambia con los gramos y con las copias (Recepción).
        self.vars['Uso_Material_g'].observar(self._calculate_price)
        self.vars['Cantidad_Copias'].observar(self._calculate_price)
        self._calculate_price()

        if config.USAR_TIPO_IMPRESORA:
            row = self.new_row()
            self.label(row, 0, "TIPO DE IMPRESORA", "Dónde se debe imprimir\n" + AYUDA_DIMENSIONES)
            self.radio_group(self.cell(row, 1, colspan=3), 'Tipo_Impresora',
                             catalogo.opciones_tipo_impresora(), per_row=3, item_width=240,
                             labels={tipo: self._tipo_con_dimensiones(tipo) for tipo in config.TIPOS_IMPRESORA})
        else:
            self.vars['Tipo_Impresora'] = Variable()
            con_medidas = [self._tipo_con_dimensiones(tipo) for tipo in config.TIPOS_IMPRESORA
                           if catalogo.dimensiones_texto(tipo)]
            if con_medidas:
                row = self.new_row()
                self.label(row, 0, "DIMENSIONES", AYUDA_DIMENSIONES)
                self.poner(texto("\n".join(con_medidas)), row, 1, colspan=3)

    @staticmethod
    def _tipo_con_dimensiones(tipo):
        """'MK4S (250 × 210 × 220 mm)', o solo el tipo si no tiene dimensiones."""
        medidas = catalogo.dimensiones_texto(tipo)
        return f"{tipo} ({medidas})" if medidas else tipo

    def problemas(self):
        # Valores viejos ya guardados no pasan por la restricción de teclado.
        gramos = self.vars['Uso_Material_g'].get().strip()
        if gramos and PricingService.gramos(gramos) is None:
            return [f"{config.FIELD_NAMES['Uso_Material_g']} no es un número válido («{gramos}»)."]
        return []

    def _calculate_price(self):
        copias = self.vars['Cantidad_Copias'].get()
        self.vars['Precio'].set(PricingService.calcular(self.vars['Uso_Material_g'].get(), copias))
        self.piezas_label.setText(f"× {PricingService.describir_piezas(copias)}")
