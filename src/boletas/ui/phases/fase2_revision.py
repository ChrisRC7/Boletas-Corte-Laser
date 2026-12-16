"""Fase 2: Revisión y Preparación.

Registra el material usado y el tiempo (a mano, o llenados desde el botón
«Desde PrusaSlicer…» de la Recepción con el G-code); calcula el precio
automáticamente a partir de los gramos de una pieza por la cantidad de piezas
(la original más las copias de la Recepción). También indica en qué tipo de impresora se debe imprimir
(si `config.USAR_TIPO_IMPRESORA` está activo; si no, el campo se oculta pero se
conserva el valor que ya tuviera la boleta) y las dimensiones de impresión de cada tipo.

Si las piezas no caben en una sola impresión, se divide en **bandejas** (una por
G-code, ver `boletas/bandejas.py`). Entonces el material y el tiempo son los
totales de las bandejas, no se escriben, y el precio no se multiplica por las
copias, porque cada bandeja ya las incluye.
"""

from PySide6.QtWidgets import QLabel

from ... import bandejas, catalogo, config
from ...services import PricingService
from ..bandejas_revision import EditorBandejas
from ..componentes import texto
from ..importar_slicer import boton_bandeja
from ..variables import Variable
from .base import PhaseSection, PATRON_DECIMAL

AYUDA_DIMENSIONES = "Ancho × fondo × alto"
AYUDA_GRAMOS = "De una pieza"


class Phase2Revision(PhaseSection):
    index = 1

    def build_widgets(self, frame):
        self.operator_row()
        self.vars['Bandejas'] = Variable()
        self._con_bandejas = False

        row = self.new_row()
        etiqueta = self.label(row, 0, "USO DE MATERIAL (g)", AYUDA_GRAMOS)
        self.ayuda_gramos = etiqueta.findChild(QLabel, "ayuda")
        self.campo_gramos = self.poner(self.restringir(self.entry('Uso_Material_g'), PATRON_DECIMAL), row, 1)
        self.campo_tiempo = self.duration_field(row, 2, 'Tiempo_Impresion_HHMM', "TIEMPO DE IMPRESIÓN")

        row = self.new_row()
        self.label(row, 0, "BANDEJAS", "Una por cada G-code")
        editor = self.poner(EditorBandejas(self.vars['Bandejas'], self._primera_bandeja,
                                           lambda indice: boton_bandeja(self, indice)), row, 1, colspan=3)
        editor.editado.connect(self.fecha_si_vacia)
        self.vars['Bandejas'].observar(self._actualizar_totales)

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

    def on_populate(self, boleta_data):
        self._actualizar_totales()

    # --- Bandejas -------------------------------------------------------------
    def _primera_bandeja(self):
        impresion = config.FASES.index(config.FASE_REIMPRESION)
        return bandejas.desde_boleta({clave: var.get() for clave, var in self.vars.items()},
                                     terminada=self.form.fase_maxima > impresion)

    def _actualizar_totales(self):
        """Con bandejas, el material y el tiempo son la suma de todas y no se escriben a mano."""
        lista = bandejas.leer(self.vars['Bandejas'].get())
        if lista or self._con_bandejas:  # Al quitar la última se vacían: eran totales, no de una pieza.
            self.vars['Uso_Material_g'].set(bandejas.total_gramos(lista))
            self.vars['Tiempo_Impresion_HHMM'].set(bandejas.total_tiempo(lista))
        self._con_bandejas = bool(lista)
        self.campo_gramos.setEnabled(not lista)
        self.campo_tiempo.setEnabled(not lista)
        self.ayuda_gramos.setText("Total de las bandejas" if lista else AYUDA_GRAMOS)
        self._calculate_price()

    def nombre_campo(self, clave):
        lista = bandejas.leer(self.vars['Bandejas'].get())
        dato = {'Uso_Material_g': ("Gramos", bandejas.gramos_de),
                'Tiempo_Impresion_HHMM': ("Tiempo", bandejas.minutos_de)}.get(clave)
        if lista and dato:
            return f"{dato[0]} de la bandeja {bandejas.sin_dato(lista, dato[1])}"
        return super().nombre_campo(clave)

    def problemas(self):
        # Valores viejos ya guardados no pasan por la restricción de teclado.
        gramos = self.vars['Uso_Material_g'].get().strip()
        if gramos and PricingService.gramos(gramos) is None:
            return [f"{config.FIELD_NAMES['Uso_Material_g']} no es un número válido («{gramos}»)."]
        return []

    def _calculate_price(self):
        copias = self.vars['Cantidad_Copias'].get()
        lista = bandejas.leer(self.vars['Bandejas'].get())
        if lista:
            # Los gramos ya son de todas las piezas: no se multiplican por las copias.
            self.vars['Precio'].set(PricingService.calcular(self.vars['Uso_Material_g'].get()))
            self.piezas_label.setText(f"Suma de {len(lista)} bandeja{'s' if len(lista) != 1 else ''}. "
                                      "Las copias ya están incluidas.")
            return
        self.vars['Precio'].set(PricingService.calcular(self.vars['Uso_Material_g'].get(), copias))
        self.piezas_label.setText(f"× {PricingService.describir_piezas(copias)}")
