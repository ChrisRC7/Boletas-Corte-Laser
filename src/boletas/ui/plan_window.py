"""Ventana "Orden de impresión": muestra e imprime el plan del día.

Pide el estado al `PlanificadorService` (trabajos pendientes e impresoras
ocupadas), calcula el plan con `planificador.planificar` y lo muestra por
impresora. El operador puede sacar impresoras del plan (p. ej. si una está
ocupada con algo que no está en las boletas) y recalcular. El botón Imprimir
manda el reporte en texto a la impresora predeterminada de Windows.
"""

import os
import sys
import tempfile

from PySide6.QtWidgets import QCheckBox, QGridLayout, QPlainTextEdit, QVBoxLayout, QWidget

from .. import planificador
from ..repositorio_base import ErrorDatos
from . import dialogos, theme
from .componentes import Ventana, barra_botones, boton, encabezado, tarjeta, texto
from .tabla import Tabla

COLOR = theme.color_fase(2)
COLOR_HEX = theme.PHASE_COLORS[2]


class PlanWindow(Ventana):

    def __init__(self, parent_app, servicio):
        super().__init__(parent_app, "Orden de impresión del día", 1200, 720, min_ancho=900, min_alto=480)
        self.servicio = servicio
        self.plan = None
        self.disponibles = {}  # número -> QCheckBox

        self._construir()
        self.recalcular(releer=True)

    # --- Construcción -------------------------------------------------------
    def _construir(self):
        cabecera, fila = encabezado("ORDEN DE IMPRESIÓN", COLOR)
        self.generado_label = texto("")
        fila.addWidget(self.generado_label)
        self.layout_principal.addWidget(cabecera)

        contenido = QWidget()
        contenido.setObjectName("fondo")
        columna = QVBoxLayout(contenido)
        columna.setContentsMargins(14, 12, 14, 10)
        columna.setSpacing(10)
        self.layout_principal.addWidget(contenido, 1)

        # Impresoras: casilla para incluir/excluir cada una del plan.
        marco, caja = tarjeta(margen=12)
        caja.addWidget(texto("IMPRESORAS", "etiquetaCampo"))
        caja.addWidget(texto("Desmarque las que no se deben usar hoy. Las ocupadas se toman de las boletas "
                             "en Impresión (inicio + tiempo estimado).", "ayuda"))
        self.impresoras_frame = QWidget()
        self.impresoras_grid = QGridLayout(self.impresoras_frame)
        self.impresoras_grid.setContentsMargins(0, 4, 0, 0)
        self.impresoras_grid.setHorizontalSpacing(18)
        caja.addWidget(self.impresoras_frame)
        columna.addWidget(marco)

        # Plan por impresora (en su orden, sin reordenar por columnas).
        marco, caja = tarjeta(margen=1)
        self.tabla = Tabla([("Impresora", 150, "w"), ("Orden", 60, "center"), ("Inicio", 105, "center"),
                            ("Fin", 105, "center"), ("Boleta", 65, "center"), ("Usuario", 200, "w"),
                            ("Filamento", 150, "w"), ("Gramos", 70, "center"), ("Tiempo", 70, "center"),
                            ("Prioridad", 75, "center"), ("Nota", 210, "w")],
                           ordenable=False, alternar=False)
        caja.addWidget(self.tabla)
        columna.addWidget(marco, 1)

        # Resumen: rollos y boletas sin programar.
        self.resumen = QPlainTextEdit()
        self.resumen.setReadOnly(True)
        self.resumen.setFixedHeight(130)
        columna.addWidget(self.resumen)

        # Igual que en las demás ventanas: la acción principal en la esquina derecha.
        barra, botones = barra_botones()
        botones.addWidget(boton("🔄  Recalcular", lambda: self.recalcular(releer=True)))
        botones.addStretch(1)
        botones.addWidget(boton("Cerrar", self.close, ancho=100))
        self.imprimir_button = boton("🖨  Imprimir orden", self.imprimir, "primario", COLOR, ancho=160)
        botones.addWidget(self.imprimir_button)
        self.layout_principal.addWidget(barra)

    # --- Cálculo ------------------------------------------------------------
    def recalcular(self, releer=False):
        """Recalcula el plan. Con `releer` vuelve a leer las boletas y las impresoras."""
        if releer or self.plan is None:
            try:
                estado = self.servicio.estado_actual()
            except ErrorDatos as error:
                if self.plan is None:
                    self.imprimir_button.setEnabled(False)
                    self.tabla.mostrar([], vacio="No se pudieron leer las boletas.\nPulse «Recalcular» para "
                                                 "volver a intentarlo.")
                dialogos.error(self, "Orden de impresión", str(error))
                return
            self.trabajos, self.impresoras, self.sin_programar = estado
            self._mostrar_impresoras()
        for impresora in self.impresoras:
            impresora.disponible = self.disponibles[impresora.numero].isChecked()
        self.plan = planificador.planificar(self.trabajos, self.impresoras, self.sin_programar)
        self._mostrar_plan()

    def _mostrar_impresoras(self):
        anteriores = {numero: casilla.isChecked() for numero, casilla in self.disponibles.items()}
        for casilla in self.disponibles.values():
            casilla.deleteLater()
        self.disponibles = {}
        for n, impresora in enumerate(self.impresoras):
            if impresora.libre_en > 0:
                estado = f"ocupada (boleta {impresora.boleta_en_curso})"
            else:
                estado = "libre"
            casilla = QCheckBox(f"{impresora.numero} · {impresora.tipo} — {estado}")
            casilla.setChecked(anteriores.get(impresora.numero, True))
            theme.marcar(casilla, color=COLOR)
            casilla.clicked.connect(lambda _marcada=False: self.recalcular())
            self.disponibles[impresora.numero] = casilla
            self.impresoras_grid.addWidget(casilla, n // 4, n % 4)

    def _mostrar_plan(self):
        plan = self.plan
        self.generado_label.setText(f"Calculado: {plan.hora(0)}")

        filas, fondos = [], []
        tinte = theme.lighten(COLOR_HEX, 0.88)
        for n, impresora in enumerate([i for i in plan.impresoras if i.disponible]):
            propias = [a for a in plan.asignaciones if a.impresora is impresora]
            # Las filas de una misma impresora comparten fondo (alternando por impresora).
            fondo = tinte if n % 2 == 0 else theme.PAPER
            nombre = f"{impresora.numero} · {impresora.tipo}"
            if impresora.libre_en > 0:
                filas.append((nombre, "—", "ahora", plan.hora(impresora.libre_en), impresora.boleta_en_curso,
                              "(imprimiendo)",
                              planificador.nombre_filamento(impresora.filamento) if impresora.filamento else "",
                              "", "", "", "En curso"))
                fondos.append(fondo)
            for orden, a in enumerate(propias, 1):
                t = a.trabajo
                notas = [f"Bandeja {t.bandeja}"] if t.bandeja else []
                if a.cambio_filamento:
                    notas.append("Cambiar rollo")
                filas.append((nombre, orden, plan.hora(a.inicio), plan.hora(a.fin), t.boleta_id, t.usuario,
                              planificador.nombre_filamento(t.filamento), f"{t.gramos:.0f}",
                              planificador.duracion_texto(t.minutos), t.prioridad, " · ".join(notas)))
                fondos.append(fondo)

        if not any(i.disponible for i in plan.impresoras):
            aviso = "No hay impresoras marcadas.\nMarque arriba las que se pueden usar hoy."
        else:
            aviso = ("No hay trabajos listos para imprimir.\n"
                     "Una boleta entra al plan cuando su Revisión y Preparación está completa.")
        self.tabla.mostrar(filas, fondos=fondos, vacio=aviso)
        self.imprimir_button.setEnabled(bool(plan.asignaciones))

        lineas = ["ROLLOS DEL DÍA (máximo abiertos a la vez por material y color):"]
        lineas += [f"   • {planificador.nombre_filamento(f)}: {g:.0f} g → {r} rollo(s)" for f, g, r in plan.rollos]
        if not plan.rollos:
            lineas.append("   (no hay trabajos pendientes)")
        if plan.sin_programar:
            lineas.append("")
            lineas.append("SIN PROGRAMAR:")
            lineas += [f"   • Boleta {b}: {motivo}" for b, motivo in sorted(plan.sin_programar)]
        self.resumen.setPlainText("\n".join(lineas))

    # --- Impresión ----------------------------------------------------------
    def imprimir(self):
        """Guarda el reporte como .txt y lo manda a la impresora predeterminada."""
        nombre = f"orden_impresion_{self.plan.generado.strftime('%Y%m%d_%H%M')}.txt"
        ruta = os.path.join(tempfile.gettempdir(), nombre)
        try:
            with open(ruta, "w", encoding="utf-8-sig") as archivo:
                archivo.write(planificador.plan_a_texto(self.plan))
        except OSError as error:
            dialogos.error(self, "Imprimir", f"No se pudo crear el reporte: {error}")
            return

        if sys.platform != "win32":
            dialogos.info(self, "Imprimir", f"Reporte guardado en:\n{ruta}")
            return
        try:
            os.startfile(ruta, "print")
        except OSError:
            # Sin impresora predeterminada: se abre el reporte para imprimirlo a mano.
            try:
                os.startfile(ruta)
            except OSError:
                dialogos.error(self, "Imprimir", "No se pudo enviar a la impresora ni abrir el reporte.\n"
                                                 f"Está guardado en:\n{ruta}")
                return
            dialogos.info(self, "Imprimir", "No se pudo enviar a la impresora; se abrió el reporte "
                                            "para imprimirlo manualmente.")
