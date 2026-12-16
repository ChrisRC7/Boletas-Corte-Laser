"""Franja que avisa cuando se trabaja sin conexión, y sincronización automática.

Solo se usa con el servidor (`repo.tiene_respaldo`). Cada
`config.SEGUNDOS_ACTUALIZACION` llama en segundo plano a `repo.sincronizar()`:
si el servidor volvió, envía lo que se hizo sin conexión. La franja se ve solo
cuando hay algo que decir (sin conexión, algo por enviar o sin copia local).

Cuando una boleta creada sin conexión recibe su número definitivo se avisa con
un diálogo, porque hay que rotularla con ese número. Lo que el operador tiene
que decidir se abre con «Resolver…» (`conflictos.py`).
"""

from PySide6.QtCore import QTimer, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QVBoxLayout

from .. import config
from . import dialogos
from .componentes import boton, texto
from .conflictos import resolver_problemas
from .segundo_plano import en_segundo_plano

FORMATO_MOMENTO = f"{config.FORMATO_FECHA} {config.FORMATO_HORA}"


def _boletas(cantidad):
    return f"{cantidad} boleta{'s' if cantidad != 1 else ''}"


class Sincronizador(QFrame):

    sincronizado = Signal()  # Cambió la conexión o se envió algo: conviene refrescar la lista.

    def __init__(self, repo, padre=None):
        super().__init__(padre)
        self.repo = repo
        self._revisando = False
        self._en_linea = repo.situacion().en_linea
        self.setObjectName("franjaConexion")
        fila = QHBoxLayout(self)
        fila.setContentsMargins(22, 8, 22, 8)
        columna = QVBoxLayout()
        columna.setSpacing(0)
        self.mensaje = texto("", "alerta", ajustar=True)
        self.detalle = texto("", "ayuda", ajustar=True)
        columna.addWidget(self.mensaje)
        columna.addWidget(self.detalle)
        fila.addLayout(columna, 1)
        self.resolver_button = boton("Resolver…", self.resolver, "primario", "tinta", ancho=110)
        fila.addWidget(self.resolver_button)
        self.refrescar()

    def activar(self):
        """Empieza a revisar la conexión (la primera vez, enseguida)."""
        self._reloj = QTimer(self)
        self._reloj.timeout.connect(self.revisar)
        self._reloj.start(int(config.SEGUNDOS_ACTUALIZACION * 1000))
        QTimer.singleShot(0, self, self.revisar)

    # --- Franja ---------------------------------------------------------------
    def refrescar(self):
        """Muestra la situación actual (u oculta la franja si todo está al día)."""
        situacion = self.repo.situacion()
        mensaje, detalle = self._textos(situacion)
        self.mensaje.setText(mensaje)
        self.detalle.setText(detalle)
        self.detalle.setVisible(bool(detalle))
        self.resolver_button.setVisible(bool(situacion.problemas))
        self.setVisible(bool(mensaje))

    def _textos(self, situacion):
        """(mensaje, detalle) de la franja; mensaje vacío = no hay nada que avisar."""
        por_enviar = f" {_boletas(situacion.pendientes)} por enviar." if situacion.pendientes else ""
        motivo = situacion.motivo.split("\n")[0]
        if not situacion.en_linea:
            if situacion.momento is None:
                return ("⚠ Sin conexión con el servidor, y esta PC todavía no tiene copia: la lista empieza vacía."
                        f"{por_enviar} Lo que registre se envía solo al conectarse. La dirección se cambia en "
                        "Herramientas → ⚙ Configuración.", motivo)
            hora = situacion.momento.strftime(FORMATO_MOMENTO)
            return (f"⚠ Sin conexión con el servidor: se trabaja con la copia local del {hora}.{por_enviar} "
                    "Se sincroniza sola cuando vuelva.", motivo)
        if situacion.problemas:
            return f"⚠ {_boletas(situacion.problemas)} de las que cambió sin conexión: falta su decisión.", ""
        if situacion.pendientes:
            return f"Enviando al servidor lo que se hizo sin conexión.{por_enviar}", motivo
        if self.repo.aviso_respaldo:
            return ("⚠ Esta ventana no tiene copia local: si se pierde la conexión no se podrá seguir trabajando.",
                    self.repo.aviso_respaldo)
        return "", ""

    # --- Sincronización -----------------------------------------------------------
    def revisar(self):
        """Revisa la conexión y envía lo pendiente, sin detener la ventana."""
        if self._revisando:
            return
        self._revisando = True
        self.refrescar()
        en_segundo_plano(self, self.repo.sincronizar, self._al_terminar)

    def _al_terminar(self, resultado):
        self._revisando = False
        self.refrescar()
        en_linea = self.repo.situacion().en_linea
        if resultado or en_linea != self._en_linea:
            self._en_linea = en_linea
            self.sincronizado.emit()
        if resultado:
            self._informar(resultado)

    def _informar(self, resultado):
        """Avisa de los números definitivos y de lo que falta decidir."""
        partes = []
        renumeradas = [nueva for nueva in resultado.nuevas if nueva[0] != nueva[1]]
        if renumeradas:
            partes.append(
                "Las boletas que creó sin conexión ya tienen su número definitivo. Use este número al anotar o "
                "rotular la pieza:\n\n" + "\n".join(
                    f"• {anterior}  →  {definitivo}" + (f"   (archivo: {nombre})" if nombre else "")
                    for anterior, definitivo, nombre in renumeradas))
        if resultado.problemas:
            partes.append(f"Falta su decisión en {_boletas(len(resultado.problemas))}: pulse «Resolver…» en la ventana "
                          "principal.")
        if partes:
            dialogos.aviso(self.window(), "Cambios sincronizados", "\n\n".join(partes))

    def resolver(self):
        resolver_problemas(self.window(), self.repo)
        self.refrescar()
        self.sincronizado.emit()
        self.revisar()
