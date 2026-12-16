"""Editor de los colores de filamento, agrupados por material (pestaña Colores de la Configuración).

Cada material es una sección que se contrae o expande, en el orden de la lista
de materiales. Un color nuevo se agrega desde la barra de arriba y cae solo en
la sección de su material, al final. Dentro de cada sección se conserva el
orden guardado, que es el de la lista de la Recepción.
"""

from PySide6.QtWidgets import QComboBox, QHBoxLayout, QLineEdit, QVBoxLayout, QWidget

from .. import config, textos
from . import dialogos, theme
from .componentes import boton, texto
from .tabla_editable import TablaEditable


class SeccionMaterial(QWidget):
    """Encabezado que se pulsa para contraer o expandir + tabla de colores de un material."""

    def __init__(self, material, colores, color, padre=None):
        super().__init__(padre)
        self.material = material
        self.abierta = False
        columna = QVBoxLayout(self)
        columna.setContentsMargins(0, 0, 0, 0)
        columna.setSpacing(6)
        self.encabezado = boton("", lambda: self.abrir(not self.abierta))
        theme.marcar(self.encabezado, seccion=True)
        columna.addWidget(self.encabezado)

        self.cuerpo = QWidget()
        self.caja = QVBoxLayout(self.cuerpo)
        self.caja.setContentsMargins(22, 0, 0, 8)
        self.tabla = TablaEditable([
            {"clave": "color", "titulo": "Color", "tipo": "texto", "ancho": 240},
            {"clave": "disponible", "titulo": "Disponible", "tipo": "bool", "ancho": 90},
        ], colores, color, con_agregar=False)
        self.tabla.cambio.connect(self._actualizar_titulo)
        self.caja.addWidget(self.tabla)
        columna.addWidget(self.cuerpo)
        self.abrir(False)

    def abrir(self, abierta=True):
        self.abierta = abierta
        self.cuerpo.setVisible(abierta)
        self._actualizar_titulo()

    def _actualizar_titulo(self):
        total, agotados = len(self.tabla.filas), self.tabla.desmarcados("disponible")
        if not total:
            detalle = "sin colores (se escribe a mano)"
        else:
            detalle = f"{total} color" + ("es" if total != 1 else "")
            if agotados:
                detalle += f" ({agotados} agotado{'s' if agotados != 1 else ''})"
        # «&&»: en un botón, un solo «&» se toma como atajo de teclado.
        self.encabezado.setText(f"{'▾' if self.abierta else '▸'}  {self.material}  ·  {detalle}".replace("&", "&&"))

    def tiene(self, nombre):
        return textos.opcion_igual(self.tabla.escritos("color"), nombre) is not None

    def valores(self):
        try:
            filas = self.tabla.valores()
            # Aquí y no en `ajustes.validar`: ese también revisa el JSON al arrancar, y un
            # «red» junto a «Red» guardado antes haría perder toda la configuración.
            repetido = textos.repetido(fila["color"] for fila in filas)
            if repetido:
                raise ValueError(f"«{repetido}» está repetido. Quite una de las filas.")
            return filas
        except ValueError as error:
            self.abrir()
            raise ValueError(f"{self.material}: {error}") from None


class ColoresPorMaterial(QWidget):

    def __init__(self, colores_por_material, materiales, color, padre=None):
        """`materiales` es una función que devuelve los materiales escritos en Opciones, en orden."""
        super().__init__(padre)
        self.materiales = materiales
        self.color = color
        self.secciones = {}  # material -> SeccionMaterial
        self.traslados = {}  # material que ya no está en la lista -> (zona, combo de destino)

        columna = QVBoxLayout(self)
        columna.setContentsMargins(0, 0, 0, 0)
        columna.setSpacing(6)
        columna.addLayout(self._barra_agregar())
        self.mensaje = texto("", "ayuda")
        columna.addWidget(self.mensaje)
        self.lista = QVBoxLayout()
        self.lista.setSpacing(6)
        columna.addLayout(self.lista)

        for material, colores in colores_por_material.items():
            self._crear_seccion(material, colores)
        self.actualizar()

    # --- Agregar un color -----------------------------------------------------
    def _barra_agregar(self):
        self.material_nuevo = QComboBox()
        self.material_nuevo.setFixedWidth(160)
        self.color_nuevo = QLineEdit()
        self.color_nuevo.setPlaceholderText("Color nuevo")
        self.color_nuevo.setFixedWidth(220)
        self.color_nuevo.returnPressed.connect(self.agregar)
        fila = QHBoxLayout()
        fila.setSpacing(8)
        fila.addWidget(self.material_nuevo)
        fila.addWidget(self.color_nuevo)
        fila.addWidget(boton("+  Agregar color", self.agregar, "primario", self.color))
        fila.addStretch(1)
        fila.addWidget(boton("Expandir todo", lambda: self._abrir_todas(True)))
        fila.addWidget(boton("Contraer todo", lambda: self._abrir_todas(False)))
        return fila

    def agregar(self):
        """Pone el color escrito en la sección de su material y la expande."""
        nombre, material = self.color_nuevo.text().strip(), self.material_nuevo.currentText()
        self.color_nuevo.setFocus()
        if not nombre or not material:
            self.mensaje.setText("Elija el material y escriba el nombre del color.")
            return
        seccion = self.secciones[material]
        seccion.abrir()
        if seccion.tiene(nombre):
            self.mensaje.setText(f"«{nombre}» ya está en {material}.")
            dialogos.aviso(self, "Color repetido", self._texto_repetido(material, nombre))
            return
        seccion.tabla.agregar({"color": nombre})
        self.color_nuevo.clear()
        self.mensaje.setText(f"✓ «{nombre}» se agregó a {material}.")

    @staticmethod
    def _texto_repetido(material, nombre):
        return (f"«{material} · {nombre}» ya está en la lista; no se agregó.\n\n"
                "Si estaba agotado, marque «Disponible» en el color que ya existe.")

    # --- Secciones --------------------------------------------------------------
    def _crear_seccion(self, material, colores=()):
        self.secciones[material] = SeccionMaterial(material, colores, self.color)

    def _abrir_todas(self, abiertas):
        for seccion in self.secciones.values():
            seccion.abrir(abiertas)

    def actualizar(self):
        """Ajusta las secciones a los materiales escritos: su orden, las nuevas y las que sobran.

        Un material que salió de la lista conserva su sección (al final) mientras
        tenga colores, con la opción de pasarlos a otro material.
        """
        escritos = list(dict.fromkeys(self.materiales()))
        for material in escritos:
            if material not in self.secciones and material != config.MATERIAL_OTRO:
                self._crear_seccion(material)
        for material in [m for m in self.secciones if m not in escritos]:
            if not self.secciones[material].tabla.filas:
                self._quitar_seccion(material)

        activos = [m for m in escritos if m in self.secciones]
        sobrantes = [m for m in self.secciones if m not in escritos]
        for material in activos + sobrantes:
            self.lista.removeWidget(self.secciones[material])
            self.lista.addWidget(self.secciones[material])

        self._poner_opciones(self.material_nuevo, activos)
        for material in activos:
            if material in self.traslados:
                self.traslados.pop(material)[0].deleteLater()
        for material in sobrantes:
            if material not in self.traslados:
                self._crear_traslado(material)
            self._poner_opciones(self.traslados[material][1], activos)

    def _quitar_seccion(self, material):
        self.traslados.pop(material, None)
        seccion = self.secciones.pop(material)
        seccion.hide()
        seccion.deleteLater()

    @staticmethod
    def _poner_opciones(combo, opciones):
        actual = combo.currentText()
        combo.clear()
        combo.addItems(opciones)
        combo.setCurrentIndex(max(0, combo.findText(actual)))

    # --- Material renombrado o quitado de la lista ----------------------------
    def _crear_traslado(self, material):
        zona = QWidget()
        fila = QHBoxLayout(zona)
        fila.setContentsMargins(0, 0, 0, 0)
        fila.setSpacing(8)
        combo = QComboBox()
        combo.setFixedWidth(160)
        fila.addWidget(texto("Este material ya no está en la lista. Pasar sus colores a", "alerta"))
        fila.addWidget(combo)
        fila.addWidget(boton("Pasar", lambda: self._trasladar(material, combo.currentText())))
        fila.addStretch(1)
        self.secciones[material].caja.insertWidget(0, zona)
        self.traslados[material] = (zona, combo)

    def _trasladar(self, origen, destino):
        if not destino:
            return
        seccion = self.secciones[destino]
        for fila in self.secciones[origen].tabla.filas_escritas():
            if fila["color"] and not seccion.tiene(fila["color"]):
                seccion.tabla.agregar(fila)
        self._quitar_seccion(origen)
        seccion.abrir()
        self.mensaje.setText(f"✓ Los colores de {origen} pasaron a {destino}.")

    # --- Lectura ------------------------------------------------------------------
    def valores(self):
        """{material: [{"color", "disponible"}]}, sin los materiales vacíos. Lanza ValueError."""
        nombre, material = self.color_nuevo.text().strip(), self.material_nuevo.currentText()
        if nombre and material and self.secciones[material].tiene(nombre):
            raise ValueError(self._texto_repetido(material, nombre) + " Luego borre el color escrito arriba.")
        if nombre:
            self.agregar()  # Un color escrito sin pulsar «Agregar» no se pierde al guardar.
        resultado = {}
        for material, seccion in self.secciones.items():
            colores = seccion.valores()
            if colores:
                resultado[material] = colores
        return resultado
