"""Lista de bandejas de la fase de Impresión: en qué va cada una y el botón con su paso siguiente.

Pendiente -> «Iniciar…» (pide impresora, operador y hora) -> Imprimiendo ->
«✓ Marcar impresa» -> Impresa. Lo poco frecuente (corregir un dato, deshacer,
volver a imprimirla) está en «Más ▾». Los cambios se hacen sobre la variable
`Bandejas` (ver `boletas/bandejas.py`) y se guardan con la boleta.
"""

from datetime import datetime

from PySide6.QtWidgets import QDialog, QGridLayout, QHBoxLayout, QLineEdit, QVBoxLayout, QWidget

from .. import bandejas, catalogo, config, fechas
from . import dialogos, theme
from .componentes import barra_botones, boton, texto
from .desplegable import Desplegable
from .menu_boton import MenuBoton
from .regresar_impresion import pedir_reimpresion


class ListaBandejas(QWidget):

    def __init__(self, section, padre=None):
        super().__init__(padre)
        self.section = section
        self.var = section.vars['Bandejas']
        columna = QVBoxLayout(self)
        columna.setContentsMargins(0, 0, 0, 0)
        columna.setSpacing(6)
        self.avance = texto("", "destacado")
        columna.addWidget(self.avance)
        self._zona = QVBoxLayout()
        columna.addLayout(self._zona)
        self._tabla = None
        self._dibujado = None
        self.var.observar(self.refrescar)
        self.refrescar()

    # --- Dibujo -------------------------------------------------------------------
    def refrescar(self):
        if self.var.get() == self._dibujado:
            return
        self._dibujado = self.var.get()
        lista = bandejas.leer(self._dibujado)
        self.avance.setText(bandejas.texto_avance(lista))
        if self._tabla is not None:
            self._tabla.hide()
            self._tabla.deleteLater()
        self._tabla = QWidget()
        grid = QGridLayout(self._tabla)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(8)
        grid.setColumnStretch(1, 1)
        for indice, bandeja in enumerate(lista):
            grid.addWidget(texto(f"Bandeja {indice + 1}", "etiquetaCampo"), indice, 0)
            grid.addWidget(self._descripcion(bandeja), indice, 1)
            principal, opciones = self._acciones(indice, bandeja)
            if principal:
                grid.addWidget(principal, indice, 2)
            if opciones:
                mas = MenuBoton("Más", opciones)
                theme.marcar(mas, variante="secundario")
                grid.addWidget(mas, indice, 3)
        self._zona.addWidget(self._tabla)

    @staticmethod
    def _descripcion(bandeja):
        zona = QWidget()
        columna = QVBoxLayout(zona)
        columna.setContentsMargins(0, 0, 0, 0)
        columna.setSpacing(0)
        datos = [bandeja["contenido"], f"{bandeja['gramos']} g" if bandeja["gramos"] else "", bandeja["tiempo"]]
        columna.addWidget(texto(" · ".join(d for d in datos if d) or "(sin datos en la Revisión)"))
        donde = f"impresora {bandeja['impresora']}"
        if bandeja["estado"] == bandejas.IMPRESA:
            columna.addWidget(texto(f"✓ Impresa · {donde}", "listo"))
        elif bandeja["estado"] == bandejas.IMPRIMIENDO:
            partes = ["Imprimiendo", donde, f"desde {bandeja['fecha']} {bandeja['hora']}", bandeja["operador"]]
            columna.addWidget(texto(" · ".join(p for p in partes if p), "alerta"))
        else:
            columna.addWidget(texto("Pendiente de volver a imprimirse" if bandeja["intentos"] else "Pendiente",
                                    "nota"))
        return zona

    def _acciones(self, indice, bandeja):
        """(botón con el paso siguiente o None, opciones de «Más ▾»)."""
        corregir = ("Corregir impresora, operador u hora…", lambda: self._iniciar(indice))

        def repetir():
            pedir_reimpresion(self.section, indice + 1)

        if bandeja["estado"] == bandejas.PENDIENTE:
            return self.section.boton_fase("Iniciar…", lambda: self._iniciar(indice), ancho=150), []
        if bandeja["estado"] == bandejas.IMPRIMIENDO:
            marcar = self.section.boton_fase("✓  Marcar impresa", lambda: self._marcar(indice, bandejas.IMPRESA),
                                             ancho=150)
            return marcar, [corregir, None, ("Falló: volver a imprimirla…", repetir)]
        return None, [("Todavía no ha terminado", lambda: self._marcar(indice, bandejas.IMPRIMIENDO)), corregir,
                      None, ("Volver a imprimirla…", repetir)]

    # --- Cambios --------------------------------------------------------------------
    def _marcar(self, indice, estado):
        impresion = config.FASES.index(config.FASE_REIMPRESION)
        if estado == bandejas.IMPRIMIENDO and self.section.form.fase_maxima > impresion:
            # Ya pasó al Despegado: deshacerlo aquí dejaría la boleta sin poder guardarse.
            dialogos.aviso(self, "Bandejas", "La boleta ya pasó de la Impresión. Si hay que repetir esta bandeja, use "
                                             "«Volver a imprimirla…».")
            return
        self.var.set(bandejas.a_texto(bandejas.marcar(bandejas.leer(self.var.get()), indice, estado)))

    def _iniciar(self, indice):
        datos = self._pedir_inicio(bandejas.leer(self.var.get()), indice)
        if datos is not None:
            self.aplicar_inicio(indice, *datos)

    def aplicar_inicio(self, indice, impresora, operador, fecha, hora):
        """Pone la bandeja a imprimir (o corrige esos datos) y actualiza los campos de la fase."""
        lista = bandejas.iniciar(bandejas.leer(self.var.get()), indice, impresora, operador, fecha, hora)
        self.var.set(bandejas.a_texto(lista))
        for clave, valor in bandejas.resumen_impresion(lista).items():
            self.section.vars[clave].set(valor)

    def _impresoras_libres(self, lista, indice):
        """[(número, texto)] de las que sirven para la boleta y no están con otra bandeja suya."""
        ocupadas = {b["impresora"] for n, b in bandejas.con_estado(lista, bandejas.IMPRIMIENDO) if n != indice + 1}
        tipo = self.section.vars['Tipo_Impresora'].get().strip()
        propia = lista[indice]["impresora"]
        opciones = [(str(i["numero"]), f'{i["numero"]} · {i.get("tipo", "")}') for i in catalogo.impresoras_activas()
                    if catalogo.tipo_compatible(tipo, i.get("tipo", "")) and str(i["numero"]) not in ocupadas]
        if propia and propia not in [numero for numero, _texto in opciones]:
            opciones.insert(0, (propia, propia))  # Ya no está activa: se conserva al corregir otro dato.
        return opciones

    def _pedir_inicio(self, lista, indice):
        """Diálogo de «Iniciar…» y «Corregir…». Devuelve (impresora, operador, fecha, hora) o None."""
        bandeja = lista[indice]
        opciones = self._impresoras_libres(lista, indice)
        if not opciones:
            dialogos.aviso(self, "Iniciar bandeja", "No hay ninguna impresora activa del tipo pedido en la Revisión "
                                                    "que no esté imprimiendo otra bandeja de esta boleta.")
            return None
        nuevo = bandeja["estado"] == bandejas.PENDIENTE
        ahora = datetime.now()
        dialogo = QDialog(self)
        dialogo.setWindowTitle(f"{'Iniciar' if nuevo else 'Corregir'} la bandeja {indice + 1}")
        dialogo.setMinimumWidth(420)
        columna = QVBoxLayout(dialogo)
        columna.setContentsMargins(0, 0, 0, 0)
        contenido = QVBoxLayout()
        contenido.setContentsMargins(18, 16, 18, 12)
        contenido.setSpacing(6)
        columna.addLayout(contenido, 1)

        if bandeja["contenido"]:
            contenido.addWidget(texto(bandeja["contenido"], "destacado", ajustar=True))
        contenido.addWidget(texto("Impresora", "etiquetaCampo"))
        impresora = Desplegable()
        impresora.setPlaceholderText("Elija la impresora")
        impresora.addItems([descripcion for _numero, descripcion in opciones])
        numeros = [numero for numero, _descripcion in opciones]
        impresora.setCurrentIndex(numeros.index(bandeja["impresora"]) if bandeja["impresora"] in numeros else -1)
        contenido.addWidget(impresora)
        contenido.addSpacing(6)
        contenido.addWidget(texto("Operador", "etiquetaCampo"))
        operador = QLineEdit(bandeja["operador"] or self.section.vars['F3_Operador'].get().strip())
        contenido.addWidget(operador)
        contenido.addSpacing(6)
        contenido.addWidget(texto("Fecha y hora de inicio", "etiquetaCampo"))
        fila = QHBoxLayout()
        fecha = QLineEdit(ahora.strftime(config.FORMATO_FECHA) if nuevo else bandeja["fecha"])
        fecha.setPlaceholderText("dd/mm/aaaa")
        hora = QLineEdit(ahora.strftime(config.FORMATO_HORA) if nuevo else bandeja["hora"])
        hora.setPlaceholderText("hh:mm am/pm")
        fila.addWidget(fecha)
        fila.addWidget(hora)
        contenido.addLayout(fila)

        resultado = []

        def confirmar():
            dia, momento = fechas.normalizar_fecha(fecha.text()), fechas.normalizar_hora(hora.text())
            falta = ("Elija la impresora." if impresora.currentIndex() < 0
                     else "Indique el operador." if not operador.text().strip()
                     else "Escriba la fecha como dd/mm/aaaa." if not fechas.fecha_valida(dia)
                     else "Escriba la hora como hh:mm am/pm." if not fechas.hora_valida(momento) else "")
            if falta:
                dialogos.aviso(dialogo, dialogo.windowTitle(), falta)
                return
            resultado.extend((numeros[impresora.currentIndex()], operador.text().strip(), dia, momento))
            dialogo.accept()

        barra, botones = barra_botones()
        botones.addStretch(1)
        botones.addWidget(boton("Cancelar", dialogo.reject))
        botones.addWidget(boton("Iniciar" if nuevo else "Corregir", confirmar, "primario", self.section.color_nombre))
        columna.addWidget(barra)
        dialogo.exec()
        return tuple(resultado) or None
