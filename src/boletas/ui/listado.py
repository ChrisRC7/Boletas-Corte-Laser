"""Listado de boletas: búsqueda, filtro por fase y tabla.

Lo usan la ventana principal (semestre actual) y la consulta de un semestre
cerrado: solo cambia el repositorio. No abre ni modifica boletas; avisa con
señales y quien lo contiene decide qué hacer.

Las boletas se leen todas de una vez y los filtros y búsquedas se hacen sobre
esa copia, así responden al instante aunque el servidor esté lejos.

**Actualización automática** (`activar_actualizacion`): cada
`config.SEGUNDOS_ACTUALIZACION`, y al cambiar de vista o guardar, se revisa en
segundo plano si hay cambios (`repo.estado()`) y, solo si los hay, se vuelven a
leer, conservando la vista, la boleta elegida y el desplazamiento. Si no hay
conexión no se muestra ningún aviso que interrumpa: lo dice `resumen()`.
"""

from PySide6.QtCore import QTimer, Qt, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QHBoxLayout, QLineEdit, QVBoxLayout, QWidget

from .. import bandejas, config
from ..repositorio_base import ErrorDatos, es_provisional
from . import dialogos, theme
from .componentes import boton, tarjeta, texto
from .desplegable import Desplegable
from .segundo_plano import en_segundo_plano
from .tabla import Tabla

FILTRO_TODOS = "Todos"
# Vista que muestra la tabla: (tipo, ...datos).
VISTA_TODAS = ("todas",)


class ListadoBoletas(QWidget):

    activada = Signal(int)          # Número de la boleta con doble clic o Enter.
    seleccion_cambiada = Signal()
    contenido_cambiado = Signal()   # Cambiaron las filas o el estado de la conexión (ver `resumen`).

    def __init__(self, repo, menu=None, vacio="No hay boletas.", padre=None):
        """`menu`: opciones de clic derecho; `vacio`: aviso cuando no hay ninguna boleta."""
        super().__init__(padre)
        self.repo = repo
        self._texto_vacio = vacio
        self._vista = VISTA_TODAS
        self._todas = None          # Todas las boletas leídas (None = todavía no se leyeron).
        self._boletas = []          # Las de la vista actual.
        self._conteos = {}
        self._huella = None         # De los datos que se muestran (None = releer en la próxima revisión).
        self._turno = 0             # Sube con cada lectura directa: descarta revisiones anteriores a ella.
        self._revisando = False
        self._revisar_otra_vez = False
        self._sin_conexion = False
        self._nombre_semestre = ""  # Solo si el semestre en curso es uno reabierto.

        columna = QVBoxLayout(self)
        columna.setContentsMargins(16, 14, 16, 12)
        columna.setSpacing(10)
        columna.addLayout(self._build_busqueda())
        columna.addLayout(self._build_filtros())
        columna.addWidget(self._build_tabla(menu), 1)

    # --- Construcción -------------------------------------------------------
    def _build_busqueda(self):
        fila = QHBoxLayout()
        fila.setSpacing(8)
        fila.addWidget(texto("Buscar por", "etiquetaCampo"))

        self.search_field = Desplegable()
        self.search_field.addItems(config.CAMPOS_BUSQUEDA)
        self.search_field.setMinimumWidth(140)
        self.search_field.currentTextChanged.connect(lambda _t: self._actualizar_ayuda_busqueda())
        fila.addWidget(self.search_field)

        self.search_entry = QLineEdit()
        self.search_entry.setClearButtonEnabled(True)
        self.search_entry.returnPressed.connect(self.buscar)
        QShortcut(QKeySequence(Qt.Key_Escape), self.search_entry, activated=self.mostrar_todas,
                  context=Qt.WidgetShortcut)
        self._actualizar_ayuda_busqueda()
        fila.addWidget(self.search_entry, 1)

        fila.addWidget(boton("Buscar", self.buscar, "primario", "tinta", ancho=90))
        fila.addWidget(boton("✕  Quitar búsqueda", self.mostrar_todas))
        return fila

    def _build_filtros(self):
        fila = QHBoxLayout()
        fila.setSpacing(6)
        fila.addWidget(texto("Ver fase", "etiquetaCampo"))
        fila.addSpacing(4)
        # El filtro activo se ve con su color completo; los demás, atenuados.
        # Cada pastilla muestra cuántas boletas hay en esa fase.
        self.filter_buttons = {}
        opciones = [(FILTRO_TODOS, "neutro")] + [(fase, theme.color_fase(i))
                                                for i, fase in enumerate(config.FASES)]
        for fase, color in opciones:
            if fase == FILTRO_TODOS:
                accion = self.mostrar_todas
            else:
                accion = lambda f=fase: self.filtrar(f)
            pastilla = boton(fase, accion)
            theme.marcar(pastilla, variante="", chip=True, color=color, activo=False)
            fila.addWidget(pastilla)
            self.filter_buttons[fase] = pastilla
        fila.addStretch(1)
        return fila

    def _build_tabla(self, menu):
        marco, layout = tarjeta(margen=1)
        # El ID va siempre primero: las acciones lo leen de la columna 0.
        self.tree = Tabla([("Boleta", 80, "center"), ("Usuario", 250, "w"), ("Cuenta", 160, "w"),
                           ("Recibida", 110, "center"), ("Fase actual", 200, "w"), ("Tipo de uso", 190, "w")],
                          alternar=False, alto_fila=34)
        self.tree.activada.connect(self._al_activar)
        self.tree.seleccion_cambiada.connect(self.seleccion_cambiada)
        if menu:
            self.tree.menu_contextual(menu)
        layout.addWidget(self.tree)
        return marco

    # --- Boleta elegida -------------------------------------------------------
    def _al_activar(self, _fila):
        boleta_id = self.id_elegido()
        if boleta_id is not None:
            self.activada.emit(boleta_id)

    def id_elegido(self):
        """Número de la boleta elegida en la tabla (o None)."""
        valor = self.tree.valor_elegido(0)
        try:
            return int(valor) if valor not in (None, '') else None
        except (TypeError, ValueError):
            return None

    def nombre_elegido(self):
        """Usuario de la boleta elegida (o None)."""
        return self.tree.valor_elegido(1)

    # --- Consultas del operador -------------------------------------------------
    def enfocar_busqueda(self):
        self.search_entry.setFocus()
        self.search_entry.selectAll()

    def _actualizar_ayuda_busqueda(self):
        """El texto de ayuda del cuadro de búsqueda dice qué se espera según el campo elegido."""
        self.search_entry.setPlaceholderText(
            f"Escriba lo que busca en «{self.search_field.currentText()}» y pulse Enter")

    def buscar(self):
        termino = self.search_entry.text().strip()
        if termino:
            self._mostrar_vista(("buscar", self.search_field.currentText(), termino))
        else:
            # Buscar sin texto equivale a ver todas (sin ventana de aviso).
            self.mostrar_todas()

    def mostrar_todas(self, releer=False):
        """Quita filtros y búsqueda. Con `releer` espera a tener los datos al día (avisa si falla)."""
        self.search_entry.clear()
        self._mostrar_vista(VISTA_TODAS, releer)

    def filtrar(self, fase):
        self._mostrar_vista(("fase", fase))

    def _mostrar_vista(self, vista, releer=False):
        """Muestra `vista` al momento con lo ya leído y revisa en segundo plano si hay algo más nuevo."""
        self._vista = vista
        if self._todas is not None and not releer:
            self._pintar(self._de_la_vista())
            self.revisar_cambios()
            return
        self._turno += 1
        try:
            self._recibir(*self._leer())
            self._sin_conexion = False
        except ErrorDatos as error:
            dialogos.error(self, "Base de datos", str(error))
            self._huella = None
        self._pintar(self._de_la_vista())

    def _leer(self):
        """(estado, todas las boletas). Se puede llamar desde otro hilo."""
        estado = self.repo.estado()  # Antes de leer: un cambio en medio se ve en la próxima revisión.
        return estado, self.repo.all()

    def _recibir(self, estado, todas):
        self._huella, self._nombre_semestre = estado['huella'], estado['nombre']
        self._todas = todas
        self._contar(todas)

    def _de_la_vista(self):
        """Las boletas de la vista actual, de entre las ya leídas."""
        todas = self._todas or []
        if self._vista[0] == "fase":
            return self.repo.filter_by_phase(self._vista[1], todas)
        if self._vista[0] == "buscar":
            return self.repo.search(self._vista[1], self._vista[2], todas)
        return todas

    # --- Actualización automática -------------------------------------------------
    def activar_actualizacion(self):
        """Revisa cada cierto tiempo si hay boletas nuevas o cambiadas (p. ej. desde otra PC)."""
        self._reloj = QTimer(self)
        self._reloj.timeout.connect(self.revisar_cambios)
        self._reloj.start(int(config.SEGUNDOS_ACTUALIZACION * 1000))

    def revisar_cambios(self):
        """Si cambiaron los datos, los vuelve a leer sin molestar al operador."""
        if self._revisando:
            self._revisar_otra_vez = True  # La que está en curso pudo leer antes del último cambio.
            return
        self._revisando, self._revisar_otra_vez = True, False
        turno, conocida = self._turno, self._huella

        def tarea():
            try:
                estado = self.repo.estado()
                if estado['huella'] is not None and estado['huella'] == conocida:
                    return True, None
                return True, (estado, self.repo.all())
            except ErrorDatos:
                return False, None

        en_segundo_plano(self, tarea, lambda resultado: self._aplicar_revision(turno, resultado))

    def _aplicar_revision(self, turno, resultado):
        self._revisando = False
        conectado, datos = resultado or (False, None)
        if conectado == self._sin_conexion:
            self._sin_conexion = not conectado
            self.contenido_cambiado.emit()
        if self._revisar_otra_vez and conectado:
            self.revisar_cambios()
        if datos is None or turno != self._turno:
            return  # Sin cambios, o ya se leyeron otros más nuevos.
        self._recibir(*datos)
        boletas = self._de_la_vista()
        if boletas == self._boletas:
            self._marcar_filtro()
            self.contenido_cambiado.emit()
            return
        elegida, posicion = self.id_elegido(), self.tree.verticalScrollBar().value()
        self._pintar(boletas)
        for fila, boleta in enumerate(boletas):
            if elegida is not None and int(boleta.get('ID Boleta') or 0) == elegida:
                self.tree.elegir(fila)
                break
        self.tree.verticalScrollBar().setValue(posicion)

    # --- Pintado ------------------------------------------------------------------
    def _contar(self, boletas):
        """Cuántas boletas hay en cada fase (se muestra en las pastillas del filtro)."""
        self._conteos = {fase: 0 for fase in config.FASES}
        for boleta in boletas:
            fase = str(boleta.get('Fase Actual', ''))
            if fase in self._conteos:
                self._conteos[fase] += 1
        self._conteos[FILTRO_TODOS] = len(boletas)

    def _marcar_filtro(self):
        """Resalta el botón del filtro activo (ninguno tras una búsqueda) y pone los conteos."""
        activa = {"todas": FILTRO_TODOS, "fase": self._vista[-1]}.get(self._vista[0])
        for nombre, pastilla in self.filter_buttons.items():
            activo = nombre == activa
            pastilla.setText(f"{'✔  ' if activo else ''}{nombre}   {self._conteos.get(nombre, 0)}")
            theme.marcar(pastilla, activo=activo)

    def _aviso_vacio(self):
        if self._vista[0] == "fase":
            return f"No hay boletas en «{self._vista[1]}»."
        if self._vista[0] == "buscar":
            return (f"Ninguna boleta coincide con «{self._vista[2]}» en {self._vista[1]}.\n"
                    "Revise el texto o elija otro campo en «Buscar por».")
        return self._texto_vacio

    def _pintar(self, boletas):
        self._boletas = boletas
        self._marcar_filtro()
        filas, fondos = [], []
        tintes = {fase: theme.lighten(color, 0.84) for fase, color in zip(config.FASES, theme.PHASE_COLORS)}
        for boleta in boletas:
            fase = str(boleta.get('Fase Actual', ''))
            lista = bandejas.de(boleta) if fase == config.FASE_REIMPRESION else []
            avance = f"{fase} · {len(bandejas.con_estado(lista, bandejas.IMPRESA))} de {len(lista)}" if lista else fase
            if es_provisional(boleta.get('ID Boleta')):
                avance += " · sin enviar"  # Se creó sin conexión: el número es provisional.
            filas.append((boleta.get('ID Boleta', ''), boleta.get('Nombre_Usuario', ''), boleta.get('Cuenta', ''),
                          boleta.get('F1_Fecha', ''), avance, boleta.get('Uso', '')))
            # Cada fila lleva un tinte suave del color de su fase.
            fondos.append(tintes.get(fase))
        self.tree.mostrar(filas, fondos=fondos, vacio=self._aviso_vacio())
        self.contenido_cambiado.emit()

    def resumen(self):
        """Texto para la barra inferior: cantidad de boletas y, si pasa, que no hay conexión."""
        cantidad = len(self._boletas)
        if self._sin_conexion:
            return "⚠ Sin conexión con los datos: la lista puede no estar al día. Se reintenta sola."
        reabierto = f"🔓 Semestre reabierto: {self._nombre_semestre}.  " if self._nombre_semestre else ""
        return (f"{reabierto}{cantidad} boleta{'s' if cantidad != 1 else ''} en la lista. "
                "Doble clic en una fila para abrirla.")
