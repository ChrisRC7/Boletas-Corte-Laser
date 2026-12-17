"""Formulario de creación/edición de una boleta (una sola vista con fases desplegables).

Imita la boleta impresa: todas las fases están en la misma ventana, una debajo de
otra, cada una con su barra de color que se despliega u oculta al hacer clic.

Esta clase es el **orquestador**: arma la ventana, la navegación entre fases y la
carga/guardado de datos, pero NO conoce los detalles de cada fase. Cada fase es
una clase independiente en `ui/phases/` (ver ese paquete). Para cambiar o añadir
una fase no se toca este archivo, solo el de la fase correspondiente.

Reglas de navegación:
- Una fase se puede abrir si todas las anteriores están completas (o si ya se
  llegó a ella). Al completar una fase, la siguiente se abre con un clic en su
  barra (equivale a "Siguiente"). Las fases de `config.FASES_SIN_ORDEN`
  (Cancelación) solo exigen la Recepción completa.
- La Cancelación no desbloquea nada: estando en ella, las demás fases siguen
  tan bloqueadas como antes, "Anterior" vuelve a la fase más avanzada a la que
  se había llegado y "Siguiente" termina en la Entrega (no pasa a Cancelación).
- Volver a una fase anterior no "retrocede" la boleta: al guardar, `Fase Actual`
  es la fase más avanzada a la que se llegó (o la detectada por operadores).
  La excepción es una fase sin operador: al volver atrás se deja de contar.
- No se puede guardar si la fase que quedaría como `Fase Actual` está incompleta:
  se completa o se borra lo escrito en ella y la boleta queda en la anterior (la
  app lo ofrece al guardar). Solo se admite vacía la Impresión de una pieza que
  espera reimprimirse (`PhaseSection.en_espera`).

Número de una boleta nueva: se reserva en cuanto se abre la ventana
(`repo.abrir_boleta`), así dos PCs que crean boletas a la vez ya tienen números
distintos antes de guardar. Si la ventana se cierra sin guardar, el número se
libera siempre (`liberar_numero`). Al guardar, si hay un número anterior libre
(otra boleta se cerró sin guardar), la boleta se guarda con ese y se avisa al
operador del cambio. Sin conexión con el servidor el número es provisional
(`es_provisional`) y la boleta recibe el definitivo al sincronizar.

La ventana se arma completa antes de mostrarse (`cargada` dice si la boleta
existía); quien la crea la muestra con `mostrar()`.

Con `solo_lectura` (boletas de un semestre cerrado) se ven todas las fases pero
no se puede escribir, avanzar ni guardar.
"""

from datetime import datetime

from PySide6.QtCore import QEasingCurve, QPropertyAnimation, Qt, QTimer
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (QAbstractButton, QComboBox, QFrame, QHBoxLayout, QLineEdit, QPlainTextEdit,
                               QScrollArea, QVBoxLayout, QWidget)

from .. import catalogo, config, fechas
from ..repositorio_base import es_provisional
from ..services import PhaseDetector
from . import dialogos, theme
from .componentes import Ventana, boton, separador_vertical, texto
from .desplegable import DesplegableColores
from .menu_boton import MenuBoton
from .phases import build_phases
from .segundo_plano import en_segundo_plano
from .variables import Variable

DURACION_DESPLAZAMIENTO_MS = 260


class BoletaForm(Ventana):
    """Ventana para crear o editar una boleta."""

    siempre_maximizada = True

    def __init__(self, parent_app, boleta_id=None, copiar_de=None, apertura=None, solo_lectura=False):
        """`copiar_de`: ID de una boleta cuya Recepción se copia en esta (nueva).

        `apertura`: lo que devolvió `repo.abrir_boleta`: los datos de la boleta, el
        número reservado si es nueva y la clave del semestre, que se envía al
        guardar para no pisar una boleta de otro semestre.
        """
        if solo_lectura:
            titulo = f"Boleta #{boleta_id} (solo consulta)"
        elif boleta_id:
            titulo = f"Editando Boleta #{boleta_id}"
        elif copiar_de:
            titulo = f"Nueva Boleta (copia de la #{copiar_de})"
        else:
            titulo = "Añadir Nueva Boleta de Impresión"
        super().__init__(parent_app, titulo, 1080, 900, min_ancho=900, min_alto=520)
        self.parent_app = parent_app
        self.boleta_id = boleta_id
        self.semestre = apertura.get('semestre')
        self._apertura = apertura
        self.solo_lectura = solo_lectura
        self.vars = {'Fase Actual': Variable(config.FASES[0])}
        # Última fase actual aceptada (para revertir el selector si no se puede avanzar).
        self._fase_confirmada = 0
        # Fase más avanzada a la que se llegó (sin contar Cancelación): es la
        # que se guarda como `Fase Actual` aunque se vuelva a fases anteriores.
        self._fase_maxima = 0
        self._refresco_pendiente = False
        # Al cerrar tras guardar no hay nada que confirmar.
        self._cerrar_sin_preguntar = False
        self._animacion = None
        # Número reservado para una boleta nueva (None al editar una existente).
        self.numero_reservado = None if boleta_id else apertura['id']

        self.cargada = self._construir(copiar_de)
        if not self.cargada:
            return
        # Datos tal como se abrieron: al cerrar con la X se avisa si cambiaron.
        self._datos_iniciales = self._datos_formulario()
        if solo_lectura:
            self._cerrar_sin_preguntar = True
            self._bloquear_edicion()
        else:
            QShortcut(QKeySequence.Save, self, activated=self.guardar_cambios)

    def _construir(self, copiar_de):
        """Crea las secciones y carga los datos. Devuelve False si la boleta no existe."""
        self.layout_principal.addWidget(self._build_banner(copiar_de))
        self.layout_principal.addWidget(self._build_controls())

        self.scroll = QScrollArea()
        self.scroll.setObjectName("areaFases")
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        contenido = QWidget()
        contenido.setObjectName("fondo")
        self._lista_fases = QVBoxLayout(contenido)
        self._lista_fases.setContentsMargins(16, 14, 16, 18)
        self._lista_fases.setSpacing(10)
        self.scroll.setWidget(contenido)
        self.layout_principal.addWidget(self.scroll, 1)

        # Cada fase se construye a sí misma como una sección desplegable.
        self.phases = build_phases(self)
        for phase in self.phases:
            antes = set(self.vars)
            phase.build(self._lista_fases)
            phase.keys = set(self.vars) - antes  # Campos propios de la fase.
        self._lista_fases.addStretch(1)
        for nombre, var in self.vars.items():
            if nombre != 'Fase Actual':
                var.observar(self._programar_refresco)

        if self.boleta_id:
            return self.populate_form()
        self.set_datetime('F1_Fecha', 'F1_Hora')
        self.set_current_phase(0)
        if copiar_de:
            self.copiar_recepcion()
        return True

    def _bloquear_edicion(self):
        """Solo consulta: los textos se pueden leer y copiar; botones y opciones no responden."""
        for phase in self.phases:
            for campo in phase.body.findChildren(QLineEdit) + phase.body.findChildren(QPlainTextEdit):
                campo.setReadOnly(True)
                campo.setFocusPolicy(Qt.NoFocus)  # Sin foco no se dispara el autocompletado.
            for control in phase.body.findChildren(QAbstractButton) + phase.body.findChildren(QComboBox):
                control.setEnabled(False)

    @property
    def numero(self):
        """Número de la boleta: el de la boleta editada o el reservado para la nueva."""
        return self.boleta_id if self.boleta_id else self.numero_reservado

    def mostrar(self):
        super().mostrar()
        # Ya con los tamaños calculados, se ve directamente la fase actual.
        QTimer.singleShot(0, self, lambda: self._scroll_to(self.phases[self.current_index()], animar=False))

    # --- Cierre ---------------------------------------------------------------
    def _datos_formulario(self):
        """Lo que se guardaría ahora (variables + datos propios de cada fase, como los fallos)."""
        datos = {key: var.get() for key, var in self.vars.items()}
        for phase in self.phases:
            phase.on_collect(datos)
        return datos

    def closeEvent(self, evento):
        """Cerrar (X o «Cerrar»): si hay cambios sin guardar, se pide confirmación."""
        if (self.cargada and not self._cerrar_sin_preguntar
                and self._datos_formulario() != self._datos_iniciales
                and not dialogos.confirmar(
                    self, "Cambios sin guardar",
                    "Hay cambios sin guardar en esta boleta.\n\n¿Cerrar de todas formas y descartarlos?",
                    advertencia=True)):
            evento.ignore()
            return
        evento.accept()
        self._liberar_reserva()

    def _liberar_reserva(self):
        """Si la boleta nueva se cierra sin guardar, devuelve su número reservado."""
        if self.numero_reservado is not None:
            numero, self.numero_reservado = self.numero_reservado, None
            self.parent_app.liberar_numero(numero, semestre=self.semestre)

    # --- Construcción de la ventana ---------------------------------------
    def _build_banner(self, copiar_de=None):
        """Encabezado: LAIMI · Boleta N y, debajo, si es nueva, copia o una edición."""
        banner = QFrame()
        banner.setObjectName("banner")
        fila = QHBoxLayout(banner)
        fila.setContentsMargins(22, 10, 22, 10)
        fila.setSpacing(18)
        fila.addWidget(texto("▪ ▚ LAIMI", "logo"))
        fila.addWidget(separador_vertical())

        numero = self.numero
        if self.solo_lectura:
            detalle = "Semestre cerrado: esta boleta solo se puede consultar."
        elif es_provisional(numero):
            detalle = ("Sin conexión: este número es PROVISIONAL, no lo use para rotular. El definitivo se asigna "
                       "y se le avisa cuando vuelva la conexión.")
        elif self.boleta_id:
            detalle = "Los cambios se guardan al pulsar «Guardar cambios» (Ctrl+S)."
        elif copiar_de:
            detalle = (f"Nueva, con los datos de la boleta {copiar_de}. El número ya está reservado; se guarda "
                       "al pulsar «Guardar cambios» (si al guardar hay un número anterior libre, se usa ese "
                       "y se le avisa).")
        else:
            detalle = ("Nueva. El número ya está reservado; se guarda al pulsar «Guardar cambios» (Ctrl+S). "
                       "Si al guardar hay un número anterior libre, se usa ese y se le avisa.")
        titulo = QVBoxLayout()
        titulo.setSpacing(0)
        titulo.addWidget(texto(f"Boleta {numero}" + (" (provisional)" if es_provisional(numero) else ""),
                               "tituloBoleta"))
        titulo.addWidget(texto(detalle, "nota"))
        fila.addLayout(titulo)
        fila.addStretch(1)
        return banner

    def _build_controls(self):
        """Barra de acciones, agrupada de izquierda a derecha:

        [◀ Anterior] [Fase actual ▾] [Siguiente ▶]  ·  [Vista ▾]  ·····  [Cerrar] [💾 Guardar cambios]
        """
        controles = QFrame()
        controles.setObjectName("barraControles")
        fila = QHBoxLayout(controles)
        fila.setContentsMargins(18, 9, 18, 9)
        fila.setSpacing(6)

        # Navegación entre fases: los tres controles juntos, el selector en medio.
        fila.addWidget(texto("Fase actual", "etiquetaCampo"))
        fila.addSpacing(6)
        self.prev_button = boton("◀  Anterior", self._previous_phase, ancho=100)
        fila.addWidget(self.prev_button)
        self.fase_menu = DesplegableColores(zip(config.FASES, theme.PHASE_COLORS))
        self.fase_menu.setFixedWidth(240)
        theme.marcar(self.fase_menu, selector=True, color=theme.color_fase(0))
        self.fase_menu.activated.connect(lambda indice: self._on_fase_menu(config.FASES[indice]))
        self.vars['Fase Actual'].observar(
            lambda: self.fase_menu.setCurrentText(self.vars['Fase Actual'].get()))
        fila.addWidget(self.fase_menu)
        self.next_button = boton("Siguiente  ▶", self._next_phase, ancho=100)
        fila.addWidget(self.next_button)

        # Mostrar u ocultar secciones: no cambia datos, va agrupado en un menú.
        fila.addSpacing(14)
        vista = MenuBoton("Vista", [
            ("Expandir todas las fases", self.expand_all),
            ("Contraer todas las fases", self.collapse_all),
            None,
            ("Ir a la fase actual", lambda: self.show_phase(self.current_index())),
        ])
        theme.marcar(vista, variante="secundario")
        fila.addWidget(vista)

        fila.addStretch(1)
        fila.addWidget(boton("Cerrar", self.close, ancho=90))
        guardar = boton("💾  Guardar cambios", self.guardar_cambios, "primario", "exito", ancho=170)
        guardar.setToolTip("Guardar la boleta (Ctrl+S)")
        fila.addWidget(guardar)
        if self.solo_lectura:
            self.fase_menu.setEnabled(False)
            for control in (self.prev_button, self.next_button, guardar):
                control.hide()
        return controles

    # --- Utilidad compartida con las fases --------------------------------
    def set_datetime(self, fecha_key, hora_key):
        now = datetime.now()
        if fecha_key in self.vars:
            self.vars[fecha_key].set(now.strftime(config.FORMATO_FECHA))
        if hora_key in self.vars:
            self.vars[hora_key].set(now.strftime(config.FORMATO_HORA))

    def en_segundo_plano(self, tarea, al_terminar):
        """Ejecuta `tarea()` en un hilo y luego `al_terminar(resultado)` en la ventana.

        Sirve para consultas lentas (p. ej. el AD) sin congelar la ventana. Si
        la ventana se cerró antes de terminar, el resultado se descarta.
        """
        en_segundo_plano(self, tarea, al_terminar)

    def current_index(self):
        """Índice (0..5) de la fase marcada como actual."""
        fase = self.vars['Fase Actual'].get()
        return config.FASES.index(fase) if fase in config.FASES else 0

    # --- Secciones desplegables -------------------------------------------
    def show_phase(self, index):
        """Despliega una fase y desplaza la vista hasta ella (con un desplazamiento suave)."""
        phase = self.phases[index]
        phase.expand()
        QTimer.singleShot(0, self, lambda: self._scroll_to(phase))

    def _scroll_to(self, phase, animar=True):
        self.scroll.widget().layout().activate()  # Posiciones ya con la fase desplegada.
        barra = self.scroll.verticalScrollBar()
        destino = max(0, min(phase.container.y() - 10, barra.maximum()))
        if self._animacion is not None:
            self._animacion.stop()
        if not animar or not self.isVisible():
            barra.setValue(destino)
            return
        self._animacion = QPropertyAnimation(barra, b"value", self)
        self._animacion.setDuration(DURACION_DESPLAZAMIENTO_MS)
        self._animacion.setEasingCurve(QEasingCurve.OutCubic)
        self._animacion.setStartValue(barra.value())
        self._animacion.setEndValue(destino)
        self._animacion.start()

    @staticmethod
    def _sin_orden(index):
        """True si la fase (p. ej. Cancelación) no forma parte del avance normal."""
        return config.FASES[index] in config.FASES_SIN_ORDEN

    def phase_accessible(self, index):
        """Se puede abrir si ya se llegó a ella o si las fases previas están completas.

        Estar en la Cancelación no cuenta como "haber llegado" a las fases
        anteriores: solo cuenta la fase más avanzada del avance normal.
        """
        if self.solo_lectura:
            return True  # Solo se mira: ninguna fase está bloqueada.
        if self._sin_orden(index):
            return index == self.current_index() or self.primera_fase_incompleta(index) is None
        if index <= self._fase_maxima:
            return True
        return self.primera_fase_incompleta(index) is None

    def primera_fase_incompleta(self, index):
        """Primera fase que falta completar para abrir `index` (o None)."""
        previas = [0] if config.FASES[index] in config.FASES_SIN_ORDEN else range(index)
        for indice in previas:
            if config.FASES[indice] in config.FASES_SIN_ORDEN:
                continue
            if self.falta_para_avanzar(indice):
                return indice
        return None

    def open_phase(self, index):
        """Clic en la barra de una fase desbloqueada.

        Si está más adelante que la actual, pasa a ser la fase actual (como
        pulsar "Siguiente"); la Cancelación solo se despliega.
        """
        if not self.solo_lectura and index > self.current_index() and config.FASES[index] not in config.FASES_SIN_ORDEN:
            self.phases[self.current_index()].collapse()
            self.set_current_phase(index)
        else:
            self.phases[index].expand()

    def _programar_refresco(self):
        """Al escribir en cualquier campo, actualiza los candados (una vez por ciclo)."""
        if not self._refresco_pendiente:
            self._refresco_pendiente = True
            QTimer.singleShot(0, self, self._refrescar_barras)

    def _refrescar_barras(self):
        self._refresco_pendiente = False
        for phase in self.phases:
            phase.refresh_header()

    def expand_all(self):
        for phase in self.phases:
            phase.expand()  # Las fases bloqueadas no se despliegan.

    def collapse_all(self):
        for phase in self.phases:
            phase.collapse()

    # --- Navegación entre fases -------------------------------------------
    def set_current_phase(self, index):
        self.vars['Fase Actual'].set(config.FASES[index])
        self._on_current_phase_changed()

    def _on_fase_menu(self, eleccion):
        """Cambio desde el selector: para ir hacia adelante hay que cumplir las fases previas."""
        self.vars['Fase Actual'].set(eleccion)
        destino = config.FASES.index(eleccion)
        # Se avanza desde la fase más avanzada alcanzada (no desde la Cancelación,
        # que si no serviría de atajo para saltarse las fases intermedias).
        if self._sin_orden(destino):
            avanza = destino != self._fase_confirmada
        else:
            avanza = destino > self._fase_maxima
        if avanza and not self._puede_avanzar(self._fase_maxima, destino):
            self.vars['Fase Actual'].set(config.FASES[self._fase_confirmada])
            return
        self._on_current_phase_changed()

    def _puede_avanzar(self, origen, destino):
        """Valida las fases que hay que completar para pasar de `origen` a `destino`."""
        if config.FASES[destino] in config.FASES_SIN_ORDEN:
            requeridas = [0]  # Solo la Recepción.
        else:
            requeridas = range(origen, destino)
        for indice in requeridas:
            if not self._validate_phase(indice):
                if self.phase_accessible(indice):
                    self.show_phase(indice)
                return False
        return True

    def _on_current_phase_changed(self):
        index = self.current_index()
        self._fase_confirmada = index
        if config.FASES[index] not in config.FASES_SIN_ORDEN:
            self._fase_maxima = max(self._fase_maxima, index)
            self._descartar_fases_sin_empezar(index)
        theme.marcar(self.fase_menu, color=theme.color_fase(index))
        for phase in self.phases:
            if phase.is_locked():
                phase.collapse()
            phase.refresh_header()
        self.prev_button.setEnabled(self._fase_anterior(index) is not None)
        self.next_button.setEnabled(self._fase_siguiente(index) is not None)
        self.show_phase(index)

    def _descartar_fases_sin_empezar(self, index):
        """Al volver a `index`, las fases posteriores sin operador dejan de contar como alcanzadas.

        Así se puede guardar tras pulsar "Siguiente" sin completar la fase nueva.
        Lo escrito en ellas se conserva.
        """
        while self._fase_maxima > index:
            fase = self.phases[self._fase_maxima]
            if fase.is_started() or fase.en_espera():
                break
            self._fase_maxima -= 1

    def _fase_siguiente(self, index):
        """Fase a la que lleva "Siguiente" (None si no hay): nunca a la Cancelación."""
        siguiente = index + 1
        if self._sin_orden(index) or siguiente >= len(config.FASES) or self._sin_orden(siguiente):
            return None
        return siguiente

    def _fase_anterior(self, index):
        """Fase a la que lleva "Anterior" (None si no hay).

        Desde la Cancelación se vuelve a la fase más avanzada a la que se llegó.
        """
        if self._sin_orden(index):
            return self._fase_maxima
        return index - 1 if index > 0 else None

    def _next_phase(self):
        current_index = self.current_index()
        siguiente = self._fase_siguiente(current_index)
        if siguiente is None:
            return
        if not self._validate_phase(current_index):
            self.show_phase(current_index)
            return
        self.phases[current_index].collapse()
        self.set_current_phase(siguiente)

    def regresar_a_fase(self, index):
        """Hace que la boleta vuelva a la fase `index` (p. ej. una reimpresión).

        A diferencia de "Anterior", la boleta sí retrocede: la fase más
        avanzada alcanzada pasa a ser `index` y las posteriores se bloquean
        según sus campos. Quien la llama debe vaciar antes los campos de las
        fases posteriores; el cambio se guarda con «Guardar cambios».
        """
        for phase in self.phases:
            phase.collapse()
        self._fase_maxima = index
        self.set_current_phase(index)

    def _previous_phase(self):
        anterior = self._fase_anterior(self.current_index())
        if anterior is not None:
            self.set_current_phase(anterior)

    def _validate_phase(self, phase_index, avanzar=True):
        """Valida los campos obligatorios y el formato de fecha/hora de una fase. True si está bien.

        `avanzar=False` (al guardar, en la fase más avanzada) no exige lo que
        solo hace falta para pasar a la siguiente (`PhaseSection.falta_para_avanzar`).
        """
        problemas = self._problemas_fase(phase_index, avanzar)
        if problemas:
            dialogos.aviso(
                self, "Campos obligatorios",
                f"Por favor, corrija lo siguiente en la fase "
                f"«{config.FASES[phase_index]}» antes de continuar:\n\n"
                + "\n".join(f"• {problema}" for problema in problemas),
            )
            return False
        return True

    def _problemas_fase(self, phase_index, avanzar):
        """Lo que falta o está mal en una fase, como textos legibles (ver `_validate_phase`)."""
        self._normalizar_fecha_hora(phase_index)
        faltan = self.falta_para_avanzar(phase_index) if avanzar else self._campos_faltantes(phase_index)
        return ([f"Falta: {name}" for name in faltan] + self._formatos_invalidos(phase_index)
                + self.phases[phase_index].problemas())

    @staticmethod
    def _claves_fecha_hora(phase_index):
        n = phase_index + 1
        return f'F{n}_Fecha', f'F{n}_Hora'

    def _normalizar_fecha_hora(self, phase_index):
        """Pasa la fecha y la hora de la fase al formato canónico (p. ej. "2:30 p.m." -> "02:30 PM")."""
        for key, normalizar in zip(self._claves_fecha_hora(phase_index),
                                   (fechas.normalizar_fecha, fechas.normalizar_hora)):
            if key in self.vars:
                valor = self.vars[key].get()
                if normalizar(valor) != valor:
                    self.vars[key].set(normalizar(valor))

    def _formatos_invalidos(self, phase_index):
        """Mensajes de fecha u hora escritas que no se pueden leer."""
        problemas = []
        for key, valida, formato in zip(self._claves_fecha_hora(phase_index),
                                        (fechas.fecha_valida, fechas.hora_valida),
                                        ("dd/mm/aaaa", "hh:mm am/pm")):
            texto_valor = self.vars[key].get().strip() if key in self.vars else ''
            if texto_valor and not valida(texto_valor):
                problemas.append(f"{config.FIELD_NAMES.get(key, key)} no es válida "
                                 f"(«{texto_valor}»; use {formato}).")
        return problemas

    def _campos_faltantes(self, phase_index):
        """Nombres legibles de los campos obligatorios vacíos de una fase."""
        return [
            self.phases[phase_index].nombre_campo(key)
            for key in catalogo.campos_obligatorios(phase_index)
            if key in self.vars and not str(self.vars[key].get()).strip()
        ]

    def falta_para_avanzar(self, phase_index):
        """Todo lo que falta en una fase para poder pasar a la siguiente (nombres legibles)."""
        return self._campos_faltantes(phase_index) + self.phases[phase_index].falta_para_avanzar()

    @property
    def fase_maxima(self):
        """Índice de la fase más avanzada a la que se llegó (sin contar la Cancelación)."""
        return self._fase_maxima

    def _fase_alcanzada(self, boleta_data):
        """Fase más avanzada del avance normal (sin contar Cancelación) de una boleta guardada.

        Normalmente la más avanzada con operador. Si la fase guardada en
        `Fase Actual` va más adelante (se pulsó "Siguiente" y se guardó) y las
        fases previas están completas, se respeta esa.
        """
        alcanzada = 0
        for indice in range(len(config.FASES)):
            operador = boleta_data.get(f'F{indice + 1}_Operador')
            if not self._sin_orden(indice) and operador and str(operador).strip():
                alcanzada = indice
        guardada = str(boleta_data.get('Fase Actual', '') or '')
        if guardada in config.FASES:
            destino = config.FASES.index(guardada)
            if (not self._sin_orden(destino) and destino > alcanzada
                    and all(not self.falta_para_avanzar(i) for i in range(destino))):
                alcanzada = destino
        return alcanzada

    def _fase_al_abrir(self, boleta_data):
        """Fase con la que se abre una boleta guardada: la Cancelación si está cancelada, o la alcanzada."""
        detectada = config.FASES.index(PhaseDetector.detectar_fase_actual(boleta_data))
        return detectada if self._sin_orden(detectada) else self._fase_maxima

    # --- Carga / guardado --------------------------------------------------
    def populate_form(self):
        """Carga la boleta guardada. Devuelve False si no existe (la ventana no se muestra)."""
        boleta_data = self._apertura['boleta']
        if boleta_data is None:
            dialogos.error(self.parent_app, "Error", "No se encontró la boleta.")
            return False

        self._cargar_valores(boleta_data, self.vars)

        # Carga específica de cada fase (fallos, motivo de cancelación, etc.).
        for phase in self.phases:
            phase.on_populate(boleta_data)

        self._fase_maxima = self._fase_alcanzada(boleta_data)
        self.set_current_phase(self._fase_al_abrir(boleta_data))
        return True

    def _cargar_valores(self, boleta_data, keys):
        """Pone en las variables `keys` los valores de una boleta guardada."""
        for key in keys:
            var = self.vars[key]
            # El repositorio ya devuelve los vacíos como '' (nunca NaN).
            value = boleta_data.get(key, '')
            if value is None:
                value = ''
            if var.es_bool:
                var.set(str(value).lower() == 'true')
            else:
                var.set(str(value))

    def copiar_recepcion(self):
        """Copia toda la Recepción de otra boleta (para usuarios con varias impresiones).

        La fecha y hora quedan las de ahora y el nombre del archivo se
        recalcula con el número de boleta y de impresión siguientes.
        """
        boleta_data = self._apertura['origen']
        if boleta_data is None:
            return
        recepcion = self.phases[0]
        self._cargar_valores(boleta_data, recepcion.keys - {'F1_Fecha', 'F1_Hora'})
        recepcion.on_populate(boleta_data)
        recepcion._update_part_name(forzar=True)

    def _fase_a_guardar(self):
        """Índice de la fase con la que quedaría la boleta al guardar ahora.

        Si se volvió a una fase anterior, la boleta sigue en la más avanzada.
        """
        datos = {key: var.get() for key, var in self.vars.items()}
        detectada = config.FASES.index(PhaseDetector.detectar_fase_actual(datos))
        actual = self.current_index()
        return max(self._fase_maxima, detectada, actual if self._sin_orden(actual) else 0)

    def _resolver_fase_incompleta(self, index):
        """La fase con la que quedaría la boleta está incompleta: ofrece borrarla. True si se borró."""
        fase = self.phases[index]
        if index == 0 or not fase.se_puede_borrar():
            self._validate_phase(index, avanzar=False)  # Solo queda completarla.
            return False
        problemas = self._problemas_fase(index, avanzar=False)
        # Una pieza que espera reimprimirse sigue en la Impresión, vacía.
        destino = index if fase.admite_vacia() else self._fase_anterior(index)
        eleccion = dialogos.elegir(
            self, "Fase incompleta",
            f"La fase «{config.FASES[index]}» está incompleta y la boleta no se puede guardar así:\n\n"
            + "\n".join(f"• {problema}" for problema in problemas)
            + "\n\nPuede seguir completándola, o borrar lo escrito en esa fase y dejar la boleta en "
            + (f"«{config.FASES[destino]}»." if destino != index else "espera de reimprimirse."),
            ["Borrar la fase y guardar", "Seguir completando"])
        if eleccion != 0:
            return False
        fase.borrar()
        fase.collapse()
        self.set_current_phase(destino)
        return True

    def guardar_cambios(self):
        if self.solo_lectura:
            return
        # La Recepción siempre debe estar completa (si no, se guardarían boletas
        # vacías), igual que la fase con la que va a quedar la boleta; las demás
        # fases, solo si ya tienen operador asignado.
        destino = self._fase_a_guardar()
        iniciadas = [i for i in range(len(config.FASES)) if self.phases[i].is_started()]
        alcanzada = max([self._fase_maxima] + [i for i in iniciadas if not self._sin_orden(i)])
        for i in range(len(config.FASES)):
            if i == destino:
                if self.phases[i].en_espera() or not self._problemas_fase(i, avanzar=False):
                    continue
                self.show_phase(i)
                if self._resolver_fase_incompleta(i):
                    self.guardar_cambios()  # Ya sin esa fase: se valida la anterior y se guarda.
                return
            if (i == 0 or i in iniciadas) and not self._validate_phase(i, avanzar=i < alcanzada):
                self.show_phase(i)
                return

        form_data = {key: var.get() for key, var in self.vars.items()}
        form_data['Fase Actual'] = config.FASES[destino]
        # Una boleta nueva se guarda con el número que se reservó al abrirla.
        form_data.pop('ID Boleta', None)
        if not self.boleta_id:
            form_data['ID Boleta'] = self.numero_reservado

        # Datos específicos de cada fase (p. ej. la lista de fallos en JSON).
        for phase in self.phases:
            phase.on_collect(form_data)

        # Si no se pudo guardar (p. ej. la base de datos está ocupada), la ventana sigue
        # abierta con los datos para volver a intentarlo.
        if self.boleta_id:
            if not self.parent_app.update_record(self.boleta_id, form_data, parent=self,
                                                 semestre=self.semestre, original=self._apertura['boleta']):
                return
            dialogos.info(self, "Éxito", f"Boleta #{self.boleta_id} actualizada correctamente."
                                         + self.parent_app.nota_sin_conexion())
        else:
            reservado = self.numero_reservado
            numero = self.parent_app.add_new_record(form_data, parent=self, semestre=self.semestre)
            if numero is None:
                return
            self.numero_reservado = None  # Ya se guardó: no hay que liberarlo al cerrar.
            if es_provisional(reservado) and not es_provisional(numero):
                dialogos.info(self, "Éxito", f"Volvió la conexión: la boleta se guardó con su número definitivo, "
                                             f"el {numero} (no el {reservado} provisional que se mostraba).")
            elif numero != reservado:
                # Había un número anterior libre (otra boleta se cerró sin guardar).
                nombre = str(form_data.get('Nombre_Pieza', '') or '').strip()
                dialogos.aviso(
                    self, "Cambió el número de la boleta",
                    f"La boleta se guardó con el número {numero}, NO con el {reservado} que se mostraba, "
                    f"porque el {numero} estaba libre (otra boleta se cerró sin guardar).\n\n"
                    f"Use el número {numero} al anotar o rotular esta boleta."
                    + (f"\nNombre del archivo: {nombre}" if nombre else ""))
            else:
                provisional = " (número provisional)" if es_provisional(numero) else ""
                dialogos.info(self, "Éxito", f"Boleta #{numero}{provisional} creada correctamente."
                              + self.parent_app.nota_sin_conexion())
        self._cerrar_sin_preguntar = True
        self.close()
