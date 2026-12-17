"""Fase 3: Impresión.

Muestra el material y el color elegidos en la Recepción (solo lectura, para
comprobar el filamento sin devolverse) y en qué tipo de impresora hay que
imprimir (lo decide la Revisión), y
solo deja elegir impresoras activas de ese tipo. Registra la impresora usada, una lista de fallos de impresión (guardada como
JSON en la columna `Fallo_Lista`) y notas libres sobre la impresión.

Tiene dos botones de correo (se abren como borrador en Outlook):
- «Solicitar autorización»: costo de la pieza; al abrirlo marca la
  confirmación por «Correo Institucional».
- «Correo de inicio»: aviso de que empezó la impresión; marca la casilla de
  notificación de inicio (y pone la fecha/hora de ahora si están vacías).

Si la boleta tiene **bandejas** (`boletas/bandejas.py`), en lugar de elegir la
impresora se inicia y se termina cada bandeja por separado
(`ui/bandejas_impresion.py`). El operador, la fecha y la hora de la fase son los
de la primera que se inició. Se puede guardar con bandejas pendientes, pero no
pasar al Despegado.

Los fallos solo se pueden agregar, nunca eliminar: así queda el historial
completo de cada boleta y el proceso es transparente. Cada fallo guarda su
descripción, fecha, hora y operador (`{"descripcion", "fecha", "hora",
"operador"}`); los fallos de versiones anteriores, guardados solo como texto,
se siguen mostrando.

Las **reimpresiones** (pieza devuelta desde el Despegado o la Entrega con el
botón «↩ Regresar a Impresión», ver `ui/regresar_impresion.py`) se muestran
aquí en una lista de solo lectura y se guardan como JSON en la columna
`Reimpresiones` (ver `reimpresion.py`). Tampoco se pueden eliminar.
"""

import json
from datetime import datetime

from PySide6.QtWidgets import QListWidget

from ... import bandejas, catalogo, config, correos, reimpresion
from .. import theme
from ..bandejas_impresion import ListaBandejas
from ..componentes import texto
from ..dialogo_registro import pedir_registro
from ..enviar_correo import boton_correo
from .base import PhaseSection


class Phase3Impresion(PhaseSection):
    index = 2

    def __init__(self, form):
        super().__init__(form)
        self.fallos_lista = []
        self.reimpresiones = []

    def build_widgets(self, frame):
        self.operator_row()

        row = self.new_row()
        self.label(row, 0, "CONFIRMACIÓN\nDEL USUARIO")
        confirmacion = self.cell(row, 1, colspan=3)
        self.radio_group(confirmacion, 'Confirmacion_Usuario',
                         config.CONFIRMACION_OPTIONS, item_width=170)
        confirmacion.poner(boton_correo(self, correos.AUTORIZACION, "✉  Solicitar autorización",
                                        al_abrir=self._marcar_confirmacion_por_correo),
                           columna=len(config.CONFIRMACION_OPTIONS))

        # Filamento elegido en la Recepción (solo lectura): se confunden colores
        # parecidos, como Silver y Silver Silk, si no se tiene a la vista.
        row = self.new_row()
        self.label(row, 0, "FILAMENTO", "Material y color\n(se eligen en la Recepción)")
        self.filamento_label = self.poner(texto("", "destacado"), row, 1, colspan=3, estirar=False)
        for clave in ('Material', 'Material_Otro_Detalle', 'Color_Filamento'):
            self.vars[clave].observar(self._actualizar_filamento)
        self._actualizar_filamento()

        # Tipo de impresora pedido en la Revisión (solo lectura).
        row = self.new_row()
        self.label(row, 0, "IMPRIMIR EN", "Tipo de impresora\n(se elige en la Revisión)")
        self.tipo_label = self.poner(texto("", "destacado"), row, 1, estirar=False)

        row = self.new_row()
        celda_impresora = self.cell(row, 1, colspan=3)
        self._solo_sin_bandejas = [self.label(row, 0, "IMPRESORA", "Solo las del tipo indicado"), celda_impresora]
        impresoras = catalogo.impresoras_activas()
        textos = {str(i["numero"]): f'{i["numero"]} · {i.get("tipo", "")}' for i in impresoras}
        self.impresora_radios = self.radio_group(
            celda_impresora, 'Impresora_Num', [i["numero"] for i in impresoras],
            per_row=4, labels=textos if config.USAR_TIPO_IMPRESORA else None,
            item_width=150 if config.USAR_TIPO_IMPRESORA else 40, command=self._al_elegir_impresora,
        )
        self._sin_impresora = True
        self.vars['Impresora_Num'].observar(self._recordar_sin_impresora)
        # Con bandejas, en el mismo lugar va la lista con la impresora de cada una.
        lista_bandejas = self.poner(ListaBandejas(self), row, 1, colspan=3)
        self._solo_con_bandejas = [self.label(row, 0, "BANDEJAS", "Cada una se inicia y se\ntermina por separado"),
                                   lista_bandejas]
        self.vars['Bandejas'].observar(self._mostrar_bandejas)
        self._mostrar_bandejas()
        self.vars['Tipo_Impresora'].observar(self._actualizar_tipo)
        self._actualizar_tipo()

        # Aviso al usuario de que empezó la impresión: botón + la casilla que marca.
        row = self.new_row()
        self.label(row, 0, "AVISO DE INICIO", "Correo al usuario cuando\nempieza la impresión")
        correo = self.cell(row, 1, colspan=3)
        correo.poner(boton_correo(self, correos.INICIO, "✉  Correo de inicio", antes=self._fecha_si_vacia,
                                  al_abrir=lambda: self.vars['F3_Envio_Correo'].set(True)))
        correo.poner(self.checkbox('F3_Envio_Correo', "Envío de correo de notificación de inicio", alerta=True))

        # Sistema dinámico de fallos
        row = self.new_row()
        self.label(row, 0, "DETECCIÓN DE FALLOS", "Descripción, fecha, hora\ny operador\n(no se pueden eliminar)")
        fallos = self.cell(row, 1, colspan=3, sticky="ew")
        self.fallos_listbox = self._lista(alto=104)
        fallos.poner(self.fallos_listbox, estirar=True)
        fallos.poner(self.boton_fase("+  Registrar fallo", self._agregar_fallo), fila=1, columna=0)
        self._refrescar_lista_fallos()

        # Reimpresiones (solo lectura): intentos anteriores y su motivo.
        row = self.new_row()
        self.label(row, 0, "REIMPRESIONES", "Motivo, desde qué fase\ny con qué impresora")
        reimp = self.cell(row, 1, colspan=3, sticky="ew")
        self.reimpresiones_listbox = self._lista(alto=80)
        reimp.poner(self.reimpresiones_listbox, estirar=True)
        self._refrescar_reimpresiones()

        row = self.new_row()
        self.text_area(row, 'F3_Notas', "NOTAS DE\nIMPRESIÓN", "Observaciones sobre\nla impresión", height=90)

    def _lista(self, alto):
        lista = QListWidget()
        lista.setFixedHeight(alto)
        lista.setWordWrap(True)
        theme.marcar(lista, color=self.color_nombre)
        return lista

    def on_populate(self, boleta_data):
        self._actualizar_tipo()  # La impresora se carga después que el tipo.
        self._sin_impresora = not self.vars['Impresora_Num'].get().strip()
        # El repositorio ya devuelve los vacíos como '' (nunca NaN).
        fallo_lista_str = boleta_data.get('Fallo_Lista', '') or ''
        if str(fallo_lista_str).strip():
            try:
                fallos = json.loads(str(fallo_lista_str))
            except json.JSONDecodeError:
                fallos = None
            # Un valor que no es una lista se conserva como un fallo de texto
            # (los fallos nunca se pierden).
            self.fallos_lista = fallos if isinstance(fallos, list) else [str(fallo_lista_str)]
            self._refrescar_lista_fallos()
        self.reimpresiones = reimpresion.leer(boleta_data.get('Reimpresiones', ''))
        self._refrescar_reimpresiones()

    # --- Bandejas ---------------------------------------------------------
    def _bandejas(self):
        return bandejas.leer(self.vars['Bandejas'].get())

    def _mostrar_bandejas(self):
        """Elegir la impresora o, si la boleta tiene bandejas, la lista de bandejas."""
        con_bandejas = bool(self._bandejas())
        for widget in self._solo_sin_bandejas:
            widget.setVisible(not con_bandejas)
        for widget in self._solo_con_bandejas:
            widget.setVisible(con_bandejas)

    def falta_para_avanzar(self):
        lista = self._bandejas()
        if bandejas.todas_impresas(lista):
            return []
        return [f"Terminar de imprimir todas las bandejas ({bandejas.texto_avance(lista)})"]

    def admite_vacia(self):
        """Una pieza regresada a la Impresión espera aquí hasta que se vuelve a empezar."""
        return bool(self.reimpresiones)

    def se_puede_borrar(self):
        """Con bandejas ya iniciadas no: se perdería el registro de lo impreso.

        Los fallos y las reimpresiones no son campos de la fase: se conservan siempre.
        """
        return all(b["estado"] == bandejas.PENDIENTE for b in self._bandejas())

    def en_espera(self):
        return self.admite_vacia() and not any(
            self.vars[clave].get().strip() for clave in ('F3_Operador', 'F3_Fecha', 'F3_Hora', 'Impresora_Num'))

    def nombre_campo(self, clave):
        if clave == 'Impresora_Num' and self._bandejas():
            return "Iniciar al menos una bandeja"
        return super().nombre_campo(clave)

    # --- Filamento --------------------------------------------------------
    def _actualizar_filamento(self):
        datos = {clave: self.vars[clave].get() for clave in ('Material', 'Material_Otro_Detalle', 'Color_Filamento')}
        self.filamento_label.setText(" · ".join(catalogo.filamento_de(datos)))

    # --- Hora de inicio -----------------------------------------------------
    def _recordar_sin_impresora(self):
        if not self.vars['Impresora_Num'].get().strip():
            self._sin_impresora = True

    def _al_elegir_impresora(self):
        """La impresión empieza al elegir la impresora, no al llenar antes otro campo.

        La hora automática se pone con el primer campo (p. ej. la confirmación, quizá
        el día anterior), así que se actualiza, salvo que se haya escrito a mano o ya
        se haya avisado al usuario con ella.
        """
        if self._sin_impresora and not self._fecha_a_mano and not self.vars['F3_Envio_Correo'].get():
            self.form.set_datetime('F3_Fecha', 'F3_Hora')
        self._sin_impresora = False

    # --- Tipo de impresora ------------------------------------------------
    def _actualizar_tipo(self):
        """Muestra el tipo pedido y deshabilita las impresoras de otro tipo."""
        tipo = self.vars['Tipo_Impresora'].get().strip()
        if not config.USAR_TIPO_IMPRESORA:
            self.tipo_label.setText("Cualquier impresora")
        elif not tipo:
            self.tipo_label.setText("(sin indicar en la Revisión)")
        elif tipo == config.TIPO_IMPRESORA_CUALQUIERA:
            self.tipo_label.setText("Cualquier impresora")
        else:
            self.tipo_label.setText(tipo)

        seleccionada = self.vars['Impresora_Num'].get()
        for numero, opcion in self.impresora_radios.items():
            compatible = catalogo.tipo_compatible(tipo, catalogo.tipo_de_impresora(numero))
            # La ya elegida queda habilitada para no "perderla" al editar boletas viejas.
            opcion.setEnabled(compatible or numero == seleccionada)

    def problemas(self):
        """La impresora elegida debe ser del tipo pedido (pudo cambiar en la Revisión).

        Una impresora que ya no está en la Configuración no se puede comprobar:
        la boleta conserva su número y se puede seguir guardando. Con bandejas, la
        impresora ya se eligió entre las del tipo pedido al iniciar cada una.
        """
        if self._bandejas():
            return []
        numero = self.vars['Impresora_Num'].get().strip()
        tipo = self.vars['Tipo_Impresora'].get().strip()
        if (numero and catalogo.existe_impresora(numero)
                and not catalogo.tipo_compatible(tipo, catalogo.tipo_de_impresora(numero))):
            return [f"La impresora {numero} no es del tipo pedido en la Revisión ({tipo})."]
        return []

    # --- Correos -----------------------------------------------------------
    def _marcar_confirmacion_por_correo(self):
        """La autorización se pidió por correo: se marca la primera opción (Correo Institucional)."""
        if config.CONFIRMACION_OPTIONS:
            self.vars['Confirmacion_Usuario'].set(config.CONFIRMACION_OPTIONS[0])

    def _fecha_si_vacia(self):
        """El correo de inicio dice cuándo se colocó la impresión: si no hay fecha, es ahora."""
        if not self.vars['F3_Fecha'].get().strip() or not self.vars['F3_Hora'].get().strip():
            self.form.set_datetime('F3_Fecha', 'F3_Hora')

    def on_collect(self, form_data):
        form_data['Fallo_Lista'] = json.dumps(self.fallos_lista) if self.fallos_lista else ''
        form_data['Reimpresiones'] = reimpresion.a_texto(self.reimpresiones)

    # --- Reimpresiones --------------------------------------------------------
    def agregar_reimpresion(self, entrada):
        """Archiva un intento anterior (lo llama el botón «Regresar a Impresión»)."""
        self.reimpresiones.append(entrada)
        self._refrescar_reimpresiones()

    def _refrescar_reimpresiones(self):
        self.reimpresiones_listbox.clear()
        if not self.reimpresiones:
            self.reimpresiones_listbox.addItem("(ninguna)")
        for i, entrada in enumerate(self.reimpresiones, 1):
            self.reimpresiones_listbox.addItem(f"{i}. {reimpresion.texto_entrada(entrada)}")

    # --- Gestión de la lista de fallos ------------------------------------
    def _agregar_fallo(self):
        # Operador que detectó el fallo (por defecto, el de la Impresión).
        registro = pedir_registro(
            self.form, "Registrar fallo", self.vars['F3_Operador'].get().strip(),
            "Descripción del fallo", "Una vez guardado, el fallo no se puede eliminar.",
            "Registrar fallo", self.color_nombre,
            falta_texto="Por favor ingrese una descripción del fallo.",
            falta_operador="Indique el operador que detectó el fallo.")
        if registro is None:
            return
        operador, descripcion = registro
        ahora = datetime.now()
        self.fallos_lista.append({
            "descripcion": descripcion,
            "fecha": ahora.strftime(config.FORMATO_FECHA),
            "hora": ahora.strftime(config.FORMATO_HORA),
            "operador": operador,
        })
        self._refrescar_lista_fallos()

    def _refrescar_lista_fallos(self):
        self.fallos_listbox.clear()
        if not self.fallos_lista:
            self.fallos_listbox.addItem("(sin fallos registrados)")
        for i, fallo in enumerate(self.fallos_lista, 1):
            self.fallos_listbox.addItem(f"{i}. {self._texto_fallo(fallo)}")
        self.fallos_listbox.scrollToBottom()

    @staticmethod
    def _texto_fallo(fallo):
        """'09/11/2026 02:30 PM · Ana — Se despegó' (o el texto tal cual si es un fallo viejo)."""
        if not isinstance(fallo, dict):
            return str(fallo)
        cuando = f"{fallo.get('fecha', '')} {fallo.get('hora', '')}".strip()
        quien = fallo.get('operador', '')
        encabezado = " · ".join(parte for parte in (cuando, quien) if parte)
        descripcion = fallo.get('descripcion', '')
        return f"{encabezado} — {descripcion}" if encabezado else descripcion
