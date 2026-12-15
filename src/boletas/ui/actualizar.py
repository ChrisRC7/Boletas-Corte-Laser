"""Botón «Buscar actualizaciones…» de la Configuración.

La aplicación no busca actualizaciones sola: solo al pulsar este botón.
Entonces consulta el último release de GitHub en segundo plano y, si hay una
versión más nueva, pregunta si se quiere actualizar. Si la respuesta es sí,
descarga el .exe (con barra de progreso y opción de cancelar), lo instala y
ofrece reiniciar la aplicación. Toda la lógica de red y de archivos está en
`boletas/actualizaciones.py`; aquí solo hay diálogos.
"""

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QProgressDialog

from .. import actualizaciones, config
from . import dialogos
from .componentes import boton
from .segundo_plano import en_segundo_plano

TITULO = "Actualizar la aplicación"
TEXTO_BOTON = "⟳  Buscar actualizaciones…"


def _seguro(tarea):
    """Envuelve `tarea` para que el error llegue a la UI como texto: (ok, resultado o mensaje)."""
    def envuelta():
        try:
            return True, tarea()
        except actualizaciones.ErrorActualizacion as error:
            return False, error
    return envuelta


def boton_actualizar(ventana, ventana_principal):
    """Crea el botón. `ventana_principal` se cierra (con sus boletas) para reiniciar."""
    b = boton(TEXTO_BOTON)

    def al_pulsar():
        b.setEnabled(False)
        b.setText("Buscando…")
        en_segundo_plano(ventana, _seguro(actualizaciones.buscar), al_buscar)

    def al_buscar(resultado):
        b.setEnabled(True)
        b.setText(TEXTO_BOTON)
        if resultado is None:
            dialogos.error(ventana, TITULO, "Ocurrió un error inesperado al buscar actualizaciones.")
            return
        ok, release = resultado
        if not ok:
            dialogos.aviso(ventana, TITULO, str(release))
        elif release is None:
            dialogos.info(ventana, TITULO, "Todavía no hay versiones publicadas en GitHub.\n\n"
                                           f"Versión instalada: {config.VERSION_APP}")
        elif not actualizaciones.es_mas_nueva(release):
            dialogos.info(ventana, TITULO, f"Ya tiene la última versión ({config.VERSION_APP}).")
        else:
            _ofrecer(ventana, ventana_principal, release)

    b.clicked.connect(al_pulsar)
    return b


def _ofrecer(ventana, ventana_principal, release):
    notas = release.notas if len(release.notas) <= 1200 else release.notas[:1200] + "…"
    mensaje = (f"Hay una versión nueva: {release.nombre or release.etiqueta}\n"
               f"Versión instalada: {config.VERSION_APP}"
               + (f"\n\nNovedades:\n{notas}" if notas else ""))

    if not release.url_exe or not actualizaciones.puede_instalarse():
        motivo = ("El release no trae el .exe adjunto." if not release.url_exe else
                  "La aplicación se está ejecutando desde el código fuente: actualice el repositorio "
                  "o descargue el .exe.")
        if dialogos.confirmar(ventana, TITULO, f"{mensaje}\n\n{motivo}\n\n¿Abrir la página del release?"):
            QDesktopServices.openUrl(QUrl(release.url_pagina))
        return

    if dialogos.confirmar(ventana, TITULO, f"{mensaje}\n\n¿Desea actualizar ahora?"):
        _descargar(ventana, ventana_principal, release)


def _descargar(ventana, ventana_principal, release):
    estado = {"leidos": 0, "cancelar": False}
    dialogo = QProgressDialog(f"Descargando la versión {release.etiqueta}…", "Cancelar",
                              0, max(release.tamano, 0), ventana)
    dialogo.setWindowTitle(TITULO)
    dialogo.setWindowModality(Qt.WindowModal)  # Sin otra descarga ni cambios mientras tanto.
    dialogo.setMinimumDuration(0)
    dialogo.setAutoClose(False)
    dialogo.setAutoReset(False)
    dialogo.canceled.connect(lambda: estado.update(cancelar=True))
    reloj = QTimer(dialogo)
    reloj.timeout.connect(lambda: dialogo.setValue(min(estado["leidos"], dialogo.maximum())))
    reloj.start(150)
    dialogo.show()

    def tarea():
        return actualizaciones.descargar(release, progreso=lambda n: estado.update(leidos=n),
                                         cancelado=lambda: estado["cancelar"])

    def al_terminar(resultado):
        reloj.stop()
        dialogo.close()
        if resultado is None:
            dialogos.error(ventana, TITULO, "Ocurrió un error inesperado al descargar la actualización.")
            return
        ok, ruta = resultado
        if not ok:
            if not isinstance(ruta, actualizaciones.Cancelado):
                dialogos.aviso(ventana, TITULO, str(ruta))
            return
        try:
            actualizaciones.instalar(ruta)
        except actualizaciones.ErrorActualizacion as error:
            dialogos.error(ventana, TITULO, str(error))
            return
        _reiniciar(ventana, ventana_principal, release)

    en_segundo_plano(ventana, _seguro(tarea), al_terminar)


def _reiniciar(ventana, ventana_principal, release):
    listo = f"Se instaló la versión {release.etiqueta}."
    if not dialogos.confirmar(ventana, TITULO, f"{listo}\n\n¿Reiniciar la aplicación ahora para usarla?"):
        dialogos.info(ventana, TITULO, f"{listo} Se usará la próxima vez que abra la aplicación.")
        return
    # Cerrar la principal cierra también las boletas (cada una avisa si tiene cambios).
    if not ventana_principal.close():
        dialogos.info(ventana_principal, TITULO, f"{listo} Se usará la próxima vez que abra la aplicación.")
        return
    try:
        actualizaciones.relanzar()
    except OSError as error:
        dialogos.error(None, TITULO, f"{listo} No se pudo abrir automáticamente ({error}); "
                                     "ábrala de nuevo a mano.")
