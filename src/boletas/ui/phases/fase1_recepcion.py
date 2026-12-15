"""Fase 1: Recepción.

Registra los datos del usuario y de la pieza. Tiene lógica propia:

- Autocompleta los datos del usuario a partir de la cuenta o el carné
  (historial o AD). En NOMBRE DEL USUARIO también se puede escribir el correo
  o el carné: se pasan a su campo, se autocompleta todo y el nombre se
  sustituye por el nombre real del estudiante.
- Autocompleta el nombre de la pieza con el carné.
- Persona autorizada a recoger: nombre e identificación (carné o cédula) aparte.
  Con un carné, el nombre se busca igual que el del usuario (boletas anteriores o AD).
- Habilita campos de detalle según el "Uso" y el "Material" seleccionados.
- Con el uso «Curso», ofrece los cursos de la carrera del usuario (`cursos.py`).
- Ofrece los colores disponibles del material elegido (`config.COLORES_POR_MATERIAL`).
  El curso y el color se pueden escribir aunque no estén en la lista.
- Material, resolución y relleno se pueden tomar de PrusaSlicer (botón
  «Desde PrusaSlicer…», ver `ui/importar_slicer.py`). El mismo botón llena
  también los gramos, el tiempo y el tipo de impresora de la Revisión a partir del G-code.
"""

from ... import catalogo, config, cursos
from ...directorio_ad import es_carne, es_correo, es_cuenta, normalizar_cuenta
from ...repositorio_base import nombre_pieza
from ..componentes import texto
from ..desplegable import DesplegableFiltrable
from ..enlaces import al_perder_foco, enlazar_combo
from ..importar_slicer import fila_prusaslicer
from ..variables import Variable
from .base import PhaseSection, PATRON_ENTERO, PATRON_TELEFONO


class Phase1Recepcion(PhaseSection):
    index = 0

    def build_widgets(self, frame):
        # Último valor buscado por campo ('Carné'/'Cuenta'): solo se busca si cambia.
        self._buscado = {}
        # Valores que puso el autocompletado (se pueden reemplazar o borrar al
        # cambiar de usuario; lo escrito a mano después no se toca).
        self._autollenados = {}
        # Lo que se escribió en NOMBRE DEL USUARIO si era un correo o un carné:
        # mientras siga ahí, el autocompletado lo puede reemplazar por el nombre.
        self._nombre_provisional = None
        # Carné con el que se generó el nombre del archivo y el nombre generado:
        # solo se vuelve a generar si cambia el carné, y al guardar una boleta
        # nueva solo se recalcula si el operador no lo cambió a mano.
        self._carne_del_nombre = None
        self._nombre_generado = None
        # Identificación ya buscada y nombre que puso esa búsqueda (ver `_on_autorizado_changed`).
        self._autorizado_buscado = ''
        self._autorizado_autollenado = None

        self.operator_row()

        row = self.new_row()
        nombre_entry = self.field(row, 0, 'Nombre_Usuario', "NOMBRE DEL USUARIO",
                                  "Carné o correo", colspan=3)
        al_perder_foco(nombre_entry, self._on_nombre_changed)
        nombre_entry.returnPressed.connect(self._on_nombre_changed)

        # CUENTA y CARNÉ autocompletan los datos del usuario (historial o AD).
        row = self.new_row()
        cuenta_entry = self.field(row, 0, 'Cuenta', "CUENTA", config.AD_DOMINIO_CORREO)
        al_perder_foco(cuenta_entry, lambda: self._autocompletar_usuario('Cuenta'))
        self.field(row, 2, 'Carrera', "CARRERA")

        row = self.new_row()
        carne_entry = self.field(row, 0, 'Carné', "CARNÉ")
        al_perder_foco(carne_entry, self._on_carne_changed)
        self.restringir(self.field(row, 2, 'Teléfono', "TELÉFONO"), PATRON_TELEFONO)

        # USO: opciones a la izquierda y el detalle (curso/evento) a la derecha.
        row = self.new_row()
        self.label(row, 0, "USO", "1 = Prioridad más alta\nCurso y Evento tienen\nla misma prioridad")
        opciones = self.cell(row, 1)
        self.radio_group(opciones, 'Uso', catalogo.opciones_uso(), per_row=1,
                         command=self._on_uso_selected, item_width=220)
        self.label(row, 2, "INDICAR", "Curso / Evento")
        self.vars['Uso_Detalle'] = Variable()
        self.uso_detalle_combo = self.poner(DesplegableFiltrable(), row, 3)
        enlazar_combo(self.uso_detalle_combo, self.vars['Uso_Detalle'])
        self.vars['Carrera'].observar(self._actualizar_cursos)
        self._on_uso_selected()

        row = self.new_row()
        self.field(row, 0, 'Nombre_Pieza', "ARCHIVO", "Boleta-carné-n.º de impresión")
        self.field(row, 2, 'Observaciones_Usuario', "OBSERVACIONES\nDEL USUARIO")

        row = self.new_row()
        self.label(row, 0, "CANTIDAD DE COPIAS", "Digita 0 si es solo la original")
        copias = self.restringir(self.entry('Cantidad_Copias', ancho=80), PATRON_ENTERO)
        self.poner(copias, row, 1, estirar=False)

        # MATERIAL: opciones en una línea + campo "Otro".
        row = self.new_row()
        self.label(row, 0, "MATERIAL", "sujeto a disponibilidad")
        materiales = self.cell(row, 1, colspan=3)
        self.radio_group(materiales, 'Material', config.MATERIAL_OPTIONS,
                         command=self._on_material_selected, item_width=60)
        self.material_detalle_entry = self.entry('Material_Otro_Detalle', ancho=170, estado='disabled')
        self.material_detalle_entry.setPlaceholderText("¿Cuál?")
        materiales.poner(self.material_detalle_entry, columna=len(config.MATERIAL_OPTIONS))

        # COLOR: debajo del material, con los colores disponibles de ese material.
        row = self.new_row()
        self.label(row, 0, "COLOR DEL\nFILAMENTO", "Según el material")
        self.vars['Color_Filamento'] = Variable()
        self.color_combo = DesplegableFiltrable()
        self.color_combo.setFixedWidth(220)
        enlazar_combo(self.color_combo, self.vars['Color_Filamento'])
        self._estado_color('disabled')
        self.poner(self.color_combo, row, 1, estirar=False)
        # Aviso cuando el material elegido no tiene ningún color disponible.
        self.color_aviso = texto("", "alerta", ajustar=True)
        self.poner(self.color_aviso, row, 2, colspan=2)

        # RESOLUCIÓN | RELLENO lado a lado, como en la boleta.
        row = self.new_row()
        self.label(row, 0, "RESOLUCIÓN", "Grosor de capa en el eje Z\nMás pequeño = acabado más\nfino y más tiempo")
        self.radio_group(self.cell(row, 1), 'Resolucion', config.RESOLUCION_OPTIONS,
                         per_row=3, default=config.RESOLUCION_DEFAULT, item_width=60)
        self.label(row, 2, "RELLENO (%)", "Mayor porcentaje = piezas\nmás resistentes y más tiempo")
        self.radio_group(self.cell(row, 3), 'Relleno', config.RELLENO_OPTIONS,
                         per_row=7, default=config.RELLENO_DEFAULT, item_width=46)

        # Llena también los gramos y el tiempo de la Revisión (Fase 2).
        fila_prusaslicer(self, 'Uso_Material_g', 'Tiempo_Impresion_HHMM', parametros=True)

        row = self.new_row()
        identificacion = self.field(row, 0, 'Autoriza_Identificacion', "AUTORIZA A RECOGER",
                                    "Carné o cédula (con el carné\nse busca el nombre)")
        al_perder_foco(identificacion, self._on_autorizado_changed)
        identificacion.returnPressed.connect(self._on_autorizado_changed)
        self.field(row, 2, 'Autoriza_Recoger', "NOMBRE DEL\nAUTORIZADO")

    def on_populate(self, boleta_data):
        # Restaura el estado (habilitado/deshabilitado) de los campos de detalle
        # sin borrar el color guardado aunque ya no esté disponible.
        self._on_uso_selected()
        self._set_enabled(self.material_detalle_entry, 'Material_Otro_Detalle',
                          self.vars['Material'].get() == config.MATERIAL_OTRO)
        self._actualizar_colores(limpiar=False)
        # Los datos guardados del usuario se tratan como autocompletados: si se
        # cambia el carné o la cuenta por los de otra persona, se reemplazan.
        self._buscado = {llave: self.vars[llave].get().strip() for llave in ('Carné', 'Cuenta')}
        self._autollenados = {c: self.vars[c].get().strip() for c in config.CAMPOS_DATOS_USUARIO
                              if self.vars[c].get().strip()}
        # El nombre del archivo guardado se respeta mientras no cambie el carné.
        self._carne_del_nombre = self.vars['Carné'].get().strip()
        self._nombre_generado = None
        self._autorizado_buscado = self.vars['Autoriza_Identificacion'].get().strip()
        self._autorizado_autollenado = None

    def on_valores_externos(self, claves):
        # El material llegó desde PrusaSlicer: igual que si se hubiera elegido a mano.
        if 'Material' in claves:
            self._on_material_selected()

    # --- Callbacks propios de la fase -------------------------------------
    def _on_uso_selected(self):
        self._set_enabled(self.uso_detalle_combo, 'Uso_Detalle',
                          self.vars['Uso'].get() in catalogo.usos_con_detalle())
        self._actualizar_cursos()

    def _actualizar_cursos(self):
        """En INDICAR, los cursos de la carrera si el uso es un curso; si no, se escribe a mano."""
        es_curso = self.uso_detalle_combo.isEnabled() and catalogo.es_uso_curso(self.vars['Uso'].get())
        self.uso_detalle_combo.poner_opciones(cursos.cursos_de(self.vars['Carrera'].get()) if es_curso else [])
        self.uso_detalle_combo.lineEdit().setPlaceholderText("Elija o escriba el curso" if es_curso else "")

    def _on_material_selected(self):
        self._set_enabled(self.material_detalle_entry, 'Material_Otro_Detalle',
                          self.vars['Material'].get() == config.MATERIAL_OTRO)
        self._actualizar_colores(limpiar=True)

    def _actualizar_colores(self, limpiar):
        """Carga en la lista los colores disponibles del material elegido.

        Si el material no tiene colores configurados (p. ej. "Otro"), el color
        se escribe a mano. Con `limpiar`, se borra un color que no corresponde
        al material nuevo.
        """
        material = self.vars['Material'].get()
        color = self.vars['Color_Filamento']
        self.color_aviso.setText("")
        if not material:
            self._estado_color('disabled')
            return
        if not catalogo.material_tiene_colores(material):
            self._estado_color('normal')
            return
        colores = catalogo.colores_disponibles(material)
        self._estado_color('normal', colores)
        if limpiar and color.get() not in colores:
            color.set(colores[0] if len(colores) == 1 else '')
        if not colores:
            # Sin este aviso la lista queda vacía y no se entiende por qué no se puede avanzar.
            self.color_aviso.setText(
                f"No hay colores disponibles de {material}. Elija otro material, escriba el color o "
                "marque uno como disponible en ⚙ Configuración > Colores.")

    def _estado_color(self, estado, colores=()):
        """'disabled' (sin material) o 'normal' (se elige de `colores` o se escribe a mano)."""
        self.color_combo.poner_opciones(colores)
        self.color_combo.setEnabled(estado != 'disabled')
        self.color_combo.lineEdit().setPlaceholderText(
            "Elija el material" if estado == 'disabled'
            else "Elija o escriba el color" if colores else "Escriba el color")

    def _set_enabled(self, entry, key, enabled):
        if not enabled:
            self.vars[key].set('')
        entry.setEnabled(enabled)

    # --- Autocompletado del usuario ---------------------------------------
    def _on_nombre_changed(self):
        """Si en el nombre se escribió un correo, una cuenta o un carné, se usa para autocompletar.

        Los correos se asumen de `config.AD_DOMINIO_CORREO`, así que basta con el
        usuario (p. ej. "chrodriguez"). Como una sola palabra también puede ser
        un nombre, en ese caso solo se reemplaza si la cuenta existe.
        """
        texto_nombre = self.vars['Nombre_Usuario'].get().strip()
        if es_carne(texto_nombre):
            campo, valor = 'Carné', texto_nombre
        elif es_correo(texto_nombre):
            campo, valor = 'Cuenta', normalizar_cuenta(texto_nombre)
        elif es_cuenta(texto_nombre):
            self._probar_cuenta_en_nombre(texto_nombre)
            return
        else:
            return  # Es un nombre: se deja tal cual.
        self._nombre_provisional = texto_nombre
        self.vars[campo].set(valor)
        if campo == 'Carné':
            self._update_part_name()
        self._autocompletar_usuario(campo, forzar=True)

    def _probar_cuenta_en_nombre(self, texto_nombre):
        """Busca `texto_nombre` como cuenta; si existe, la usa. Si no, se queda como nombre."""
        cuenta = normalizar_cuenta(texto_nombre)
        usuarios = self.form.parent_app.usuarios

        def aplicar(datos):
            # Se descarta si el operador cambió el nombre mientras se buscaba.
            if not datos or self.vars['Nombre_Usuario'].get().strip() != texto_nombre:
                return
            self.vars['Cuenta'].set(cuenta)
            self._buscado['Cuenta'] = cuenta
            self._nombre_provisional = texto_nombre
            self._llenar_datos_usuario(datos, 'Cuenta')

        datos = usuarios.datos_desde_historial('Cuenta', cuenta)
        if datos:
            aplicar(datos)
        else:
            self.form.en_segundo_plano(lambda: usuarios.datos_desde_directorio('Cuenta', cuenta), aplicar)

    def _on_carne_changed(self):
        self._update_part_name()
        self._autocompletar_usuario('Carné')

    def _autocompletar_usuario(self, campo, forzar=False):
        """Llena nombre, cuenta, carrera, carné y teléfono a partir de la cuenta o el carné.

        Primero busca en las boletas anteriores del usuario; si no tiene, lo
        consulta en el AD (en segundo plano). Solo se busca cuando el valor
        cambió. Los datos encontrados **reemplazan** a los que había (así, si se
        escribió el carné de otra persona, basta con corregirlo); lo que el
        usuario nuevo no tenga se borra si venía de un autocompletado anterior.
        """
        valor = self.vars[campo].get().strip()
        if campo == 'Cuenta' and valor:
            valor = normalizar_cuenta(valor)  # Del correo solo se guarda el usuario.
            self.vars['Cuenta'].set(valor)
        if not valor or (self._buscado.get(campo) == valor and not forzar):
            return
        self._buscado[campo] = valor

        usuarios = self.form.parent_app.usuarios
        datos = usuarios.datos_desde_historial(campo, valor)
        if datos:
            self._llenar_datos_usuario(datos, campo)
            return

        def aplicar(datos_ad):
            # Se descarta si el operador cambió el campo mientras se consultaba el AD.
            if self.vars[campo].get().strip() != valor:
                return
            if datos_ad:
                self._llenar_datos_usuario(datos_ad, campo)
            else:
                # Usuario no encontrado: no se dejan los datos de la persona anterior.
                self._limpiar_autollenados(campo)
                self._descartar_nombre_provisional()

        self.form.en_segundo_plano(lambda: usuarios.datos_desde_directorio(campo, valor), aplicar)

    def _es_nombre_provisional(self):
        actual = self.vars['Nombre_Usuario'].get().strip()
        return self._nombre_provisional is not None and actual == self._nombre_provisional

    def _llenar_datos_usuario(self, datos, origen):
        """Reemplaza los datos del usuario por `datos` (menos el campo con el que se buscó)."""
        self._limpiar_autollenados(origen, excepto=datos)
        for campo in config.CAMPOS_DATOS_USUARIO:
            if campo != origen and datos.get(campo):
                self.vars[campo].set(datos[campo])
        self._autollenados = {c: datos[c] for c in config.CAMPOS_DATOS_USUARIO if c != origen and datos.get(c)}
        # La otra llave (cuenta/carné) ya corresponde a este usuario: no hace falta buscarla.
        for llave in ('Carné', 'Cuenta'):
            self._buscado[llave] = self.vars[llave].get().strip()
        self._nombre_provisional = None
        self._update_part_name()

    def _limpiar_autollenados(self, origen, excepto=None):
        """Borra los campos que siguen con un valor autocompletado antes (no los escritos a mano)."""
        excepto = excepto or {}
        for campo, valor in self._autollenados.items():
            if campo != origen and not excepto.get(campo) and self.vars[campo].get().strip() == valor:
                self.vars[campo].set('')
        self._autollenados = {}

    def _descartar_nombre_provisional(self):
        """Si el nombre sigue siendo el correo/carné escrito (no se encontró al usuario), se borra."""
        if self._es_nombre_provisional():
            self.vars['Nombre_Usuario'].set('')
        self._nombre_provisional = None

    # --- Persona autorizada a recoger ---------------------------------------
    def _on_autorizado_changed(self):
        """Con un carné, pone el nombre del autorizado (boletas anteriores o AD).

        Una cédula con guiones no se busca; sin guiones puede parecer un carné,
        y si no existe no pasa nada. Nunca se pisa un nombre escrito a mano.
        """
        identificacion = self.vars['Autoriza_Identificacion'].get().strip()
        if identificacion == self._autorizado_buscado:
            return
        self._autorizado_buscado = identificacion
        nombre = self.vars['Autoriza_Recoger']
        if self._autorizado_autollenado and nombre.get() == self._autorizado_autollenado:
            nombre.set('')  # Era el nombre de la identificación anterior.
        self._autorizado_autollenado = None
        if not es_carne(identificacion):
            return

        def aplicar(datos):
            # Se descarta si mientras tanto se cambió la identificación o se escribió el nombre.
            if (datos and datos.get('Nombre_Usuario') and not nombre.get().strip()
                    and self.vars['Autoriza_Identificacion'].get().strip() == identificacion):
                self._autorizado_autollenado = datos['Nombre_Usuario']
                nombre.set(datos['Nombre_Usuario'])

        usuarios = self.form.parent_app.usuarios
        datos = usuarios.datos_desde_historial('Carné', identificacion)
        if datos and datos.get('Nombre_Usuario'):
            aplicar(datos)
        else:
            self.form.en_segundo_plano(lambda: usuarios.datos_desde_directorio('Carné', identificacion), aplicar)

    # --- Nombre del archivo ------------------------------------------------
    def _nombre_archivo(self, boleta_id):
        """'NNN-carné-NN' (ver `nombre_pieza`), o None sin carné."""
        carne = self.vars['Carné'].get().strip()
        if not carne:
            return None
        numero = self.form.parent_app.numero_impresion(carne, boleta_id)
        return nombre_pieza(boleta_id, carne, numero)

    def _update_part_name(self, forzar=False):
        """Genera el nombre del archivo cuando cambia el carné (o está vacío).

        Si el carné es el mismo con el que ya se generó (o el de la boleta
        guardada), no se toca: así no se pierde un nombre escrito a mano solo
        por pasar por el campo CARNÉ. `forzar` lo regenera siempre.
        """
        carne = self.vars['Carné'].get().strip()
        if not forzar and carne == self._carne_del_nombre and self.vars['Nombre_Pieza'].get().strip():
            return
        nombre = self._nombre_archivo(self.form.numero)
        if nombre:
            self.vars['Nombre_Pieza'].set(nombre)
            self._carne_del_nombre = carne
            self._nombre_generado = nombre

    def on_collect(self, form_data):
        # En una boleta nueva, si el nombre del archivo es el generado, se envía
        # vacío para que el repositorio lo genere al guardar: el número de la
        # boleta es el reservado, pero el n.º de impresión del usuario puede
        # cambiar si otra PC guardó entretanto una boleta suya con un número
        # menor. Un nombre escrito a mano se respeta.
        generado = self.vars['Nombre_Pieza'].get().strip() == (self._nombre_generado or '')
        if self.form.boleta_id is None and generado:
            form_data['Nombre_Pieza'] = ''
