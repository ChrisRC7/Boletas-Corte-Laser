"""Consulta de un semestre cerrado: el mismo listado de la ventana principal, en solo lectura.

Se puede buscar, filtrar por fase, abrir cada boleta (sin poder cambiarla),
ver el historial de impresiones y exportar el reporte en Excel. Hace de
«ventana principal» para `BoletaForm` y `HistorialWindow`, pero con las
boletas del semestre cerrado (`RepositorioArchivado`).
"""

from . import theme
from .boleta_form import BoletaForm
from .componentes import Ventana, barra_botones, boton, encabezado, texto
from .exportar import exportar_reporte
from .historial_window import HistorialWindow
from .listado import ListadoBoletas


class ConsultaSemestre(Ventana):

    def __init__(self, parent_app, repo):
        super().__init__(parent_app, f"{repo.nombre} (semestre cerrado)", 1240, 720, min_ancho=980, min_alto=500)
        self.repo = repo
        self.usuarios = parent_app.usuarios

        cabecera, fila = encabezado(repo.nombre.upper(), theme.color_fase(3))
        fila.addWidget(texto("Semestre cerrado: solo consulta"))
        self.layout_principal.addWidget(cabecera)

        self.listado = ListadoBoletas(repo, menu=[("Ver boleta", self._abrir_elegida)])
        self.listado.setObjectName("fondo")
        self.listado.activada.connect(self.abrir_boleta)
        self.listado.seleccion_cambiada.connect(self._actualizar_seleccion)
        self.listado.contenido_cambiado.connect(lambda: self.total_label.setText(self.listado.resumen()))
        self.layout_principal.addWidget(self.listado, 1)

        barra, botones = barra_botones()
        botones.addWidget(boton("📊  Exportar a Excel…", lambda: exportar_reporte(self, repo, repo.nombre)))
        botones.addWidget(boton("🕘  Historial y demanda", self._abrir_historial))
        botones.addSpacing(8)
        self.total_label = texto("", "nota")
        botones.addWidget(self.total_label)
        botones.addStretch(1)
        botones.addWidget(boton("Cerrar", self.close, ancho=100))
        self.abrir_button = boton("Ver boleta", self._abrir_elegida, "primario", "tinta", ancho=130)
        botones.addWidget(self.abrir_button)
        self.layout_principal.addWidget(barra)

        self.listado.mostrar_todas()
        self._actualizar_seleccion()

    # --- Acciones -----------------------------------------------------------
    def _actualizar_seleccion(self):
        self.abrir_button.setEnabled(self.listado.id_elegido() is not None)

    def _abrir_elegida(self):
        boleta_id = self.listado.id_elegido()
        if boleta_id is not None:
            self.abrir_boleta(boleta_id)

    def abrir_boleta(self, boleta_id):
        formulario = BoletaForm(self, boleta_id=boleta_id, solo_lectura=True)
        if formulario.cargada:
            formulario.mostrar()
        else:
            formulario.deleteLater()

    def _abrir_historial(self):
        ventana = HistorialWindow(self, abrir_boleta=self.abrir_boleta)
        ventana.setWindowTitle(f"Historial de impresiones — {self.repo.nombre}")
        ventana.mostrar()

    # --- API usada por BoletaForm (solo lectura) -------------------------------
    def get_boleta_by_id(self, boleta_id):
        return self.repo.get_by_id(boleta_id)

    def numero_impresion(self, carne, boleta_id):
        return self.repo.numero_impresion(carne, boleta_id)
