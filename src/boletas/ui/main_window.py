"""Ventana principal: listado, búsqueda, filtros y acciones sobre boletas.

Esta clase es el "controlador" de la interfaz: reacciona a los botones y delega
el acceso a datos en `BoletaRepository` y la edición en `BoletaForm`. No conoce
detalles de la base de datos. También abre la Configuración, el Orden de
impresión del día, el Historial de impresiones y demanda de material, y exporta
el reporte en Excel.

`ejecutar()` crea la aplicación de Qt, aplica el tema y muestra esta ventana.
"""

import os
import sys
from datetime import datetime

from PySide6.QtCore import QTimer, Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (QApplication, QComboBox, QFrame, QHBoxLayout, QLineEdit, QMainWindow,
                               QVBoxLayout, QWidget)

from .. import actualizaciones, ajustes, config, reporte
from ..directorio_ad import DirectorioAD
from ..planificador import PlanificadorService
from .. import repository
from ..repositorio_base import ErrorDatos
from ..services import UsuarioService
from . import dialogos, theme
from .boleta_form import BoletaForm
from .componentes import Ventana, ajustar_a_pantalla, barra_botones, boton, separador_vertical, tarjeta, texto
from .config_window import ConfigWindow
from .historial_window import HistorialWindow
from .menu_boton import MenuBoton
from .plan_window import PlanWindow
from .tabla import Tabla


def ejecutar():
    """Arranca la aplicación. Devuelve el código de salida."""
    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName("LAIMI - Control de Impresiones")
    theme.setup(app)
    actualizaciones.limpiar_restos()  # Restos de una actualización anterior (.old).
    ventana = App()
    ventana.show()
    return app.exec()


class App(QMainWindow):
    """Ventana principal de la aplicación de Control de Impresiones."""

    FILTRO_TODOS = "Todos"
    # Si el servidor ya tiene contraseña de la configuración compartida.
    config_con_contrasena = False

    def __init__(self):
        super().__init__()
        self.setWindowTitle("LAIMI - Control de Impresiones")
        ajustar_a_pantalla(self, 1240, 720, min_ancho=980, min_alto=520)

        # Los ajustes guardados desde la interfaz se aplican antes de usar config.
        error_ajustes = ajustes.cargar()

        # SQLite local o el servidor de la Jetson, según la Configuración.
        self.repo = repository.crear()
        try:
            self.repo.load()
        except ErrorDatos as error:
            # Sin datos no se puede trabajar (y no se debe crear una base vacía
            # encima): se avisa y se cierra, en vez de fallar sin mensaje.
            dialogos.error(None, "No se pudieron abrir los datos", f"{error}\n\nLa aplicación se cerrará.")
            raise SystemExit(1) from None
        # Con servidor, la configuración compartida (precio, colores...) es la de la Jetson.
        aviso_compartida = self.sincronizar_configuracion()
        if aviso_compartida:
            error_ajustes = "\n\n".join(filter(None, [error_ajustes, aviso_compartida]))
        self.usuarios = UsuarioService(self.repo, DirectorioAD())

        self.create_widgets()
        self.show_all_boletas()
        if error_ajustes:
            QTimer.singleShot(300, lambda: dialogos.aviso(self, "Configuración", error_ajustes))
        if self.repo.importadas is not None:
            QTimer.singleShot(400, lambda: dialogos.info(
                self, "Datos importados",
                f"Se importaron {self.repo.importadas} boletas de '{self.repo.excel_file}' a la base de "
                f"datos '{self.repo.ubicacion}'.\n\nDesde ahora los datos se guardan en la base de datos. "
                "El Excel ya no se usa: consérvelo como respaldo."))

    # --- Ciclo de vida ----------------------------------------------------
    def closeEvent(self, evento):
        """Al cerrar la principal se cierran las demás ventanas (cada boleta avisa si tiene cambios)."""
        if Ventana.cerrar_todas():
            evento.accept()
        else:
            evento.ignore()

    def _avisar_error_guardado(self, error, parent=None):
        """Traduce un error al escribir la base de datos a un mensaje para el usuario."""
        mensaje = str(error) if isinstance(error, ErrorDatos) else f"Ocurrió un error al guardar: {error}"
        dialogos.error(parent or self, "No se guardó", mensaje + "\n\nEl cambio no se aplicó.")

    # --- Construcción de la interfaz --------------------------------------
    # Distribución (de arriba abajo):
    #   encabezado   -> LAIMI · [Herramientas ▾] [✚ Nueva boleta]  (única acción principal)
    #   búsqueda     -> campo + texto + Buscar / ✕
    #   filtros      -> una "pastilla" por fase con su cantidad de boletas
    #   tabla        -> las boletas (doble clic, Enter o clic derecho para actuar)
    #   barra inferior -> qué boleta está seleccionada y qué se puede hacer con ella
    def create_widgets(self):
        central = QWidget()
        central.setObjectName("fondo")
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        layout.addWidget(self._build_encabezado())
        cuerpo = QVBoxLayout()
        cuerpo.setContentsMargins(16, 14, 16, 12)
        cuerpo.setSpacing(10)
        cuerpo.addLayout(self._build_busqueda())
        cuerpo.addLayout(self._build_filtros())
        cuerpo.addWidget(self._build_tabla(), 1)
        layout.addLayout(cuerpo, 1)
        layout.addWidget(self._build_barra_seleccion())

        # Atajos de teclado para las acciones más usadas (Qt no distingue Bloq Mayús).
        QShortcut(QKeySequence("Ctrl+N"), self, activated=self.open_new_boleta_window)
        QShortcut(QKeySequence("Ctrl+F"), self, activated=self._enfocar_busqueda)

    def _build_encabezado(self):
        banner = QFrame()
        banner.setObjectName("banner")
        fila = QHBoxLayout(banner)
        fila.setContentsMargins(22, 12, 22, 12)
        fila.setSpacing(16)
        fila.addWidget(texto("▪ ▚ LAIMI", "logo"))
        fila.addWidget(separador_vertical())
        fila.addWidget(texto("Control de impresiones", "tituloApp"))
        fila.addStretch(1)

        # Una sola acción principal a la vista; lo de uso ocasional va agrupado en
        # «Herramientas». No hay opción de borrar boletas: así no se pierde ninguna.
        herramientas = MenuBoton("Herramientas", [
            ("📋  Orden de impresión del día", self.open_plan_window),
            ("🕘  Historial y demanda de material", self.open_historial_window),
            ("📊  Exportar reporte a Excel…", self.exportar_reporte),
            None,
            ("⚙  Configuración…", self.open_config_window),
        ])
        theme.marcar(herramientas, variante="secundario")
        herramientas.setMinimumWidth(150)
        fila.addWidget(herramientas)
        nueva = boton("✚  Nueva boleta", self.open_new_boleta_window, "primario", "exito", ancho=160)
        nueva.setToolTip("Registrar una boleta nueva (Ctrl+N)")
        fila.addWidget(nueva)
        return banner

    def _build_busqueda(self):
        fila = QHBoxLayout()
        fila.setSpacing(8)
        fila.addWidget(texto("Buscar por", "etiquetaCampo"))

        self.search_field = QComboBox()
        self.search_field.addItems(config.CAMPOS_BUSQUEDA)
        self.search_field.setMinimumWidth(140)
        self.search_field.currentTextChanged.connect(lambda _t: self._actualizar_ayuda_busqueda())
        fila.addWidget(self.search_field)

        self.search_entry = QLineEdit()
        self.search_entry.setClearButtonEnabled(True)
        self.search_entry.returnPressed.connect(self._search_boletas)
        QShortcut(QKeySequence(Qt.Key_Escape), self.search_entry, activated=self.show_all_boletas,
                  context=Qt.WidgetShortcut)
        self._actualizar_ayuda_busqueda()
        fila.addWidget(self.search_entry, 1)

        fila.addWidget(boton("Buscar", self._search_boletas, "primario", "tinta", ancho=90))
        fila.addWidget(boton("✕  Quitar búsqueda", self.show_all_boletas))
        return fila

    def _build_filtros(self):
        fila = QHBoxLayout()
        fila.setSpacing(6)
        fila.addWidget(texto("Ver fase", "etiquetaCampo"))
        fila.addSpacing(4)
        # El filtro activo se ve con su color completo; los demás, atenuados.
        # Cada pastilla muestra cuántas boletas hay en esa fase.
        self.filter_buttons = {}
        self._conteos = {}
        opciones = [(self.FILTRO_TODOS, "neutro")] + [(fase, theme.color_fase(i))
                                                     for i, fase in enumerate(config.FASES)]
        for fase, color in opciones:
            if fase == self.FILTRO_TODOS:
                accion = self.show_all_boletas
            else:
                accion = lambda f=fase: self.filter_boletas(f)
            pastilla = boton(fase, accion)
            theme.marcar(pastilla, variante="", chip=True, color=color, activo=False)
            fila.addWidget(pastilla)
            self.filter_buttons[fase] = pastilla
        fila.addStretch(1)
        return fila

    def _build_tabla(self):
        marco, layout = tarjeta(margen=1)
        # El ID va siempre primero: las acciones lo leen de la columna 0.
        self.tree = Tabla([("Boleta", 80, "center"), ("Usuario", 250, "w"), ("Cuenta", 160, "w"),
                           ("Recibida", 110, "center"), ("Fase actual", 200, "w"), ("Tipo de uso", 190, "w")],
                          alternar=False, alto_fila=34)
        self.tree.activada.connect(lambda _fila: self.abrir_seleccionada())
        self.tree.seleccion_cambiada.connect(self._actualizar_seleccion)
        self.tree.menu_contextual([
            ("Abrir boleta", self.abrir_seleccionada),
            ("Nueva boleta con los datos de esta…", self.copy_selected_boleta),
        ])
        layout.addWidget(self.tree)
        return marco

    def _build_barra_seleccion(self):
        """Barra inferior: qué boleta está elegida y las acciones que se pueden hacer con ella."""
        barra, fila = barra_botones()
        fila.setContentsMargins(22, 10, 22, 10)
        self.total_label = texto("", "nota")
        fila.addWidget(self.total_label)
        fila.addStretch(1)
        self.seleccion_label = texto("", "etiquetaCampo")
        fila.addWidget(self.seleccion_label)
        fila.addSpacing(8)
        self.copiar_button = boton("⧉  Nueva boleta con estos datos", self.copy_selected_boleta)
        fila.addWidget(self.copiar_button)
        self.abrir_button = boton("Abrir boleta", self.abrir_seleccionada, "primario", "tinta", ancho=130)
        fila.addWidget(self.abrir_button)
        return barra

    def refresh_treeview(self, boletas, vacio="No hay boletas."):
        """Llena la tabla; si no hay filas, muestra `vacio` en su lugar."""
        filas, fondos = [], []
        tintes = {fase: theme.lighten(color, 0.84) for fase, color in zip(config.FASES, theme.PHASE_COLORS)}
        for row in boletas:
            fase = str(row.get('Fase Actual', ''))
            filas.append((row.get('ID Boleta', ''), row.get('Nombre_Usuario', ''), row.get('Cuenta', ''),
                          row.get('F1_Fecha', ''), fase, row.get('Uso', '')))
            # Cada fila lleva un tinte suave del color de su fase.
            fondos.append(tintes.get(fase))
        self.tree.mostrar(filas, fondos=fondos, vacio=vacio)
        cantidad = len(boletas)
        self.total_label.setText(f"{cantidad} boleta{'s' if cantidad != 1 else ''} en la lista. "
                                 "Doble clic en una fila para abrirla.")
        self._actualizar_seleccion()

    # --- Acciones de listado / búsqueda -----------------------------------
    def _enfocar_busqueda(self):
        self.search_entry.setFocus()
        self.search_entry.selectAll()

    def _search_boletas(self):
        field = self.search_field.currentText()
        term = self.search_entry.text().strip()
        if not term:
            # Buscar sin texto equivale a ver todas (sin ventana de aviso).
            self.show_all_boletas()
            return
        self._set_active_filter(None)
        self.refresh_treeview(self._consultar(lambda: self.repo.search(field, term)),
                              vacio=f"Ninguna boleta coincide con «{term}» en {field}.\n"
                                    "Revise el texto o elija otro campo en «Buscar por».")

    def show_all_boletas(self):
        self.search_entry.clear()
        boletas = self._consultar(self.repo.all)
        self._actualizar_conteos(boletas)
        self._set_active_filter(self.FILTRO_TODOS)
        self.refresh_treeview(boletas, vacio="Todavía no hay boletas.\n"
                                             "Pulse «✚ Nueva boleta» para registrar la primera.")

    def _actualizar_ayuda_busqueda(self):
        """El texto de ayuda del cuadro de búsqueda dice qué se espera según el campo elegido."""
        self.search_entry.setPlaceholderText(
            f"Escriba lo que busca en «{self.search_field.currentText()}» y pulse Enter")

    def filter_boletas(self, fase):
        self._set_active_filter(fase)
        self.refresh_treeview(self._consultar(lambda: self.repo.filter_by_phase(fase)),
                              vacio=f"No hay boletas en «{fase}».")

    def _actualizar_conteos(self, boletas):
        """Cuántas boletas hay en cada fase (se muestra en las pastillas del filtro)."""
        self._conteos = {fase: 0 for fase in config.FASES}
        for boleta in boletas:
            fase = str(boleta.get('Fase Actual', ''))
            if fase in self._conteos:
                self._conteos[fase] += 1
        self._conteos[self.FILTRO_TODOS] = len(boletas)

    def _consultar(self, consulta):
        """Ejecuta una consulta de boletas; si la base de datos falla, avisa y devuelve []."""
        try:
            return consulta()
        except ErrorDatos as error:
            dialogos.error(self, "Base de datos", str(error))
            return []

    def _set_active_filter(self, fase):
        """Resalta el botón del filtro activo (None = ninguno, p. ej. tras una búsqueda)."""
        for nombre, pastilla in self.filter_buttons.items():
            activo = nombre == fase
            pastilla.setText(f"{'✔  ' if activo else ''}{nombre}   {self._conteos.get(nombre, 0)}")
            theme.marcar(pastilla, activo=activo)

    # --- Acciones sobre una boleta ----------------------------------------
    def _abrir_formulario(self, boleta_id=None, copiar_de=None):
        """Abre una boleta (nueva, existente o copia). No se muestra si la boleta no existe."""
        self.sincronizar_configuracion()  # Por si otra PC cambió el precio o las opciones.
        formulario = BoletaForm(self, boleta_id=boleta_id, copiar_de=copiar_de)
        if formulario.cargada:
            formulario.mostrar()
        else:
            formulario.deleteLater()

    def open_new_boleta_window(self):
        self._abrir_formulario()

    def _id_seleccionado(self):
        """ID de la boleta elegida en la tabla (o None)."""
        valor = self.tree.valor_elegido(0)
        try:
            return int(valor) if valor not in (None, '') else None
        except (TypeError, ValueError):
            return None

    def _actualizar_seleccion(self):
        """Habilita las acciones de la barra inferior solo si hay una boleta elegida."""
        boleta_id = self._id_seleccionado()
        self.abrir_button.setEnabled(boleta_id is not None)
        self.copiar_button.setEnabled(boleta_id is not None)
        if boleta_id is None:
            self.seleccion_label.setObjectName("nota")
            self.seleccion_label.setText("Elija una boleta de la lista")
        else:
            nombre = self.tree.valor_elegido(1)
            self.seleccion_label.setObjectName("etiquetaCampo")
            self.seleccion_label.setText(f"Boleta {boleta_id}" + (f":  {nombre}" if nombre else ""))
        theme.repintar(self.seleccion_label)  # El nombre de objeto decide el estilo.

    def abrir_seleccionada(self):
        boleta_id = self._id_seleccionado()
        if boleta_id is not None:
            self._abrir_formulario(boleta_id=boleta_id)

    def copy_selected_boleta(self):
        """Nueva boleta con la Recepción de la seleccionada (usuario con varias impresiones)."""
        boleta_id = self._id_seleccionado()
        if boleta_id is None:
            dialogos.aviso(self, "Sin selección", "Elija en la lista la boleta cuyos datos quiere copiar.")
            return
        self._abrir_formulario(copiar_de=boleta_id)

    def open_config_window(self):
        ConfigWindow(self, al_guardar=self.show_all_boletas).mostrar()

    def open_historial_window(self):
        HistorialWindow(self, abrir_boleta=lambda numero: self._abrir_formulario(boleta_id=numero)).mostrar()

    def open_plan_window(self):
        PlanWindow(self, PlanificadorService(self.repo)).mostrar()

    def exportar_reporte(self):
        """Genera el reporte en Excel (resumen, gráficos y detalle) donde elija el operador."""
        ahora = datetime.now()
        ruta = dialogos.guardar_archivo(self, "Guardar reporte",
                                        f"Reporte_impresiones_{ahora.strftime('%Y-%m-%d')}.xlsx",
                                        [("Libro de Excel", "*.xlsx")])
        if not ruta:
            return
        try:
            reporte.generar(self.repo.registros(), ruta, generado=ahora)
        except ErrorDatos as error:
            dialogos.error(self, "Reporte", str(error))
            return
        except PermissionError:
            dialogos.error(self, "Reporte", f"No se pudo escribir '{ruta}'.\n"
                                            "Si ese archivo está abierto en Excel, ciérrelo y vuelva a intentarlo.")
            return
        except OSError as error:
            dialogos.error(self, "Reporte", f"No se pudo guardar el reporte: {error}")
            return
        if sys.platform == "win32" and dialogos.confirmar(
                self, "Reporte", f"Reporte guardado en:\n{ruta}\n\n¿Abrirlo ahora?"):
            try:
                os.startfile(ruta)
            except OSError as error:
                dialogos.error(self, "Reporte", f"No se pudo abrir el reporte: {error}")
        elif sys.platform != "win32":
            dialogos.info(self, "Reporte", f"Reporte guardado en:\n{ruta}")

    # --- Configuración compartida -----------------------------------------
    def sincronizar_configuracion(self):
        """Aplica la configuración compartida del servidor. Devuelve un aviso (o None).

        Si el servidor no responde se sigue con la configuración que ya se
        tenía (la acción que se iba a hacer avisará del problema de conexión).
        """
        try:
            self.config_con_contrasena, aviso = ajustes.sincronizar(self.repo)
        except ErrorDatos as error:
            return f"No se pudo leer la configuración compartida del servidor: {error}"
        return aviso

    # --- API usada por BoletaForm -----------------------------------------
    def reservar_numero(self, parent=None):
        """Reserva el número de una boleta nueva. Devuelve el número, o None (ya avisado) si falló."""
        try:
            return self.repo.reservar_numero()
        except ErrorDatos as error:
            dialogos.error(parent or self, "No se pudo crear la boleta",
                           f"No se pudo reservar el número de la boleta nueva.\n\n{error}")
            return None

    def liberar_numero(self, numero):
        """Libera el número de una boleta nueva que se cerró sin guardar.

        Si no se puede (p. ej. se perdió la conexión), el número solo queda sin
        usar: no hace falta avisar.
        """
        try:
            self.repo.liberar_numero(numero)
        except ErrorDatos:
            pass

    def numero_impresion(self, carne, boleta_id):
        return self.repo.numero_impresion(carne, boleta_id)

    def get_boleta_by_id(self, boleta_id):
        return self.repo.get_by_id(boleta_id)

    def add_new_record(self, record_dict, parent=None):
        """Añade y guarda una boleta. Devuelve su número, o None si no se guardó.

        `record_dict['ID Boleta']` es el número reservado al abrir el formulario
        (`reservar_numero`). El número devuelto puede ser menor si había uno
        anterior libre; `record_dict` queda con el número y el nombre definitivos.
        """
        try:
            numero = self.repo.add(record_dict)
        except Exception as error:
            self._avisar_error_guardado(error, parent)
            return None
        self.show_all_boletas()
        return numero

    def update_record(self, boleta_id, form_data, parent=None):
        """Actualiza y guarda una boleta. Devuelve True si quedó guardada."""
        try:
            encontrada = self.repo.update(boleta_id, form_data)
        except Exception as error:
            self._avisar_error_guardado(error, parent)
            return False
        if not encontrada:
            dialogos.error(parent or self, "Error", f"No se encontró la boleta #{boleta_id} para actualizarla.")
            return False
        self.show_all_boletas()
        return True
