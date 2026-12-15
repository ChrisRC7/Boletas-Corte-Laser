"""Ventana «Semestres»: guardar el semestre actual, empezar de cero y consultar los anteriores.

- **Cerrar el semestre**: guarda todas las boletas con un nombre y deja la base
  de datos vacía (la numeración vuelve a 1). Pide la contraseña de la
  configuración (o la define, si todavía no hay); la comprueba el repositorio.
- **Semestres anteriores**: lista para consultarlos (`ConsultaSemestre`) o
  exportarlos a Excel. No se pueden modificar.
"""

from PySide6.QtWidgets import QVBoxLayout, QWidget

from .. import metricas, semestres
from ..repositorio_archivado import RepositorioArchivado
from ..repositorio_base import ContrasenaRechazada, ErrorDatos
from . import dialogos, theme
from .boleta_form import BoletaForm
from .componentes import Ventana, barra_botones, boton, encabezado, texto
from .consulta_semestre import ConsultaSemestre
from .exportar import exportar_reporte
from .tabla import Tabla

COLOR = theme.color_fase(3)
TITULO_CIERRE = "Cerrar el semestre"


class SemestresWindow(Ventana):

    def __init__(self, parent_app):
        super().__init__(parent_app, "Semestres", 820, 520, min_ancho=720, min_alto=400)
        self.parent_app = parent_app
        self.repo = parent_app.repo
        self.semestres = []
        self.con_contrasena = False
        self._construir()
        self.actualizar()

    # --- Construcción -------------------------------------------------------
    def _construir(self):
        cabecera, _fila = encabezado("SEMESTRES", COLOR)
        self.layout_principal.addWidget(cabecera)

        contenido = QWidget()
        contenido.setObjectName("fondo")
        columna = QVBoxLayout(contenido)
        columna.setContentsMargins(14, 12, 14, 10)
        columna.setSpacing(8)
        columna.addWidget(texto(
            "Al terminar el semestre, guarde sus boletas con un nombre y empiece de cero: la numeración "
            "vuelve a 1. Los semestres guardados se pueden consultar y exportar, pero no cambiar.",
            "nota", ajustar=True))
        self.tabla = Tabla([("Semestre guardado", 380, "w"), ("Cerrado el", 190, "center"),
                            ("Boletas", 100, "center")])
        self.tabla.activada.connect(lambda _fila: self._consultar())
        self.tabla.seleccion_cambiada.connect(self._actualizar_botones)
        columna.addWidget(self.tabla, 1)
        self.layout_principal.addWidget(contenido, 1)

        # Cerrar el semestre vacía la base actual: rojo sin relleno, lejos de las consultas.
        barra, botones = barra_botones()
        botones.addWidget(boton("🔒  Guardar semestre y empezar de cero…", self._cerrar_semestre, "delicado"))
        botones.addStretch(1)
        botones.addWidget(boton("Cerrar ventana", self.close))
        self.exportar_button = boton("📊  Exportar a Excel…", self._exportar)
        botones.addWidget(self.exportar_button)
        self.ver_button = boton("Ver boletas", self._consultar, "primario", "tinta", ancho=120)
        botones.addWidget(self.ver_button)
        self.layout_principal.addWidget(barra)

    def actualizar(self):
        try:
            self.semestres, self.con_contrasena = self.repo.semestres()
        except ErrorDatos as error:
            dialogos.error(self, "Semestres", str(error))
        self.tabla.mostrar(
            [(s['nombre'], s['cerrado'], "—" if s['boletas'] is None else s['boletas']) for s in self.semestres],
            vacio="Todavía no hay semestres guardados.")
        self._actualizar_botones()

    # --- Semestres anteriores --------------------------------------------------
    def _elegido(self):
        """Semestre elegido en la tabla, si se puede leer (o None)."""
        fila = self.tabla.fila_elegida()
        semestre = None if fila is None else self.semestres[fila]
        return semestre if semestre and semestre['boletas'] is not None else None

    def _actualizar_botones(self):
        for b in (self.ver_button, self.exportar_button):
            b.setEnabled(self._elegido() is not None)

    def _leer_elegido(self):
        """Repositorio de solo lectura del semestre elegido (o None, ya avisado)."""
        semestre = self._elegido()
        if semestre is None:
            return None
        try:
            return RepositorioArchivado(semestre['nombre'], self.repo.boletas_de_semestre(semestre['id']))
        except ErrorDatos as error:
            dialogos.error(self, "Semestres", str(error))
            return None

    def _consultar(self):
        repo = self._leer_elegido()
        if repo is not None:
            ConsultaSemestre(self.parent_app, repo).mostrar()

    def _exportar(self):
        repo = self._leer_elegido()
        if repo is not None:
            exportar_reporte(self, repo, repo.nombre)

    # --- Cierre del semestre actual ----------------------------------------------
    def _cerrar_semestre(self):
        # Solo estorban las boletas del semestre actual, no las que se consultan de otro.
        if any(isinstance(v, BoletaForm) and v.isVisible() and not v.solo_lectura for v in Ventana.abiertas):
            dialogos.aviso(self, TITULO_CIERRE, "Cierre primero las boletas que tiene abiertas.")
            return
        try:
            registros = self.repo.registros()
            self.con_contrasena = self.repo.semestres()[1]
        except ErrorDatos as error:
            dialogos.error(self, TITULO_CIERRE, str(error))
            return
        if not registros:
            dialogos.aviso(self, TITULO_CIERRE, "El semestre actual no tiene boletas: no hay nada que guardar.")
            return

        nombre = self._pedir_nombre()
        if nombre is None or not self._confirmar(nombre, registros):
            return
        contrasena, nueva = self._pedir_contrasena()
        if contrasena is None:
            return
        try:
            guardado = self.repo.cerrar_semestre(nombre, contrasena, nueva)
        except ContrasenaRechazada as error:
            dialogos.aviso(self, TITULO_CIERRE, f"{error}\n\nNo se cambió nada.")
            return
        except ErrorDatos as error:
            dialogos.error(self, TITULO_CIERRE, f"{error}\n\nRevise en la lista si el semestre quedó guardado "
                                                "antes de volver a intentarlo.")
            self.actualizar()
            return
        self.actualizar()
        self.parent_app.show_all_boletas()
        dialogos.info(self, TITULO_CIERRE,
                      f"«{guardado['nombre']}» quedó guardado con {guardado['boletas']} boletas.\n\n"
                      "La próxima boleta nueva será la número 1.")

    def _pedir_nombre(self):
        """Nombre válido para el semestre (o None si se canceló)."""
        nombre = semestres.sugerir_nombre()
        while True:
            nombre = dialogos.pedir_texto(self, TITULO_CIERRE, "Nombre con el que se guarda el semestre actual:",
                                          nombre)
            if nombre is None:
                return None
            try:
                return semestres.revisar_nombre(nombre)
            except semestres.ErrorSemestre as error:
                dialogos.aviso(self, TITULO_CIERRE, str(error))

    def _confirmar(self, nombre, registros):
        resumen = metricas.calcular(registros)
        sin_terminar = len(registros) - resumen.entregadas - resumen.canceladas
        mensaje = (f"Se guardarán {len(registros)} boletas como «{nombre}» y la lista quedará vacía "
                   "en todas las PCs.\n\n")
        if sin_terminar:
            mensaje += (f"⚠ {sin_terminar} todavía no se han entregado ni cancelado. Después solo se podrán "
                        "consultar, no cambiar de fase.\n\n")
        return dialogos.confirmar(self, TITULO_CIERRE, mensaje + "Cierre antes las boletas abiertas en las demás "
                                  "PCs. ¿Continuar?", advertencia=True)

    def _pedir_contrasena(self):
        """(contraseña, contraseña nueva o None); (None, None) si se canceló."""
        if self.con_contrasena:
            return dialogos.contrasena(self, TITULO_CIERRE, "Contraseña de la configuración:"), None
        nueva = dialogos.contrasena_nueva(
            self, "Contraseña de la configuración",
            "Todavía no hay contraseña de la configuración.\nDefina una (se pedirá cada vez que se cierre "
            "un semestre):")
        return (None, None) if nueva is None else ("", nueva)
