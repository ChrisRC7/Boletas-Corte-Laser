"""Ventana «Historial y demanda»: dos pestañas de consulta (solo lectura).

- **Historial de impresiones**: cada vez que una pieza se puso en una
  impresora (`historial.impresiones`), con filtros por impresora, material,
  color y un texto (boleta, carné, usuario, pieza, operador o motivo). Doble
  clic o «Abrir boleta» abre la boleta elegida.
- **Demanda de material**: por material y color (`demanda.calcular`), cuánto
  hay pendiente de imprimir, en impresión y lo consumido. Al elegir una fila se
  listan las boletas pendientes de ese filamento (que también se pueden abrir).

Los datos se leen al abrir y con «🔄 Actualizar». Las columnas se pueden
ordenar con un clic en su título.
"""

from PySide6.QtWidgets import QHBoxLayout, QLineEdit, QTabWidget, QVBoxLayout, QWidget

from .. import demanda, historial
from ..repositorio_base import ErrorDatos
from . import dialogos, theme
from .componentes import Ventana, barra_botones, boton, encabezado, texto
from .desplegable import Desplegable
from .tabla import Tabla

COLOR = theme.color_fase(2)
TODOS = "Todos"
PESTANA_HISTORIAL = 0


def _gramos(valor):
    return f"{valor:,.1f}" if valor else ""


class HistorialWindow(Ventana):

    def __init__(self, parent_app, abrir_boleta=None):
        super().__init__(parent_app, "Historial de impresiones y demanda de material", 1260, 720,
                         min_ancho=950, min_alto=480)
        self.parent_app = parent_app
        self.abrir_boleta = abrir_boleta
        self.registros = []
        self.impresiones = []
        self.demandas = []

        self._construir()
        self.actualizar()

    # --- Construcción -------------------------------------------------------
    def _construir(self):
        cabecera, _fila = encabezado("HISTORIAL Y DEMANDA", COLOR)
        self.layout_principal.addWidget(cabecera)

        contenido = QWidget()
        contenido.setObjectName("fondo")
        columna = QVBoxLayout(contenido)
        columna.setContentsMargins(14, 12, 14, 10)
        self.pestanas = QTabWidget()
        theme.marcar(self.pestanas, color=COLOR)
        self.pestanas.addTab(self._construir_historial(), "Historial de impresiones")
        self.pestanas.addTab(self._construir_demanda(), "Demanda de material")
        self.pestanas.currentChanged.connect(lambda _i: self._actualizar_boton_abrir())
        columna.addWidget(self.pestanas)
        self.layout_principal.addWidget(contenido, 1)

        # Abajo: Actualizar a la izquierda; Cerrar y la acción principal (Abrir boleta) a la derecha.
        barra, botones = barra_botones()
        botones.addWidget(boton("🔄  Actualizar", self.actualizar))
        botones.addSpacing(8)
        botones.addWidget(texto("Elija una fila y pulse «Abrir boleta» (o haga doble clic).", "nota"))
        botones.addStretch(1)
        botones.addWidget(boton("Cerrar", self.close, ancho=100))
        self.abrir_button = boton("Abrir boleta", self._abrir_seleccionada, "primario", "tinta", ancho=130)
        botones.addWidget(self.abrir_button)
        self.layout_principal.addWidget(barra)
        self._actualizar_boton_abrir()

    @staticmethod
    def _pagina():
        pagina = QWidget()
        pagina.setObjectName("pagina")
        columna = QVBoxLayout(pagina)
        columna.setContentsMargins(12, 12, 12, 12)
        columna.setSpacing(8)
        return pagina, columna

    def _construir_historial(self):
        pagina, columna = self._pagina()
        filtros = QHBoxLayout()
        filtros.setSpacing(6)
        self.filtro_menus = {}
        for clave, titulo, ancho in (('impresora', "Impresora", 110), ('material', "Material", 130),
                                     ('color', "Color", 140)):
            filtros.addWidget(texto(titulo, "etiquetaCampo"))
            menu = Desplegable()
            menu.addItem(TODOS)
            menu.setFixedWidth(ancho)
            menu.activated.connect(lambda _i: self._mostrar_historial())
            filtros.addWidget(menu)
            filtros.addSpacing(8)
            self.filtro_menus[clave] = menu
        filtros.addWidget(texto("Buscar", "etiquetaCampo"))
        self.texto_busqueda = QLineEdit()
        self.texto_busqueda.setPlaceholderText("Boleta, carné, usuario, motivo…")
        self.texto_busqueda.setClearButtonEnabled(True)
        self.texto_busqueda.setFixedWidth(240)
        self.texto_busqueda.textChanged.connect(lambda _t: self._mostrar_historial())
        filtros.addWidget(self.texto_busqueda)
        filtros.addWidget(boton("✕  Quitar filtros", self._limpiar_filtros))
        filtros.addStretch(1)
        self.historial_total = texto("", "etiquetaCampo")
        filtros.addWidget(self.historial_total)
        columna.addLayout(filtros)

        self.tabla_historial = Tabla([
            ("Fecha", 90, "center"), ("Hora", 80, "center"), ("Boleta", 65, "center"), ("Bandeja", 70, "center"),
            ("Impresora", 120, "w"),
            ("Material", 85, "center"), ("Color", 95, "center"), ("Gramos", 70, "center"),
            ("Tiempo", 65, "center"), ("Operador", 110, "w"), ("Usuario", 150, "w"), ("Carné", 80, "center"),
            ("Resultado", 100, "center"), ("Motivo de reimpresión", 200, "w")])
        self.tabla_historial.activada.connect(self._abrir_desde_historial)
        self.tabla_historial.seleccion_cambiada.connect(self._actualizar_boton_abrir)
        columna.addWidget(self.tabla_historial, 1)
        return pagina

    def _construir_demanda(self):
        pagina, columna = self._pagina()
        columna.addWidget(texto(
            f"Pendiente = aún no se ha puesto a imprimir (sin canceladas; las reimpresiones vuelven a contar). "
            f"Consumido = gramos de todas las impresiones del historial; «{demanda.DIAS_RECIENTES} días» = "
            "las puestas en ese periodo. Seleccione una fila para ver sus boletas pendientes.",
            "nota", ajustar=True))

        self.tabla_demanda = Tabla([
            ("Material", 100, "w"), ("Color", 110, "w"), ("Disponible", 85, "center"),
            ("Boletas pendientes", 130, "center"), ("Gramos pendientes", 130, "center"), ("Rollos", 65, "center"),
            ("Sin gramos", 85, "center"), ("En impresión", 100, "center"),
            (f"Consumido {demanda.DIAS_RECIENTES} días", 135, "center"), ("Consumido total", 120, "center"),
            ("Impresiones", 90, "center")])
        self.tabla_demanda.seleccion_cambiada.connect(self._mostrar_detalle_demanda)
        columna.addWidget(self.tabla_demanda, 3)

        columna.addWidget(texto("BOLETAS PENDIENTES DEL FILAMENTO SELECCIONADO", "etiquetaCampo"))
        self.tabla_detalle = Tabla([("Boleta", 65, "center"), ("Fase", 190, "w"), ("Usuario", 230, "w"),
                                    ("Gramos", 80, "center"), ("Tiempo", 75, "center"), ("Uso", 200, "w")])
        self.tabla_detalle.activada.connect(self._abrir_desde_detalle)
        self.tabla_detalle.seleccion_cambiada.connect(self._actualizar_boton_abrir)
        columna.addWidget(self.tabla_detalle, 2)
        return pagina

    # --- Datos -----------------------------------------------------------------
    def actualizar(self):
        try:
            self.registros = self.parent_app.repo.registros()
        except ErrorDatos as error:
            dialogos.error(self, "Base de datos", str(error))
            return
        self.impresiones = historial.impresiones(self.registros)
        self.demandas = demanda.calcular(self.registros)
        for clave, menu in self.filtro_menus.items():
            actual = menu.currentText()
            opciones = [TODOS] + [str(v) for v in historial.valores(self.impresiones, clave)]
            menu.clear()
            menu.addItems(opciones)
            menu.setCurrentText(actual if actual in opciones else TODOS)
        self._mostrar_historial()
        self._mostrar_demanda()

    def _limpiar_filtros(self):
        for menu in self.filtro_menus.values():
            menu.setCurrentText(TODOS)
        self.texto_busqueda.clear()
        self._mostrar_historial()

    def _filtro(self, clave):
        valor = self.filtro_menus[clave].currentText()
        return None if valor == TODOS else valor

    def _mostrar_historial(self):
        lista = historial.filtrar(self.impresiones, impresora=self._filtro('impresora'),
                                  material=self._filtro('material'), color=self._filtro('color'),
                                  texto=self.texto_busqueda.text())
        filas, colores = [], []
        for i in lista:
            impresora = f"{i.impresora} · {i.tipo_impresora}" if i.tipo_impresora else i.impresora
            filas.append((i.fecha, i.hora, i.boleta, i.bandeja, impresora, i.material, i.color, _gramos(i.gramos), i.tiempo,
                          i.operador, i.usuario, i.carne, i.resultado, i.motivo))
            colores.append(theme.ACCENT_RED if i.resultado == historial.REIMPRESA else None)
        if not self.impresiones:
            aviso = ("Todavía no hay impresiones registradas.\n"
                     "Aparecen aquí cuando a una boleta se le elige impresora en la Fase 3.")
        else:
            aviso = "Ninguna impresión coincide con los filtros.\nPulse «✕ Quitar filtros» para ver todas."
        self.tabla_historial.mostrar(filas, colores_texto=colores, vacio=aviso)
        gramos = sum(i.gramos or 0 for i in lista)
        self.historial_total.setText(f"{len(lista)} impresiones · {gramos:,.1f} g")
        self._actualizar_boton_abrir()

    def _mostrar_demanda(self):
        filas, colores = [], []
        for d in self.demandas:
            disponible = {True: "Sí", False: "Agotado", None: "—"}[d.disponible]
            filas.append((d.material, d.color, disponible, len(d.pendientes) or "", _gramos(d.gramos_pendientes),
                          d.rollos or "", d.sin_gramos or "", len(d.en_impresion) or "",
                          _gramos(d.consumido_reciente), _gramos(d.consumido), d.impresiones or ""))
            colores.append(theme.ACCENT_RED if d.disponible is False and d.pendientes else None)
        self.tabla_demanda.mostrar(filas, colores_texto=colores,
                                   vacio="Todavía no hay material pendiente ni consumido.")
        self._mostrar_detalle_demanda()

    def _mostrar_detalle_demanda(self):
        fila = self.tabla_demanda.fila_elegida()
        filas = []
        if fila is not None:
            d = self.demandas[fila]
            por_numero = {int(r.get('ID Boleta') or 0): r for r in self.registros}
            for numero in d.pendientes:
                r = por_numero.get(numero, {})
                gramos, tiempo = demanda.pendiente_de(r)
                filas.append((numero, r.get('Fase Actual', ''), r.get('Nombre_Usuario', '') or r.get('Cuenta', ''),
                              gramos, tiempo, r.get('Uso', '')))
        vacio = "Elija un filamento arriba para ver sus boletas pendientes." if fila is None else \
            "Este filamento no tiene boletas pendientes."
        self.tabla_detalle.mostrar(filas, vacio=vacio)
        self._actualizar_boton_abrir()

    # --- Abrir boletas -----------------------------------------------------------
    def _boleta_elegida(self):
        """Número de la boleta elegida en la pestaña visible (o None).

        En el historial la boleta es la 3.ª columna; en la demanda, la 1.ª de
        la lista de boletas pendientes del filamento.
        """
        if self.pestanas.currentIndex() == PESTANA_HISTORIAL:
            valor = self.tabla_historial.valor_elegido(2)
        else:
            valor = self.tabla_detalle.valor_elegido(0)
        try:
            return int(valor)
        except (TypeError, ValueError):
            return None

    def _actualizar_boton_abrir(self):
        if hasattr(self, 'abrir_button'):
            self.abrir_button.setEnabled(bool(self.abrir_boleta) and self._boleta_elegida() is not None)

    def _abrir_seleccionada(self):
        numero = self._boleta_elegida()
        if numero is not None and self.abrir_boleta:
            self.abrir_boleta(numero)

    def _abrir_desde_historial(self, fila):
        if self.abrir_boleta:
            self.abrir_boleta(int(self.tabla_historial.fila(fila)[2]))

    def _abrir_desde_detalle(self, fila):
        if self.abrir_boleta:
            self.abrir_boleta(int(self.tabla_detalle.fila(fila)[0]))
