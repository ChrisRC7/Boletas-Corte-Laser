"""Ventana de Configuración: edita los ajustes de `config.py` sin recompilar.

Muestra los valores editables (`ajustes.EDITABLES`) en pestañas, los valida
con `ajustes.validar` y los guarda con `ajustes.guardar` en
`configuracion.json`. No contiene reglas de negocio: solo convierte lo que se
escribe en los widgets a valores de Python.

Los cambios se aplican a las boletas que se abran después de guardar. El
cambio del archivo de la base de datos requiere reiniciar la aplicación.

Con servidor, los ajustes compartidos (`configuracion_compartida.COMPARTIDOS`,
marcados con 🔒) se guardan en la Jetson para todas las PCs y piden la
contraseña de la configuración; lo propio de esta PC se guarda en su JSON.
"""

from PySide6.QtWidgets import (QCheckBox, QFrame, QGridLayout, QHBoxLayout, QLineEdit, QScrollArea,
                               QTabWidget, QWidget)

from .. import ajustes, config
from ..conexion_segura import direccion_valida, mismo_servidor
from ..configuracion_compartida import COMPARTIDOS
from ..repositorio_base import ContrasenaRechazada, ErrorDatos
from . import dialogos, theme
from .arranque import MENSAJE_DIRECCION
from .actualizar import boton_actualizar
from .colores_por_material import ColoresPorMaterial
from .componentes import Ventana, barra_botones, boton, encabezado, texto
from .tabla_editable import TablaEditable

COLOR = theme.color_fase(0)
CANDADO = "🔒"


def _lista_texto(valores):
    return ", ".join(str(v) for v in valores)


def _lista_desde_texto(texto_lista, convertir=str):
    return [convertir(parte.strip()) for parte in texto_lista.split(",") if parte.strip()]


def _numero(texto_numero):
    """'50' -> 50, '2.5' -> 2.5 (los enteros se guardan como enteros)."""
    valor = float(texto_numero.strip().replace(",", "."))
    return int(valor) if valor.is_integer() else valor


class ConfigWindow(Ventana):

    def __init__(self, parent_app, al_guardar=None):
        super().__init__(parent_app, "Configuración", 900, 680, min_ancho=760, min_alto=480)
        self.parent_app = parent_app
        self.al_guardar = al_guardar
        self.campos = {}  # nombre -> widget de los campos sencillos (QLineEdit o QCheckBox)
        self.pestanas = None
        # Con servidor: los ajustes compartidos vienen de la Jetson (se leen de nuevo al abrir).
        self.compartida = bool(getattr(parent_app.repo, 'comparte_configuracion', False))
        aviso = parent_app.sincronizar_configuracion() if self.compartida else None

        cabecera, fila = encabezado("CONFIGURACIÓN", COLOR)
        if self.compartida:
            fila.addWidget(texto(f"{CANDADO} = compartido con todas las PCs (se guarda en la Jetson y pide la "
                                 "contraseña de la configuración). Lo demás es solo de esta PC.", ajustar=True))
        else:
            fila.addWidget(texto("Los cambios se aplican a las boletas que abra después de guardar."))
        self.layout_principal.addWidget(cabecera)

        self._zona = QWidget()
        self._zona.setObjectName("fondo")
        self._zona_layout = QGridLayout(self._zona)
        self._zona_layout.setContentsMargins(14, 12, 14, 12)
        self.layout_principal.addWidget(self._zona, 1)

        # Restaurar borra lo guardado: rojo sin relleno, lejos de Guardar.
        barra, botones = barra_botones()
        botones.addWidget(boton("Restaurar valores por defecto…", self._restaurar, "delicado"))
        if self.compartida:
            botones.addWidget(boton(f"{CANDADO} Cambiar contraseña…", self._cambiar_contrasena))
        botones.addStretch(1)
        botones.addWidget(boton("Cancelar", self.close, ancho=100))
        botones.addWidget(boton("💾  Guardar configuración", self._guardar, "primario", "exito"))
        self.layout_principal.addWidget(barra)

        self._construir(ajustes.valores_actuales())
        if aviso:
            dialogos.aviso(self, "Configuración", aviso)

    # --- Construcción -------------------------------------------------------
    def _construir(self, valores):
        """(Re)crea las pestañas con `valores` (también tras restaurar los valores por defecto)."""
        if self.pestanas is not None:
            self.pestanas.deleteLater()
        self.campos = {}
        self.pestanas = QTabWidget()
        theme.marcar(self.pestanas, color=COLOR)
        self._zona_layout.addWidget(self.pestanas, 0, 0)
        candado = f"{CANDADO} " if self.compartida else ""
        self._pestana_general(self._pagina("General"), valores)
        self._pestana_opciones(self._pagina(candado + "Opciones"), valores)
        self._pestana_usos(self._pagina(candado + "Usos"), valores)
        self._pestana_impresoras(self._pagina(candado + "Impresoras"), valores)
        self._pestana_colores(self._pagina(candado + "Colores"), valores)
        # Al volver a Impresoras o Colores, las listas reflejan los tipos y materiales escritos.
        self.pestanas.currentChanged.connect(lambda _i: self._al_cambiar_pestana())

    def _pagina(self, nombre):
        """Pestaña con desplazamiento; devuelve su cuadrícula (etiqueta | campo)."""
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setFrameShape(QFrame.NoFrame)
        pagina = QWidget()
        pagina.setObjectName("pagina")
        grid = QGridLayout(pagina)
        grid.setContentsMargins(18, 14, 18, 14)
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(4)
        grid.setColumnStretch(1, 1)
        grid.setRowStretch(99, 1)
        area.setWidget(pagina)
        self.pestanas.addTab(area, nombre)
        return grid

    def _fila(self, grid, fila, nombre, titulo, valor, ayuda=None):
        """Etiqueta + campo de texto guardado en self.campos[nombre] (🔒 si es compartido)."""
        if self.compartida and nombre in COMPARTIDOS:
            titulo = f"{CANDADO} {titulo}"
        grid.addWidget(texto(titulo, "etiquetaCampo"), fila, 0)
        self.campos[nombre] = QLineEdit(str(valor))
        grid.addWidget(self.campos[nombre], fila, 1)
        if ayuda:
            grid.addWidget(texto(ayuda, "ayuda", ajustar=True), fila + 1, 1)
        grid.setRowMinimumHeight(fila + 1, 14)

    @staticmethod
    def _nota(grid, fila, contenido):
        grid.addWidget(texto(contenido, "nota", ajustar=True), fila, 0, 1, 2)

    def _pestana_general(self, p, v):
        self._fila(p, 0, 'SERVIDOR_URL', "Servidor de boletas", v['SERVIDOR_URL'],
                   "Dirección del servidor de la Jetson, p. ej. https://<IP de la Jetson>:8765. Todas las PCs "
                   "deben usar el mismo. Vacío = usar el archivo de abajo. Si la cambia, reinicie la aplicación.")
        self._fila(p, 2, 'SERVIDOR_CLAVE', "Clave del servidor", v['SERVIDOR_CLAVE'],
                   "La misma que tiene el servidor (vacío si no tiene). Se guarda cifrada: solo esta "
                   "cuenta de Windows en esta PC la puede leer.")
        self.campos['SERVIDOR_CLAVE'].setEchoMode(QLineEdit.EchoMode.Password)
        self._fila(p, 4, 'DB_FILE', "Base de datos (sin servidor)", v['DB_FILE'],
                   "Archivo SQLite que se usa cuando no hay servidor. Si la cambia, reinicie la aplicación.")
        self._fila(p, 6, 'PRECIO_POR_GRAMO', "Precio por gramo (₡)", v['PRECIO_POR_GRAMO'])
        self._fila(p, 8, 'GRAMOS_POR_ROLLO', "Gramos por rollo", v['GRAMOS_POR_ROLLO'],
                   "Material que trae un rollo de filamento (se usa para el orden de impresión).")
        self._fila(p, 10, 'AD_DOMINIO_CORREO', "Dominio de los correos", v['AD_DOMINIO_CORREO'])
        self._fila(p, 12, 'AD_TIMEOUT_SEGUNDOS', "Espera máxima del AD (s)", v['AD_TIMEOUT_SEGUNDOS'])
        self._fila(p, 14, 'PRUSASLICER_RUTA', "PrusaSlicer (consola)", v['PRUSASLICER_RUTA'],
                   "Ruta de prusa-slicer-console.exe. Vacío = buscarlo en Archivos de programa.")
        self._fila(p, 16, 'PRUSASLICER_PERFIL', "Perfil para STL (.ini)", v['PRUSASLICER_PERFIL'],
                   "PrusaSlicer > Archivo > Exportar > Exportar configuración. "
                   "Los .3mf y G-code no lo necesitan.")
        self._fila(p, 18, 'PRUSASLICER_TIMEOUT_SEGUNDOS', "Espera máxima del slicer (s)",
                   v['PRUSASLICER_TIMEOUT_SEGUNDOS'])
        self._fila(p, 20, 'DENSIDAD_FILAMENTO', "Densidad del filamento (g/cm³)", v['DENSIDAD_FILAMENTO'],
                   "Solo si el perfil de PrusaSlicer no la trae y reporta 0 g.")
        self._fila_version(p, 22)

    def _fila_version(self, grid, fila):
        """Versión instalada + botón para buscar actualizaciones (solo al pulsarlo)."""
        grid.setRowMinimumHeight(fila, 12)
        grid.addWidget(texto("Versión de la aplicación", "etiquetaCampo"), fila + 1, 0)
        zona = QWidget()
        caja = QHBoxLayout(zona)
        caja.setContentsMargins(0, 0, 0, 0)
        caja.addWidget(texto(config.VERSION_APP))
        caja.addSpacing(12)
        caja.addWidget(boton_actualizar(self, self.parent_app))
        caja.addStretch(1)
        grid.addWidget(zona, fila + 1, 1)
        grid.addWidget(texto("Busca en GitHub si hay una versión nueva y pregunta antes de instalarla. "
                             "La aplicación nunca busca actualizaciones por su cuenta.", "ayuda", ajustar=True),
                       fila + 2, 1)

    def _pestana_opciones(self, p, v):
        self._nota(p, 0, "Escriba las opciones separadas por comas, en el orden en que se muestran.")
        self._fila(p, 1, 'MATERIAL_OPTIONS', "Materiales", _lista_texto(v['MATERIAL_OPTIONS']),
                   f"«{config.MATERIAL_OTRO}» habilita un campo para escribir otro material.")
        self._fila(p, 3, 'RESOLUCION_OPTIONS', "Resoluciones (mm)", _lista_texto(v['RESOLUCION_OPTIONS']))
        self._fila(p, 5, 'RESOLUCION_DEFAULT', "Resolución por defecto", v['RESOLUCION_DEFAULT'])
        self._fila(p, 7, 'RELLENO_OPTIONS', "Rellenos (%)", _lista_texto(v['RELLENO_OPTIONS']))
        self._fila(p, 9, 'RELLENO_DEFAULT', "Relleno por defecto", v['RELLENO_DEFAULT'])
        self._fila(p, 11, 'CONFIRMACION_OPTIONS', "Confirmación del usuario",
                   _lista_texto(v['CONFIRMACION_OPTIONS']), "Opciones de la Fase 3 (Impresión).")
        # En una tabla y no separados por comas: un motivo puede llevar comas.
        self._nota(p, 13, "Motivos que se ofrecen al pulsar «Regresar a Impresión». "
                          f"«{config.MOTIVO_OTRO}» se añade siempre al final. El estudiante ve el motivo en el portal.")
        self.tabla_motivos = TablaEditable([
            {"clave": "motivo", "titulo": "Motivo de reimpresión", "tipo": "texto", "ancho": 380},
        ], [{"motivo": motivo} for motivo in v['MOTIVOS_REIMPRESION']], COLOR)
        p.addWidget(self.tabla_motivos, 14, 0, 1, 2)

    def _pestana_usos(self, p, v):
        self._nota(p, 0, "Prioridad: menor número = se imprime antes. «Pide detalle» habilita el campo "
                         "«Indicar» (curso o evento).")
        self.tabla_usos = TablaEditable([
            {"clave": "nombre", "titulo": "Uso", "tipo": "texto", "ancho": 280},
            {"clave": "prioridad", "titulo": "Prioridad", "tipo": "entero", "ancho": 90},
            {"clave": "detalle", "titulo": "Pide detalle", "tipo": "bool", "ancho": 100, "defecto": False},
        ], v['USOS'], COLOR)
        p.addWidget(self.tabla_usos, 1, 0, 1, 2)
        p.setRowMinimumHeight(2, 12)
        self._fila(p, 3, 'PRIORIDAD_POR_DEFECTO', "Prioridad sin uso", v['PRIORIDAD_POR_DEFECTO'],
                   "Para boletas cuyo uso no está en la lista.")

    def _pestana_impresoras(self, p, v):
        casilla = QCheckBox("Distinguir tipos de impresora (se pide en la Revisión y se muestra en la Impresión)")
        casilla.setChecked(bool(v['USAR_TIPO_IMPRESORA']))
        theme.marcar(casilla, color=COLOR)
        self.campos['USAR_TIPO_IMPRESORA'] = casilla
        p.addWidget(casilla, 0, 0, 1, 2)
        self._nota(p, 1, "Tipos (modelos) y sus dimensiones de impresión en milímetros, que se muestran en la "
                         f"Revisión. Allí se añade la opción «{config.TIPO_IMPRESORA_CUALQUIERA}».")
        filas = []
        for tipo in v['TIPOS_IMPRESORA']:
            x, y, z = v['DIMENSIONES_IMPRESORA'].get(tipo) or ("", "", "")
            filas.append({"tipo": tipo, "x": x, "y": y, "z": z})
        medida = {"tipo": "entero", "ancho": 90, "opcional": True}
        self.tabla_tipos = TablaEditable([
            {"clave": "tipo", "titulo": "Tipo", "tipo": "texto", "ancho": 200},
            dict(medida, clave="x", titulo="Ancho (X)"),
            dict(medida, clave="y", titulo="Fondo (Y)"),
            dict(medida, clave="z", titulo="Alto (Z)"),
        ], filas, COLOR)
        p.addWidget(self.tabla_tipos, 2, 0, 1, 2)
        p.setRowMinimumHeight(3, 12)
        self._nota(p, 4, "«Activa» desmarcada saca la impresora de la Fase 3 y del orden de impresión "
                         "(p. ej. si está en mantenimiento).")
        self.tabla_impresoras = TablaEditable([
            {"clave": "numero", "titulo": "Número", "tipo": "entero", "ancho": 80},
            {"clave": "tipo", "titulo": "Tipo", "tipo": "opcion", "ancho": 200, "opciones": self._tipos_escritos},
            {"clave": "activa", "titulo": "Activa", "tipo": "bool", "ancho": 70},
        ], v['IMPRESORAS'], COLOR)
        p.addWidget(self.tabla_impresoras, 5, 0, 1, 2)

    def _pestana_colores(self, p, v):
        self._nota(p, 0, "Colores que se ofrecen en la Recepción según el material. Desmarque «Disponible» "
                         "cuando se acabe un color; pulse un material para ver sus colores. Un material sin colores permite escribir el color a mano.")
        self.colores = ColoresPorMaterial(v['COLORES_POR_MATERIAL'], self._materiales_escritos, COLOR)
        p.addWidget(self.colores, 1, 0, 1, 2)

    # --- Opciones dependientes de otras pestañas ---------------------------
    def _tipos_escritos(self):
        return self.tabla_tipos.escritos("tipo")

    def _materiales_escritos(self):
        campo = self.campos.get('MATERIAL_OPTIONS')
        return _lista_desde_texto(campo.text()) if campo is not None else []

    def _al_cambiar_pestana(self):
        self.tabla_impresoras.actualizar_opciones()
        self.colores.actualizar()

    # --- Guardar / restaurar -----------------------------------------------
    def _recolectar(self):
        """Convierte lo escrito en valores. Lanza ValueError con un mensaje legible."""
        c = {nombre: (w.isChecked() if isinstance(w, QCheckBox) else w.text())
             for nombre, w in self.campos.items()}
        try:
            valores = {
                'DB_FILE': c['DB_FILE'].strip().strip('"'),
                'SERVIDOR_URL': c['SERVIDOR_URL'].strip().rstrip('/'),
                'SERVIDOR_CLAVE': c['SERVIDOR_CLAVE'].strip(),
                'AD_DOMINIO_CORREO': c['AD_DOMINIO_CORREO'].strip(),
                'AD_TIMEOUT_SEGUNDOS': int(_numero(c['AD_TIMEOUT_SEGUNDOS'])),
                'PRECIO_POR_GRAMO': _numero(c['PRECIO_POR_GRAMO']),
                'GRAMOS_POR_ROLLO': _numero(c['GRAMOS_POR_ROLLO']),
                'PRUSASLICER_RUTA': c['PRUSASLICER_RUTA'].strip().strip('"'),
                'PRUSASLICER_PERFIL': c['PRUSASLICER_PERFIL'].strip().strip('"'),
                'PRUSASLICER_TIMEOUT_SEGUNDOS': int(_numero(c['PRUSASLICER_TIMEOUT_SEGUNDOS'])),
                'DENSIDAD_FILAMENTO': float(_numero(c['DENSIDAD_FILAMENTO'])),
                'PRIORIDAD_POR_DEFECTO': int(_numero(c['PRIORIDAD_POR_DEFECTO'])),
                'MATERIAL_OPTIONS': _lista_desde_texto(c['MATERIAL_OPTIONS']),
                'RESOLUCION_OPTIONS': _lista_desde_texto(c['RESOLUCION_OPTIONS'], _numero),
                'RESOLUCION_DEFAULT': str(_numero(c['RESOLUCION_DEFAULT'])),
                'RELLENO_OPTIONS': _lista_desde_texto(c['RELLENO_OPTIONS'], lambda t: int(_numero(t))),
                'RELLENO_DEFAULT': str(int(_numero(c['RELLENO_DEFAULT']))),
                'CONFIRMACION_OPTIONS': _lista_desde_texto(c['CONFIRMACION_OPTIONS']),
                'USAR_TIPO_IMPRESORA': bool(c['USAR_TIPO_IMPRESORA']),
            }
        except ValueError:
            raise ValueError("Revise los números: hay un valor numérico que no es válido.") from None

        try:
            valores['MOTIVOS_REIMPRESION'] = [fila['motivo'] for fila in self.tabla_motivos.valores()]
        except ValueError as error:
            raise ValueError(f"Opciones — {error}") from None
        try:
            valores['USOS'] = self.tabla_usos.valores()
        except ValueError as error:
            raise ValueError(f"Usos — {error}") from None
        try:
            tipos = self.tabla_tipos.valores()
            valores['TIPOS_IMPRESORA'] = [fila['tipo'] for fila in tipos]
            valores['DIMENSIONES_IMPRESORA'] = {}
            for fila in tipos:
                medidas = [fila[eje] for eje in ("x", "y", "z")]
                if medidas == [None, None, None]:
                    continue
                if any(medida is None or medida <= 0 for medida in medidas):
                    raise ValueError(f"las dimensiones de «{fila['tipo']}» deben ser tres números mayores que 0 "
                                     "(o las tres vacías).")
                valores['DIMENSIONES_IMPRESORA'][fila['tipo']] = medidas
            valores['IMPRESORAS'] = self.tabla_impresoras.valores()
        except ValueError as error:
            raise ValueError(f"Impresoras — {error}") from None
        try:
            valores['COLORES_POR_MATERIAL'] = self.colores.valores()
        except ValueError as error:
            raise ValueError(f"Colores — {error}") from None
        return valores

    def _guardar(self):
        try:
            valores = self._recolectar()
        except ValueError as error:
            dialogos.aviso(self, "Configuración", str(error))
            return
        errores = ajustes.validar(valores)
        if errores:
            dialogos.aviso(self, "Configuración", "Corrija lo siguiente:\n\n"
                           + "\n".join(f"• {e}" for e in errores))
            return

        if valores['SERVIDOR_URL'] and not direccion_valida(valores['SERVIDOR_URL']):
            dialogos.aviso(self, "Configuración", MENSAJE_DIRECCION)
            return

        repo = self.parent_app.repo
        otro_servidor = not mismo_servidor(valores['SERVIDOR_URL'], config.SERVIDOR_URL)
        clave_cambiada = valores['SERVIDOR_CLAVE'] != config.SERVIDOR_CLAVE
        pendientes = repo.situacion().pendientes if repo.tiene_respaldo else 0
        # Si nunca se conectó (p. ej. la dirección estaba mal), lo pendiente pasa a la nueva.
        mudar = bool(otro_servidor and valores['SERVIDOR_URL'] and pendientes
                     and repo.se_puede_mudar(valores['SERVIDOR_URL']))
        if otro_servidor and pendientes and not mudar and not dialogos.confirmar(
                self, "Configuración", "Hay boletas hechas sin conexión que todavía no se enviaron al servidor "
                "actual. Si cambia la dirección quedan guardadas en esta PC, pero solo se enviarán si vuelve a "
                "poner la dirección de ahora.\n\n¿Cambiarla de todas formas?", advertencia=True):
            return

        datos_anterior = (config.DB_FILE, config.SERVIDOR_URL, config.SERVIDOR_CLAVE)
        compartidos = ajustes.valores_compartidos(valores)
        if self.compartida and compartidos != ajustes.valores_compartidos():
            if not self._guardar_compartidos(compartidos):
                return
        if otro_servidor:
            valores['SERVIDOR_HUELLA'] = ""  # Es otro servidor: al reiniciar se confirma su certificado.
        try:
            ajustes.guardar(valores)
        except OSError as error:
            dialogos.error(self, "Configuración", f"No se pudo guardar la configuración: {error}")
            return

        if repo.tiene_respaldo and (mudar or not otro_servidor):
            try:
                if mudar:
                    repo.mudar(config.SERVIDOR_URL)
                if clave_cambiada:
                    repo.cambiar_clave(config.SERVIDOR_CLAVE)  # La copia local se protege con la misma clave.
            except ErrorDatos as error:
                dialogos.aviso(self, "Configuración", f"La copia local quedó con la conexión anterior: {error}")

        mensaje = "Configuración guardada. Se aplica a las boletas que abra a partir de ahora."
        if self.compartida:
            mensaje += "\nLas demás PCs toman los ajustes compartidos al abrir una boleta."
        if (config.DB_FILE, config.SERVIDOR_URL, config.SERVIDOR_CLAVE) != datos_anterior:
            mensaje += "\n\nCambió dónde se guardan las boletas: reinicie la aplicación para usarlo."
        dialogos.info(self, "Configuración", mensaje)
        if self.al_guardar:
            self.al_guardar()
        self.close()

    def _restaurar(self):
        """Pone en el formulario los valores por defecto (sin guardarlos), salvo los de la conexión."""
        if not dialogos.confirmar(self, "Configuración", "¿Poner los valores por defecto en esta ventana?\n"
                                  "Se conservan el servidor y la base de datos. Los cambios se aplican "
                                  "solo si luego pulsa «Guardar configuración».", advertencia=True):
            return
        try:
            actuales = self._recolectar()
        except ValueError:
            actuales = ajustes.valores_actuales()
        self._construir(ajustes.con_valores_por_defecto(actuales))

    # --- Configuración compartida (servidor) -------------------------------
    def _guardar_compartidos(self, compartidos):
        """Envía los ajustes compartidos al servidor con la contraseña. True si se guardaron."""
        repo = self.parent_app.repo
        if self.parent_app.config_con_contrasena:
            contrasena = dialogos.contrasena(self, "Configuración compartida",
                                             f"Cambió ajustes compartidos ({CANDADO}) con todas las PCs.\n"
                                             "Escriba la contraseña de la configuración:")
            if contrasena is None:
                return False
            nueva = None
        else:
            contrasena, nueva = "", self._pedir_contrasena_nueva(
                "El servidor todavía no tiene contraseña de la configuración.\n"
                "Defina una (se pedirá para cambiar los ajustes compartidos):")
            if nueva is None:
                return False
        try:
            repo.guardar_configuracion(compartidos, contrasena, nueva)
        except ContrasenaRechazada as error:
            dialogos.aviso(self, "Configuración compartida", f"{error}\n\nNo se guardó nada.")
            return False
        except ErrorDatos as error:
            dialogos.error(self, "Configuración compartida", f"{error}\n\nNo se guardó nada.")
            return False
        self.parent_app.config_con_contrasena = True
        return True

    def _pedir_contrasena_nueva(self, mensaje):
        return dialogos.contrasena_nueva(self, "Contraseña de la configuración", mensaje)

    def _cambiar_contrasena(self):
        repo = self.parent_app.repo
        actual = ""
        if self.parent_app.config_con_contrasena:
            actual = dialogos.contrasena(self, "Cambiar contraseña", "Contraseña actual de la configuración:")
            if actual is None:
                return
        nueva = self._pedir_contrasena_nueva("Contraseña nueva de la configuración:")
        if nueva is None:
            return
        try:
            repo.guardar_configuracion(None, actual, nueva)
        except ContrasenaRechazada as error:
            dialogos.aviso(self, "Cambiar contraseña", f"{error}\n\nNo se cambió.")
            return
        except ErrorDatos as error:
            dialogos.error(self, "Cambiar contraseña", f"{error}\n\nNo se cambió.")
            return
        self.parent_app.config_con_contrasena = True
        dialogos.info(self, "Cambiar contraseña", "Contraseña de la configuración cambiada.")
