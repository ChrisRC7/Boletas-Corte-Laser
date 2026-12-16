"""Clase base de una sección (fase) desplegable del formulario de boletas.

Cada fase del proceso es una subclase de `PhaseSection` en su propio archivo. La
clase encapsula TODO lo de esa fase: los widgets, sus callbacks y cómo se cargan
y guardan sus datos. Así, para cambiar o añadir una fase basta con tocar (o
crear) un único archivo y registrarlo en `phases/__init__.py`, sin tocar el
código de las demás fases ni el del formulario.

Visualmente cada fase es una barra de color (como en la boleta impresa) que al
hacer clic despliega u oculta su contenido. Una fase cuyas fases previas no
están completas está **bloqueada** (🔒, barra atenuada); en cuanto se
completan, un clic en su barra la abre y la hace la fase actual.

Los datos de la fase viven en variables (`form.vars`, ver `ui/variables.py`)
enlazadas a los widgets: la lógica de cada fase lee y escribe las variables.

Contrato que puede implementar cada fase:
    index              -> índice de la fase (0..5), enlaza con config.FASES (obligatorio)
    build_widgets(f)   -> construye los widgets dentro del marco `f` (obligatorio)
    on_populate(data)  -> carga datos específicos al editar una boleta (opcional)
    on_collect(out)    -> añade datos específicos al diccionario a guardar (opcional)
    on_valores_externos(claves) -> reacciona a variables llenadas desde fuera,
                          p. ej. desde PrusaSlicer (opcional)
    falta_para_avanzar() -> lo que falta para pasar a la fase siguiente pero no
                          impide guardar (opcional)
    nombre_campo(clave) -> cómo se llama un campo obligatorio vacío (opcional)
    problemas()        -> errores propios de la fase que impiden avanzar o
                          guardar (opcional)

El título y el color de la barra salen de config.FASES y theme.PHASE_COLORS.
"""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QCheckBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
                               QPlainTextEdit, QRadioButton, QVBoxLayout, QWidget)

from ... import config
from ...fechas import normalizar_fecha, normalizar_hora
from .. import dialogos, theme
from ..componentes import boton, texto
from ..enlaces import (GrupoOpciones, al_perder_foco, enlazar_casilla, enlazar_texto, enlazar_texto_largo,
                       restringir)
from ..variables import Variable, VariableBool

# Columnas de la cuadrícula de cada sección:  etiqueta | campo | etiqueta | campo
LABEL_COLUMNS = (0, 2)
FIELD_COLUMNS = (1, 3)
ANCHO_ETIQUETA = 190  # Igual en todas las fases, para que los campos queden alineados.

# Lo que se puede escribir (o pegar) en los campos con formato fijo. Los
# patrones validan el texto completo mientras se teclea, así que aceptan
# valores a medio escribir.
PATRON_FECHA = r"[\d/]{0,10}"                                      # dd/mm/aaaa
PATRON_HORA = r"[\d:]{0,5}|\d{1,2}:\d{2}(\s?[aApP]\.?\s?[mM]?\.?|\s)"  # hh:mm am/pm (am/pm tras hh:mm)
PATRON_DIAS = r"\d{0,2}"                                           # tiempo: días
PATRON_HORAS = r"\d{0,3}"                                          # tiempo: horas (30 -> 1 d 6 h)
PATRON_MINUTOS = r"\d{0,4}"                                        # tiempo: minutos (90 -> 1 h 30)
PATRON_ENTERO = r"\d{0,4}"                                         # cantidades (copias)
PATRON_DECIMAL = r"\d{0,6}([.,]\d{0,2})?"                          # gramos (12.5 o 12,5)
PATRON_TELEFONO = r"[\d\s+()-]{0,20}"                              # dígitos, espacios, +, -, ()


class EncabezadoFase(QFrame):
    """Barra de color de una fase: flecha o candado, título e insignias. Se pulsa como un botón."""

    pulsado = Signal()

    def __init__(self, color):
        super().__init__()
        self.setObjectName("encabezadoFase")
        theme.marcar(self, color=color, abierta=False, bloqueada=False)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setMinimumHeight(42)
        fila = QHBoxLayout(self)
        fila.setContentsMargins(16, 6, 12, 6)
        fila.setSpacing(10)
        self.flecha = QLabel()
        self.flecha.setFixedWidth(22)
        self.titulo = QLabel()
        self.titulo.setObjectName("tituloFase")
        self.completa = QLabel("✓  Completa")
        self.actual = QLabel("●  Fase actual")
        for insignia in (self.completa, self.actual):
            insignia.setObjectName("insignia")
        fila.addWidget(self.flecha)
        fila.addWidget(self.titulo)
        fila.addStretch(1)
        fila.addWidget(self.completa)
        fila.addWidget(self.actual)

    def actualizar(self, titulo, abierta, bloqueada, completa, actual):
        self.flecha.setText("🔒" if bloqueada else ("▼" if abierta else "▶"))
        self.titulo.setText(titulo)
        self.completa.setVisible(completa)
        self.actual.setVisible(actual)
        self.setToolTip("Complete primero las fases anteriores" if bloqueada else "")
        if self.property("abierta") != abierta or self.property("bloqueada") != bloqueada:
            theme.marcar(self, abierta=abierta, bloqueada=bloqueada)

    def mouseReleaseEvent(self, evento):
        if evento.button() == Qt.LeftButton and self.rect().contains(evento.position().toPoint()):
            self.pulsado.emit()
        super().mouseReleaseEvent(evento)

    def keyPressEvent(self, evento):
        if evento.key() in (Qt.Key_Space, Qt.Key_Return, Qt.Key_Enter):
            self.pulsado.emit()
            return
        super().keyPressEvent(evento)


class Celda(QWidget):
    """Grupo de widgets dentro de una celda de la sección (en una cuadrícula propia, alineada a la izquierda)."""

    def __init__(self):
        super().__init__()
        self.grid = QGridLayout(self)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setHorizontalSpacing(10)
        self.grid.setVerticalSpacing(2)
        self.grid.setColumnStretch(99, 1)  # Lo que sobra queda a la derecha.
        self._siguiente = 0

    def poner(self, widget, fila=0, columna=None, colspan=1, estirar=False):
        """Añade `widget`; sin `columna`, a la derecha del último puesto en la fila 0."""
        if columna is None:
            columna = self._siguiente
        self._siguiente = max(self._siguiente, columna + colspan)
        if estirar:
            self.grid.setColumnStretch(columna, 1)
            self.grid.setColumnStretch(99, 0)
            self.grid.addWidget(widget, fila, columna, 1, colspan)
        else:
            self.grid.addWidget(widget, fila, columna, 1, colspan, Qt.AlignLeft | Qt.AlignVCenter)
        return widget


class PhaseSection:
    index = None

    def __init__(self, form):
        # `form` es la BoletaForm anfitriona: da acceso a las variables
        # compartidas (form.vars) y a utilidades comunes (set_datetime, etc.).
        self.form = form
        self.expanded = False
        self._next_grid_row = 0
        self._campos_fecha = []      # Campos FECHA y HORA de la fase.
        self._fecha_a_mano = False   # El operador escribió la fecha u hora (o pulsó «Ahora»).

    @property
    def vars(self):
        return self.form.vars

    @property
    def title(self):
        return f"FASE {config.FASES[self.index].upper()}"

    @property
    def color(self):
        return theme.PHASE_COLORS[self.index]

    @property
    def color_nombre(self):
        """Nombre del color de la fase para la hoja de estilos (p. ej. "fase2")."""
        return theme.color_fase(self.index)

    # --- Andamiaje de la sección desplegable ----------------------------------
    def build(self, layout_padre):
        self.container = QWidget()
        columna = QVBoxLayout(self.container)
        columna.setContentsMargins(0, 0, 0, 0)
        columna.setSpacing(0)

        self.header = EncabezadoFase(self.color_nombre)
        self.header.pulsado.connect(self.toggle)
        columna.addWidget(self.header)

        self.body = QFrame()
        self.body.setObjectName("cuerpoFase")
        theme.marcar(self.body, color=self.color_nombre)
        self.grid = QGridLayout(self.body)
        self.grid.setContentsMargins(16, 6, 16, 10)
        self.grid.setHorizontalSpacing(12)
        self.grid.setVerticalSpacing(7)
        for col in LABEL_COLUMNS:
            self.grid.setColumnMinimumWidth(col, ANCHO_ETIQUETA)
            self.grid.setColumnStretch(col, 0)
        for col in FIELD_COLUMNS:
            self.grid.setColumnStretch(col, 1)
        self.body.hide()
        columna.addWidget(self.body)

        self.build_widgets(self.body)
        self._llenar_fecha_al_editar()

        operador = self.vars.get(f'F{self.index + 1}_Operador')
        if operador is not None:
            operador.observar(self.refresh_header)
        layout_padre.addWidget(self.container)
        self.refresh_header()

    def build_widgets(self, frame):
        raise NotImplementedError

    # --- Fecha y hora automáticas -----------------------------------------------
    def _llenar_fecha_al_editar(self):
        """Cuando el operador cambia cualquier campo de la fase, pone la fecha y hora si están vacías.

        Solo usa señales del operador: cargar una boleta o llenar datos desde
        PrusaSlicer no pone la hora.
        """
        for campo in self.body.findChildren(QLineEdit):
            if campo not in self._campos_fecha:
                campo.textEdited.connect(lambda _texto: self.fecha_si_vacia())
        for opcion in self.body.findChildren(QCheckBox) + self.body.findChildren(QRadioButton):
            opcion.clicked.connect(lambda _marcada=False: self.fecha_si_vacia())
        for cuadro in self.body.findChildren(QPlainTextEdit):
            # QPlainTextEdit no distingue quién cambió el texto: si lo escribe el operador, tiene el foco.
            cuadro.textChanged.connect(lambda c=cuadro: self.fecha_si_vacia() if c.hasFocus() else None)

    def fecha_si_vacia(self):
        """Pone la fecha y hora de ahora solo si las dos están vacías."""
        claves = [f'F{self.index + 1}_{parte}' for parte in ('Fecha', 'Hora')]
        if not any(self.vars[clave].get().strip() for clave in claves):
            self.form.set_datetime(*claves)

    def _marcar_fecha_a_mano(self):
        self._fecha_a_mano = True

    def is_locked(self):
        """True si la fase todavía no se puede usar (está después de la actual)."""
        return not self.form.phase_accessible(self.index)

    def toggle(self):
        if self.expanded:
            self.collapse()
        elif self.is_locked():
            pendiente = self.form.primera_fase_incompleta(self.index)
            pendiente = config.FASES[pendiente if pendiente is not None else self.form.current_index()]
            faltan = self.form.falta_para_avanzar(config.FASES.index(pendiente))
            dialogos.info(
                self.form, "Fase bloqueada",
                f"Primero complete la fase «{pendiente}».\n\nFaltan:\n"
                + "\n".join(f"• {campo}" for campo in faltan),
            )
        else:
            self.form.open_phase(self.index)

    def expand(self):
        if not self.expanded and not self.is_locked():
            self.body.show()
            self.expanded = True
            self.refresh_header()

    def collapse(self):
        if self.expanded:
            self.body.hide()
            self.expanded = False
            self.refresh_header()

    def refresh_header(self):
        """Actualiza la barra: flecha o candado, ✓ si tiene operador y no le falta nada, y marca de fase actual."""
        self.header.actualizar(self.title, abierta=self.expanded, bloqueada=self.is_locked(),
                               completa=self.is_started() and not self.falta_para_avanzar(), actual=self.form.current_index() == self.index)

    def is_started(self):
        operador = self.vars.get(f'F{self.index + 1}_Operador')
        return operador is not None and bool(operador.get().strip())

    # --- Hooks opcionales (por defecto no hacen nada) ---------------------
    def on_populate(self, boleta_data):
        """Carga específica de la fase al abrir una boleta para editar."""

    def on_collect(self, form_data):
        """Añade datos específicos de la fase al diccionario que se guardará."""

    def on_valores_externos(self, claves):
        """Se llama tras llenar `vars[clave]` desde fuera (p. ej. PrusaSlicer) para refrescar la fase."""

    def falta_para_avanzar(self):
        """Lo que falta para pasar a la fase siguiente (además de los obligatorios).

        A diferencia de `problemas`, no impide guardar: p. ej. con varias bandejas
        se puede guardar con unas impresas y otras pendientes.
        """
        return []

    def nombre_campo(self, clave):
        """Nombre legible de un campo obligatorio de la fase."""
        return config.FIELD_NAMES.get(clave, clave)

    def problemas(self):
        """Errores propios de la fase (además de obligatorios y fecha/hora), como textos legibles."""
        return []

    # --- Filas de la cuadrícula -------------------------------------------
    def new_row(self):
        """Devuelve el número de la siguiente fila, separada de la anterior por una línea."""
        if self._next_grid_row > 0:
            linea = QFrame()
            linea.setObjectName("lineaFila")
            linea.setFixedHeight(1)
            self.grid.addWidget(linea, self._next_grid_row, 0, 1, 4)
            self._next_grid_row += 1
        row = self._next_grid_row
        self._next_grid_row += 1
        return row

    def poner(self, widget, row, col, colspan=1, estirar=True):
        """Coloca `widget` en la cuadrícula de la sección (estirado o alineado a la izquierda)."""
        alineacion = Qt.Alignment() if estirar else Qt.AlignLeft | Qt.AlignVCenter
        self.grid.addWidget(widget, row, col, 1, colspan, alineacion)
        return widget

    # --- Constructores de campos reutilizables ----------------------------
    def label(self, row, col, text, hint=None):
        """Etiqueta en mayúsculas con un texto de ayuda opcional debajo."""
        celda = QWidget()
        columna = QVBoxLayout(celda)
        columna.setContentsMargins(0, 2, 0, 2)
        columna.setSpacing(1)
        columna.addWidget(texto(text, "etiquetaCampo"))
        if hint:
            columna.addWidget(texto(hint, "ayuda"))
        self.grid.addWidget(celda, row, col, Qt.AlignLeft | Qt.AlignVCenter)
        return celda

    def entry(self, key, ancho=None, estado="normal"):
        """Campo de texto ligado a una variable nueva registrada en `vars[key]`.

        `estado`: "normal", "disabled" (atenuado) o "readonly" (se ve, no se escribe).
        """
        self.vars[key] = Variable()
        campo = enlazar_texto(QLineEdit(), self.vars[key])
        if ancho:
            campo.setFixedWidth(ancho)
        campo.setEnabled(estado != "disabled")
        campo.setReadOnly(estado == "readonly")
        return campo

    @staticmethod
    def restringir(campo, patron):
        """Solo deja escribir o pegar en `campo` textos que cumplan `patron` (ver `enlaces.restringir`)."""
        return restringir(campo, patron)

    def field(self, row, col, key, text, hint=None, colspan=1, **kwargs):
        """Etiqueta + campo de texto en la cuadrícula. Devuelve el QLineEdit."""
        self.label(row, col, text, hint)
        widget = self.entry(key, **kwargs)
        self.grid.addWidget(widget, row, col + 1, 1, colspan)
        return widget

    def cell(self, row, col, colspan=1, sticky="w"):
        """`Celda` para agrupar varios widgets en una celda de la cuadrícula."""
        celda = Celda()
        self.poner(celda, row, col, colspan, estirar=sticky == "ew")
        return celda

    def boton_fase(self, text, al_pulsar=None, ancho=None):
        """Botón relleno con el color de la fase (p. ej. «Ahora», «+ Registrar fallo»)."""
        return boton(text, al_pulsar, "primario", self.color_nombre, ancho=ancho)

    def operator_row(self):
        """Fila estándar de cada fase: OPERADOR | FECHA  HORA  [Ahora].

        Si en OPERADOR se escribe un correo o un carné, se sustituye por el
        nombre completo del estudiante según el Active Directory.
        """
        n = self.index + 1
        key = f'F{n}_Operador'
        row = self.new_row()
        operador = self.field(row, 0, key, "OPERADOR", "Carné o correo")
        al_perder_foco(operador, lambda: self._resolver_operador(key))
        operador.returnPressed.connect(lambda: self._resolver_operador(key))
        self.datetime_fields(row, 2, f'F{n}_Fecha', f'F{n}_Hora')
        return row

    def _resolver_operador(self, key):
        texto_operador = self.vars[key].get().strip()
        usuarios = self.form.parent_app.usuarios
        campo, _valor = usuarios.identificar(texto_operador)
        if campo is None:
            return  # Ya es un nombre: no hay nada que buscar.

        def aplicar(nombre):
            # Solo se sustituye si el operador no cambió el campo mientras tanto.
            if nombre and self.vars[key].get().strip() == texto_operador:
                self.vars[key].set(nombre)

        self.form.en_segundo_plano(lambda: usuarios.nombre_operador(texto_operador), aplicar)

    def datetime_fields(self, row, col, fecha_key, hora_key):
        """Campos de Fecha y Hora con un botón 'Ahora' (pone la fecha y hora actuales).

        Solo aceptan números y los separadores del formato (`/` en la fecha;
        `:` y am/pm en la hora). Al salir del campo se pasan al formato
        canónico ("1/2/2026" -> "01/02/2026", "2:30 p.m." -> "02:30 PM",
        "14:30" -> "02:30 PM") para que siempre se puedan leer después.
        """
        self.label(row, col, "FECHA", "dd/mm/aaaa · hh:mm am/pm")
        celda = self.cell(row, col + 1, sticky="ew")
        fecha = self.restringir(self.entry(fecha_key, ancho=110), PATRON_FECHA)
        fecha.setPlaceholderText("dd/mm/aaaa")
        al_perder_foco(fecha, lambda: self._normalizar(fecha_key, normalizar_fecha))
        celda.poner(fecha)
        celda.poner(texto("HORA", "etiquetaCampo"))
        hora = self.restringir(self.entry(hora_key, ancho=100), PATRON_HORA)
        hora.setPlaceholderText("hh:mm am/pm")
        al_perder_foco(hora, lambda: self._normalizar(hora_key, normalizar_hora))
        celda.poner(hora)
        for campo in (fecha, hora):
            self._campos_fecha.append(campo)
            campo.textEdited.connect(lambda _texto: self._marcar_fecha_a_mano())
        ahora = self.boton_fase("Ahora", lambda: self.form.set_datetime(fecha_key, hora_key))
        ahora.clicked.connect(lambda _marcado=False: self._marcar_fecha_a_mano())
        ahora.setToolTip("Poner la fecha y la hora actuales")
        celda.poner(ahora)

    def _normalizar(self, key, normalizar):
        """Pasa `vars[key]` al formato canónico (solo si cambia, para no disparar avisos)."""
        valor = self.vars[key].get()
        normalizado = normalizar(valor)
        if normalizado != valor:
            self.vars[key].set(normalizado)

    def duration_field(self, row, col, key, text):
        """Etiqueta + tres campos (días, horas y minutos) que se guardan juntos como "H:MM" en `vars[key]`.

        Los días (como los muestra PrusaSlicer) solo son de la pantalla: 1 d 2 h 5 min se
        guarda "26:05", igual que siempre, y un "26:05" guardado se muestra con su día.

        Al teclear solo se aceptan números. Si alguno no es un número
        (p. ej. un valor viejo ya guardado), `vars[key]` queda vacío (y la
        validación de obligatorios lo marca). Los minutos de más se pasan a
        horas (0 h 90 min -> "1:30"). Al salir del campo se reparten en la pantalla (30 h -> 1 d 6 h).
        """
        self.label(row, col, text, "Días, horas y minutos")
        celda = self.cell(row, col + 1, sticky="ew")
        var = self.vars[key] = Variable()
        dias, horas, minutos = Variable(), Variable(), Variable()
        sincronizando = [False]

        for parte, unidad, patron in ((dias, "d", PATRON_DIAS), (horas, "h", PATRON_HORAS),
                                     (minutos, "min", PATRON_MINUTOS)):
            campo = enlazar_texto(QLineEdit(), parte)
            campo.setFixedWidth(48)
            campo.setAlignment(Qt.AlignCenter)
            celda.poner(self.restringir(campo, patron))
            al_perder_foco(campo, lambda: repartir())
            celda.poner(texto(unidad))

        def desde_campos():
            if sincronizando[0]:
                return
            partes = [parte.get().strip() for parte in (dias, horas, minutos)]
            sincronizando[0] = True
            try:
                if not any(partes):
                    var.set('')
                elif all((parte or "0").isdigit() for parte in partes):
                    d, h, m = (int(parte or 0) for parte in partes)
                    total = (d * 24 + h) * 60 + m
                    var.set(f"{total // 60}:{total % 60:02d}" if total else '')
                else:
                    var.set('')
            finally:
                sincronizando[0] = False

        def desde_variable():
            if sincronizando[0]:
                return
            sincronizando[0] = True
            try:
                partes = var.get().strip().split(":")
                if len(partes) == 2 and all(parte.strip().isdigit() for parte in partes):
                    total = int(partes[0]) * 60 + int(partes[1])
                    d, h, m = total // 1440, total % 1440 // 60, total % 60
                    dias.set(str(d) if d else '')
                    horas.set(str(h))
                    minutos.set(f"{m:02d}")
                elif len(partes) == 2:
                    dias.set('')
                    horas.set(partes[0].strip())
                    minutos.set(partes[1].strip())
                else:
                    dias.set('')
                    horas.set(var.get().strip())
                    minutos.set('')
            finally:
                sincronizando[0] = False

        def repartir():
            # Solo si sobran horas o minutos: no se toca lo que se está escribiendo en los demás campos.
            h, m = horas.get().strip(), minutos.get().strip()
            if not var.get() or not (h or "0").isdigit() or not (m or "0").isdigit():
                return  # Vacío, o un valor viejo que no es un número.
            if int(h or 0) < 24 and int(m or 0) < 60:
                return
            desde_variable()
            if not m:
                sincronizando[0] = True
                minutos.set('')  # Seguía sin escribirse.
                sincronizando[0] = False

        dias.observar(desde_campos)
        horas.observar(desde_campos)
        minutos.observar(desde_campos)
        var.observar(desde_variable)
        return celda

    def text_area(self, row, key, text, hint=None, height=110):
        """Etiqueta + cuadro de texto multilínea que ocupa el resto de la fila.

        El contenido está enlazado a `vars[key]`, así se guarda y se carga como
        cualquier otro campo.
        """
        self.label(row, 0, text, hint)
        var = self.vars[key] = Variable()
        cuadro = QPlainTextEdit()
        cuadro.setTabChangesFocus(True)
        cuadro.setFixedHeight(height)
        enlazar_texto_largo(cuadro, var)
        self.grid.addWidget(cuadro, row, 1, 1, 3)
        return cuadro

    def radio_group(self, parent, key, options, per_row=None, command=None, default="", item_width=70,
                    labels=None):
        """Grupo de opciones (como las casillas de la boleta) ligado a `vars[key]`.

        `parent` es una `Celda`. `labels` (opcional) da un texto distinto al
        valor guardado de cada opción. `command()` se llama cuando el operador
        elige una opción. Devuelve un diccionario valor -> botón.
        """
        self.vars[key] = Variable(default)
        grupo = GrupoOpciones(self.vars[key], al_elegir=command)
        per_row = per_row or len(options) or 1
        labels = labels or {}
        for i, option in enumerate(options):
            opcion = grupo.agregar(option, labels.get(str(option), str(option)))
            theme.marcar(opcion, color=self.color_nombre)
            opcion.setMinimumWidth(item_width)
            parent.poner(opcion, fila=i // per_row, columna=i % per_row)
        return grupo.botones

    def checkbox(self, key, text, alerta=False):
        """Casilla de verificación ligada a una VariableBool en `vars[key]` (sin ubicar).

        `alerta` la muestra en rojo, como los textos en rojo de la boleta.
        """
        self.vars[key] = VariableBool()
        casilla = enlazar_casilla(QCheckBox(text), self.vars[key])
        theme.marcar(casilla, color=self.color_nombre)
        if alerta:
            casilla.setObjectName("alerta")
        return casilla
