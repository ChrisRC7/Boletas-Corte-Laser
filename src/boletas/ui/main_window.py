"""Ventana principal: el listado de boletas y las acciones sobre ellas.

Esta clase es el "controlador" de la interfaz: reacciona a los botones y delega
el acceso a datos en el repositorio, el listado en `ListadoBoletas` (búsqueda,
filtros y actualización automática) y la edición en `BoletaForm`. No conoce
detalles de la base de datos. Con servidor, la franja `Sincronizador` avisa si
se trabaja con la copia local y envía lo pendiente al volver. También abre la Configuración, el Orden de
impresión del día, el Historial de impresiones y demanda de material, los
Semestres y la Hoja de firmas, y exporta el reporte en Excel.

`ejecutar()` crea la aplicación de Qt, aplica el tema y muestra esta ventana.
"""

import sys

from PySide6.QtCore import QTimer
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QApplication, QFrame, QHBoxLayout, QMainWindow, QVBoxLayout, QWidget

from .. import actualizaciones, ajustes, config
from ..directorio_ad import DirectorioAD
from ..planificador import PlanificadorService
from .. import repository
from ..repositorio_base import BoletaCambiada, ErrorDatos, huella_boleta
from ..services import UsuarioService
from . import dialogos, theme
from .boleta_form import BoletaForm
from .componentes import Ventana, ajustar_a_pantalla, barra_botones, boton, separador_vertical, texto
from .conexion_servidor import preparar_conexion
from .config_window import ConfigWindow
from .exportar import exportar_reporte
from .historial_window import HistorialWindow
from .hoja_firmas_window import HojaFirmasWindow
from .listado import ListadoBoletas
from .menu_boton import MenuBoton
from .plan_window import PlanWindow
from .semestres_window import SemestresWindow
from .sincronizador import Sincronizador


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

    # Si el servidor ya tiene contraseña de la configuración compartida.
    config_con_contrasena = False

    def __init__(self):
        super().__init__()
        self.setWindowTitle("LAIMI - Control de Impresiones")
        ajustar_a_pantalla(self, 1240, 720, min_ancho=980, min_alto=520)

        # Los ajustes guardados desde la interfaz se aplican antes de usar config.
        error_ajustes = ajustes.cargar()

        # Con servidor: pasar a HTTPS y confirmar su certificado la primera vez.
        if not preparar_conexion():
            raise SystemExit(1)

        # SQLite local o el servidor de la Jetson, según la Configuración.
        self.repo = repository.crear()
        try:
            self.repo.load()
        except ErrorDatos as error:
            # Sin datos no se puede trabajar (y no se debe crear una base vacía
            # encima): se avisa y se cierra, en vez de fallar sin mensaje.
            dialogos.error(None, "No se pudieron abrir los datos", f"{error}\n\nLa aplicación se cerrará.")
            raise SystemExit(1) from None
        # Sin copia local se puede trabajar, pero hay que saber por qué no la hay.
        aviso_respaldo = self.repo.aviso_respaldo if self.repo.tiene_respaldo else None
        # Con servidor, la configuración compartida (precio, colores...) es la de la Jetson.
        aviso_compartida = self.sincronizar_configuracion()
        error_ajustes = "\n\n".join(filter(None, [error_ajustes, aviso_compartida, aviso_respaldo]))
        self.usuarios = UsuarioService(self.repo, DirectorioAD())

        self.create_widgets()
        self.show_all_boletas()
        self.listado.activar_actualizacion()
        if self.sincronizador:
            self.sincronizador.activar()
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
            if self.repo.tiene_respaldo:
                self._cerrar_respaldo()
        else:
            evento.ignore()

    def _cerrar_respaldo(self):
        pendientes = self.repo.situacion().pendientes
        self.repo.cerrar()
        if pendientes:
            dialogos.aviso(self, "Cambios sin enviar",
                           f"Quedan cambios de {pendientes} boleta(s) sin enviar al servidor. Están guardados en esta "
                           "PC: se envían solos la próxima vez que abra la aplicación aquí y haya conexión.")

    def nota_sin_conexion(self):
        """Texto para añadir al confirmar un guardado: vacío si ya está en el servidor."""
        if not self.repo.tiene_respaldo or self.repo.situacion().en_linea:
            return ""
        return "\n\nNo hay conexión: quedó guardada en esta PC y se enviará sola al servidor cuando vuelva."

    def _avisar_error_guardado(self, error, parent=None):
        """Traduce un error al escribir la base de datos a un mensaje para el usuario."""
        mensaje = str(error) if isinstance(error, ErrorDatos) else f"Ocurrió un error al guardar: {error}"
        dialogos.error(parent or self, "No se guardó", mensaje + "\n\nEl cambio no se aplicó.")

    # --- Construcción de la interfaz --------------------------------------
    # Distribución (de arriba abajo):
    #   encabezado   -> LAIMI · [Herramientas ▾] [✚ Nueva boleta]  (única acción principal)
    #   franja       -> solo si no hay conexión o falta enviar algo (`Sincronizador`)
    #   listado      -> búsqueda, filtros por fase y tabla (`ListadoBoletas`)
    #   barra inferior -> qué boleta está seleccionada y qué se puede hacer con ella
    def create_widgets(self):
        central = QWidget()
        central.setObjectName("fondo")
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        layout.addWidget(self._build_encabezado())
        self.listado = ListadoBoletas(
            self.repo, vacio="Todavía no hay boletas.\nPulse «✚ Nueva boleta» para registrar la primera.",
            menu=[("Abrir boleta", self.abrir_seleccionada),
                  ("Nueva boleta con los datos de esta…", self.copy_selected_boleta)])
        layout.addWidget(self.listado, 1)
        layout.addWidget(self._build_barra_seleccion())
        self.listado.activada.connect(lambda numero: self._abrir_formulario(boleta_id=numero))
        self.listado.seleccion_cambiada.connect(self._actualizar_seleccion)
        self.listado.contenido_cambiado.connect(lambda: self.total_label.setText(self.listado.resumen()))
        self.sincronizador = None
        if self.repo.tiene_respaldo:
            self.sincronizador = Sincronizador(self.repo)
            layout.insertWidget(1, self.sincronizador)
            self.sincronizador.sincronizado.connect(self.listado.revisar_cambios)
            self.listado.contenido_cambiado.connect(self.sincronizador.refrescar)

        # Atajos de teclado para las acciones más usadas (Qt no distingue Bloq Mayús).
        QShortcut(QKeySequence("Ctrl+N"), self, activated=self.open_new_boleta_window)
        QShortcut(QKeySequence("Ctrl+F"), self, activated=self.listado.enfocar_busqueda)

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
            ("📄  Hoja de firmas (PDF)…", self.open_hoja_firmas_window),
            ("📊  Exportar reporte a Excel…", lambda: exportar_reporte(self, self.repo)),
            None,
            ("🎓  Semestres: cerrar, consultar y reabrir…", self.open_semestres_window),
            ("⚙  Configuración…", self.open_config_window),
        ])
        theme.marcar(herramientas, variante="secundario")
        herramientas.setMinimumWidth(150)
        fila.addWidget(herramientas)
        nueva = boton("✚  Nueva boleta", self.open_new_boleta_window, "primario", "exito", ancho=160)
        nueva.setToolTip("Registrar una boleta nueva (Ctrl+N)")
        fila.addWidget(nueva)
        return banner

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

    def show_all_boletas(self):
        self.listado.mostrar_todas(releer=True)

    # --- Acciones sobre una boleta ----------------------------------------
    def _abrir_formulario(self, boleta_id=None, copiar_de=None):
        """Abre una boleta (nueva, existente o copia). No se muestra si la boleta no existe."""
        try:
            apertura = self.repo.abrir_boleta(boleta_id, copiar_de)
        except ErrorDatos as error:
            dialogos.error(self, "No se pudo abrir la boleta" if boleta_id else "No se pudo crear la boleta",
                           str(error))
            return
        if apertura['configuracion']:  # Por si otra PC cambió el precio o las opciones.
            valores, self.config_con_contrasena = apertura['configuracion']
            ajustes.aplicar_compartidos(valores)
        formulario = BoletaForm(self, boleta_id=boleta_id, copiar_de=copiar_de, apertura=apertura)
        if formulario.cargada:
            formulario.mostrar()
        else:
            formulario.deleteLater()

    def open_new_boleta_window(self):
        self._abrir_formulario()

    def _actualizar_seleccion(self):
        """Habilita las acciones de la barra inferior solo si hay una boleta elegida."""
        boleta_id = self.listado.id_elegido()
        self.abrir_button.setEnabled(boleta_id is not None)
        self.copiar_button.setEnabled(boleta_id is not None)
        if boleta_id is None:
            self.seleccion_label.setObjectName("nota")
            self.seleccion_label.setText("Elija una boleta de la lista")
        else:
            nombre = self.listado.nombre_elegido()
            self.seleccion_label.setObjectName("etiquetaCampo")
            self.seleccion_label.setText(f"Boleta {boleta_id}" + (f":  {nombre}" if nombre else ""))
        theme.repintar(self.seleccion_label)  # El nombre de objeto decide el estilo.

    def abrir_seleccionada(self):
        boleta_id = self.listado.id_elegido()
        if boleta_id is not None:
            self._abrir_formulario(boleta_id=boleta_id)

    def copy_selected_boleta(self):
        """Nueva boleta con la Recepción de la seleccionada (usuario con varias impresiones)."""
        boleta_id = self.listado.id_elegido()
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

    def open_hoja_firmas_window(self):
        HojaFirmasWindow(self).mostrar()

    def open_semestres_window(self):
        SemestresWindow(self).mostrar()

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

    def _confirmar_reemplazo(self, boleta_id, original, form_data, parent):
        """Otra PC cambió la boleta: datos actuales si se pueden reemplazar, o None para no guardar."""
        try:
            actual = self.repo.get_by_id(boleta_id)
        except ErrorDatos as error:
            self._avisar_error_guardado(error, parent)
            return None
        if actual is None:
            dialogos.error(parent or self, "Error", f"No se encontró la boleta #{boleta_id} para actualizarla.")
            return None

        def valor(datos, campo):
            contenido = datos.get(campo)
            return '' if contenido is None else str(contenido)

        perdidos = [campo for campo in form_data
                    if valor(actual, campo) not in (valor(original, campo), valor(form_data, campo))]
        if not perdidos:
            return actual  # Lo que cambió la otra PC es igual a lo que se va a guardar.
        nombres = [config.FIELD_NAMES.get(c, c.replace('_', ' ')) for c in perdidos]
        lista = "\n".join(f"• {nombre}" for nombre in nombres[:10])
        if len(nombres) > 10:
            lista += f"\n• y {len(nombres) - 10} más"
        if dialogos.confirmar(
                parent or self, "Otra PC cambió esta boleta",
                f"Mientras tenía abierta la boleta #{boleta_id}, otra PC guardó cambios en:\n\n{lista}\n\n"
                "¿Guardar de todas formas y reemplazarlos por lo que hay en esta ventana?\n\n"
                "Si responde «No», no se guarda nada: cierre la boleta y vuelva a abrirla para ver los cambios.",
                advertencia=True):
            return actual
        return None

    # --- API usada por BoletaForm -----------------------------------------
    def liberar_numero(self, numero, semestre=None):
        """Libera el número de una boleta nueva que se cerró sin guardar.

        Si no se puede (p. ej. se perdió la conexión), el número solo queda sin
        usar: no hace falta avisar.
        """
        try:
            self.repo.liberar_numero(numero, semestre=semestre)
        except ErrorDatos:
            pass

    def numero_impresion(self, carne, boleta_id):
        return self.repo.numero_impresion(carne, boleta_id)

    def add_new_record(self, record_dict, parent=None, semestre=None):
        """Añade y guarda una boleta. Devuelve su número, o None si no se guardó.

        `record_dict['ID Boleta']` es el número reservado al abrir el formulario
        (`repo.abrir_boleta`). El número devuelto puede ser menor si había uno
        anterior libre; `record_dict` queda con el número y el nombre definitivos.
        """
        try:
            numero = self.repo.add(record_dict, semestre=semestre)
        except Exception as error:
            self._avisar_error_guardado(error, parent)
            return None
        self.listado.mostrar_todas()  # Se refresca en segundo plano, sin hacer esperar.
        return numero

    def update_record(self, boleta_id, form_data, parent=None, semestre=None, original=None):
        """Actualiza y guarda una boleta. Devuelve True si quedó guardada.

        `original`: sus datos al abrirla. Si otra PC la cambió desde entonces,
        se pregunta antes de reemplazar esos cambios.
        """
        while True:
            try:
                encontrada = self.repo.update(boleta_id, form_data, semestre=semestre,
                                              huella=huella_boleta(original) if original else None)
                break
            except BoletaCambiada:
                original = self._confirmar_reemplazo(boleta_id, original, form_data, parent)
                if original is None:
                    return False
            except Exception as error:
                self._avisar_error_guardado(error, parent)
                return False
        if not encontrada:
            dialogos.error(parent or self, "Error", f"No se encontró la boleta #{boleta_id} para actualizarla.")
            return False
        self.listado.mostrar_todas()  # Se refresca en segundo plano, sin hacer esperar.
        return True
