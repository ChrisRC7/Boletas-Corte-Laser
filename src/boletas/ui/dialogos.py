"""Mensajes y selectores de archivo con textos en español.

Envuelven `QMessageBox` y `QFileDialog` para que todas las ventanas pregunten
y avisen igual (botones «Aceptar», «Sí», «No»).
"""

from PySide6.QtWidgets import QFileDialog, QInputDialog, QLineEdit, QMessageBox

from ..configuracion_compartida import LARGO_MINIMO_CONTRASENA


def _mensaje(padre, icono, titulo, texto):
    caja = QMessageBox(icono, titulo, texto, QMessageBox.NoButton, padre)
    caja.addButton("Aceptar", QMessageBox.AcceptRole)
    caja.exec()


def info(padre, titulo, texto):
    _mensaje(padre, QMessageBox.Information, titulo, texto)


def aviso(padre, titulo, texto):
    _mensaje(padre, QMessageBox.Warning, titulo, texto)


def error(padre, titulo, texto):
    _mensaje(padre, QMessageBox.Critical, titulo, texto)


def confirmar(padre, titulo, texto, advertencia=False):
    """Pregunta Sí/No. Con `advertencia` el icono es de alerta y «No» es la opción por defecto."""
    caja = QMessageBox(QMessageBox.Warning if advertencia else QMessageBox.Question, titulo, texto,
                       QMessageBox.NoButton, padre)
    si = caja.addButton("Sí", QMessageBox.YesRole)
    no = caja.addButton("No", QMessageBox.NoRole)
    caja.setDefaultButton(no if advertencia else si)
    caja.setEscapeButton(no)
    caja.exec()
    return caja.clickedButton() is si


def elegir(padre, titulo, texto, opciones):
    """Pregunta con un botón por opción. Devuelve la posición de la elegida, o None si se cerró.

    La última opción es la que no cambia nada: es la de por defecto y la de Esc.
    """
    caja = QMessageBox(QMessageBox.Warning, titulo, texto, QMessageBox.NoButton, padre)
    botones = [caja.addButton(opcion, QMessageBox.ActionRole) for opcion in opciones]
    caja.setDefaultButton(botones[-1])
    caja.setEscapeButton(botones[-1])
    caja.exec()
    return botones.index(caja.clickedButton()) if caja.clickedButton() in botones else None


def contrasena(padre, titulo, texto):
    """Pide una contraseña (se escribe oculta). Devuelve el texto, o None si se canceló."""
    return pedir_texto(padre, titulo, texto, oculto=True)


def contrasena_nueva(padre, titulo, texto):
    """Pide una contraseña nueva dos veces. Devuelve el texto, o None si se canceló."""
    while True:
        nueva = contrasena(padre, titulo, texto)
        if nueva is None:
            return None
        if len(nueva) < LARGO_MINIMO_CONTRASENA:
            aviso(padre, titulo, f"Debe tener al menos {LARGO_MINIMO_CONTRASENA} caracteres.")
            continue
        repetida = contrasena(padre, titulo, "Repítala:")
        if repetida is None:
            return None
        if repetida == nueva:
            return nueva
        aviso(padre, titulo, "Las contraseñas no coinciden.")


def pedir_texto(padre, titulo, texto, inicial="", oculto=False):
    """Pide una línea de texto. Devuelve lo escrito, o None si se canceló."""
    dialogo = QInputDialog(padre)
    dialogo.setWindowTitle(titulo)
    dialogo.setLabelText(texto)
    dialogo.setTextValue(inicial)
    if oculto:
        dialogo.setTextEchoMode(QLineEdit.EchoMode.Password)
    dialogo.setOkButtonText("Aceptar")
    dialogo.setCancelButtonText("Cancelar")
    if not dialogo.exec():
        return None
    return dialogo.textValue()


def _filtros(tipos):
    """[("Libro de Excel", "*.xlsx"), ...] -> "Libro de Excel (*.xlsx);;..."."""
    return ";;".join(f"{nombre} ({patron})" for nombre, patron in tipos)


def guardar_archivo(padre, titulo, nombre_inicial, tipos):
    """Ruta elegida para guardar (o "" si se canceló)."""
    ruta, _filtro = QFileDialog.getSaveFileName(padre, titulo, nombre_inicial, _filtros(tipos))
    return ruta


def abrir_archivos(padre, titulo, tipos):
    """Rutas de los archivos elegidos, uno o varios ([] si se canceló)."""
    rutas, _filtro = QFileDialog.getOpenFileNames(padre, titulo, "", _filtros(tipos))
    return rutas


def abrir_archivo(padre, titulo, tipos):
    """Ruta del archivo elegido ("" si se canceló)."""
    ruta, _filtro = QFileDialog.getOpenFileName(padre, titulo, "", _filtros(tipos))
    return ruta
