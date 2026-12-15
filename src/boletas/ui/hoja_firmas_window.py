"""Ventana «Hoja de firmas»: elegir la primera boleta y cuántas hojas completas imprimir, y generar el PDF."""

from PySide6.QtWidgets import QGridLayout, QLineEdit, QWidget

from .. import config, hoja_firmas
from ..repositorio_base import ErrorDatos
from . import dialogos, hoja_firmas_pdf, theme
from .componentes import Ventana, barra_botones, boton, encabezado, texto
from .desplegable import Desplegable
from .enlaces import restringir
from .exportar import ofrecer_abrir

COLOR = theme.color_fase(4)
TITULO = "Hoja de firmas"
PATRON_NUMERO = r"\d{0,6}"


class HojaFirmasWindow(Ventana):

    def __init__(self, parent_app):
        super().__init__(parent_app, TITULO, 560, 330, min_ancho=500, min_alto=300)
        self.repo = parent_app.repo
        try:
            siguiente = self.repo.get_next_id()
        except ErrorDatos:
            siguiente = 1  # Solo es la sugerencia inicial: la hoja no necesita los datos.
        self._construir(hoja_firmas.inicio_sugerido(siguiente))
        self._actualizar_resumen()

    def _construir(self, desde):
        cabecera, _fila = encabezado("HOJA DE FIRMAS", COLOR)
        self.layout_principal.addWidget(cabecera)

        contenido = QWidget()
        contenido.setObjectName("fondo")
        grid = QGridLayout(contenido)
        grid.setContentsMargins(18, 14, 18, 12)
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(10)
        grid.setColumnStretch(2, 1)
        grid.addWidget(texto(
            "Genera un PDF tamaño carta para firmar a mano la autorización y el recibido. Cada hoja lleva "
            f"siempre {config.BOLETAS_POR_HOJA_FIRMAS} boletas y puede incluir números que todavía no se han usado.",
            "nota", ajustar=True), 0, 0, 1, 3)
        self.desde = restringir(QLineEdit(str(desde)), PATRON_NUMERO)
        self.desde.textChanged.connect(lambda _t: self._actualizar_resumen())
        self.desde.returnPressed.connect(self._generar)
        self._fila(grid, 1, "Desde la boleta", self.desde)
        self.hojas = Desplegable()
        self.hojas.addItems([str(n) for n in range(1, hoja_firmas.MAXIMO_HOJAS + 1)])
        self.hojas.currentIndexChanged.connect(lambda _i: self._actualizar_resumen())
        self._fila(grid, 2, f"Hojas de {config.BOLETAS_POR_HOJA_FIRMAS}", self.hojas)
        self.resumen = texto("", "nota", ajustar=True)
        grid.addWidget(self.resumen, 3, 0, 1, 3)
        grid.setRowStretch(4, 1)
        self.layout_principal.addWidget(contenido, 1)

        barra, botones = barra_botones()
        botones.addStretch(1)
        botones.addWidget(boton("Cerrar", self.close, ancho=100))
        self.generar_button = boton("📄  Generar PDF…", self._generar, "primario", "tinta", ancho=150)
        botones.addWidget(self.generar_button)
        self.layout_principal.addWidget(barra)

    @staticmethod
    def _fila(grid, fila, titulo, campo):
        campo.setFixedWidth(110)
        grid.addWidget(texto(titulo, "etiquetaCampo"), fila, 0)
        grid.addWidget(campo, fila, 1)

    def _paginas(self):
        return hoja_firmas.paginas(hoja_firmas.revisar_inicio(self.desde.text()), self.hojas.currentIndex() + 1)

    def _actualizar_resumen(self):
        """Dice qué boletas saldrán, o qué hay que corregir."""
        try:
            paginas = self._paginas()
        except ValueError as error:
            self.resumen.setText(str(error))
            self.generar_button.setEnabled(False)
            return
        hojas = f"{len(paginas)} hojas" if len(paginas) > 1 else "1 hoja"
        self.resumen.setText(f"Boletas {paginas[0][0]} a {paginas[-1][-1]}, en {hojas}.")
        self.generar_button.setEnabled(True)

    def _generar(self):
        try:
            paginas = self._paginas()
        except ValueError:
            return  # El resumen ya dice qué corregir.
        ruta = dialogos.guardar_archivo(self, "Guardar hoja de firmas",
                                        f"Hoja_de_firmas_{paginas[0][0]}-{paginas[-1][-1]}.pdf",
                                        [("Documento PDF", "*.pdf")])
        if not ruta:
            return
        try:
            boletas = self.repo.all()
        except ErrorDatos as error:
            boletas = []
            dialogos.aviso(self, TITULO, f"{error}\n\nLa hoja saldrá con el carné en blanco en todas las boletas.")
        try:
            hoja_firmas_pdf.generar(ruta, paginas, hoja_firmas.codigos(paginas, boletas))
        except OSError as error:
            dialogos.error(self, TITULO, f"No se pudo generar el PDF: {error}.")
            return
        ofrecer_abrir(self, TITULO, "Hoja de firmas guardada", ruta)
