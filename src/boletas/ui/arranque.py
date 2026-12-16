"""Abre los datos al arrancar y, si no se puede, deja elegir qué hacer (diálogos).

Con una copia local la aplicación abre sola aunque el servidor no responda. Sin
ella (la primera vez en una PC, o con la dirección mal escrita) se puede empezar
con la lista vacía, corregir la conexión o reintentar: nunca hace falta editar
`configuracion.json` a mano.
"""

from PySide6.QtWidgets import QDialog, QLineEdit, QVBoxLayout

from .. import ajustes, config, repository
from ..conexion_segura import direccion_valida, mismo_servidor
from ..repositorio_base import ErrorDatos, SinConexion
from . import dialogos
from .componentes import barra_botones, boton, texto
from .conexion_servidor import preparar_conexion

TITULO = "No se pudieron abrir los datos"
MENSAJE_DIRECCION = ("La dirección del servidor no es válida. Debe ser como https://192.168.1.50:8765 "
                     "(equipo y puerto).")


def abrir_repositorio():
    """Repositorio listo para usarse, o None si hay que cerrar la aplicación."""
    while True:
        # Con servidor: pasar a HTTPS y confirmar su certificado la primera vez.
        if not preparar_conexion():
            return None
        # SQLite local o el servidor de la Jetson, según la Configuración.
        repo = repository.crear()
        try:
            repo.load()
            return repo
        except ErrorDatos as error:
            if not repo.tiene_respaldo:
                # No se debe crear una base vacía encima de una que no se pudo leer.
                dialogos.error(None, TITULO, f"{error}\n\nLa aplicación se cerrará.")
                return None
            accion = _preguntar(repo, error)
        if accion == "vacio":
            repo.empezar_sin_copia()
            return repo
        repo.cerrar()
        if accion == "cerrar":
            return None
        if accion == "conexion":
            pedir_conexion()


def _preguntar(repo, error):
    acciones = []
    explicacion = ""
    if isinstance(error, SinConexion) and repo.puede_empezar_sin_copia:
        acciones.append(("Trabajar sin conexión", "vacio"))
        explicacion = ("\n\nPuede trabajar sin conexión: la lista empieza vacía y lo que registre se envía solo "
                       "cuando se conecte.")
    acciones += [("Cambiar la conexión…", "conexion"), ("Reintentar", "reintentar"), ("Cerrar", "cerrar")]
    elegida = dialogos.elegir(None, TITULO, f"{error}{explicacion}", [nombre for nombre, _accion in acciones])
    return "cerrar" if elegida is None else acciones[elegida][1]


def pedir_conexion():
    """Pide la dirección y la clave del servidor y las guarda. Si se cancela, no cambia nada."""
    dialogo = QDialog()
    dialogo.setWindowTitle("Conexión con el servidor de boletas")
    dialogo.setMinimumWidth(460)
    columna = QVBoxLayout(dialogo)
    columna.setContentsMargins(0, 0, 0, 0)
    contenido = QVBoxLayout()
    contenido.setContentsMargins(18, 16, 18, 12)
    contenido.setSpacing(6)
    columna.addLayout(contenido)
    contenido.addWidget(texto("Servidor de boletas", "etiquetaCampo"))
    contenido.addWidget(texto("Dirección de la Jetson, p. ej. https://192.168.1.50:8765", "ayuda"))
    direccion = QLineEdit(config.SERVIDOR_URL)
    contenido.addWidget(direccion)
    contenido.addWidget(texto("Clave del servidor", "etiquetaCampo"))
    clave = QLineEdit(config.SERVIDOR_CLAVE)
    clave.setEchoMode(QLineEdit.EchoMode.Password)
    contenido.addWidget(clave)

    def guardar():
        url = direccion.text().strip().rstrip('/')
        if not direccion_valida(url):
            dialogos.aviso(dialogo, dialogo.windowTitle(), MENSAJE_DIRECCION)
            return
        nuevos = {'SERVIDOR_URL': url, 'SERVIDOR_CLAVE': clave.text().strip()}
        if not mismo_servidor(url, config.SERVIDOR_URL):
            nuevos['SERVIDOR_HUELLA'] = ""  # Es otro servidor: se confirma su certificado.
        try:
            ajustes.guardar(nuevos)
        except OSError as error:
            dialogos.error(dialogo, dialogo.windowTitle(), f"No se pudo guardar la configuración: {error}")
            return
        dialogo.accept()

    barra, botones = barra_botones()
    botones.addStretch(1)
    botones.addWidget(boton("Cancelar", dialogo.reject))
    botones.addWidget(boton("Guardar y conectar", guardar, "primario", "exito"))
    columna.addWidget(barra)
    direccion.selectAll()
    dialogo.exec()
