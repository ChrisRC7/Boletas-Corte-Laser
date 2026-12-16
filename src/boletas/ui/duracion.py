"""Campo de duración: días, horas y minutos que se guardan juntos como "H:MM" en una `Variable`.

Los días (como los muestra PrusaSlicer) solo son de la pantalla: 1 d 2 h 5 min se
guarda "26:05" y un "26:05" guardado se muestra con su día.
"""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QLineEdit, QWidget

from .componentes import texto
from .enlaces import al_perder_foco, enlazar_texto, restringir
from .variables import Variable

PATRON_DIAS = r"\d{0,2}"
PATRON_HORAS = r"\d{0,3}"      # 30 -> 1 d 6 h
PATRON_MINUTOS = r"\d{0,4}"    # 90 -> 1 h 30


class CampoDuracion(QWidget):
    """Tres campos enlazados a `var`.

    Al teclear solo se aceptan números. Si alguno no es un número (p. ej. un
    valor viejo ya guardado), `var` queda vacía (y la validación de
    obligatorios lo marca). Los minutos de más se pasan a horas (0 h 90 min ->
    "1:30"). Al salir del campo se reparten en la pantalla (30 h -> 1 d 6 h).
    """

    def __init__(self, var, espacio=10, padre=None):
        super().__init__(padre)
        self.var = var
        self._dias, self._horas, self._minutos = Variable(), Variable(), Variable()
        self._sincronizando = False
        fila = QHBoxLayout(self)
        fila.setContentsMargins(0, 0, 0, 0)
        fila.setSpacing(espacio)
        for parte, unidad, patron in ((self._dias, "d", PATRON_DIAS), (self._horas, "h", PATRON_HORAS),
                                      (self._minutos, "min", PATRON_MINUTOS)):
            campo = enlazar_texto(QLineEdit(), parte)
            campo.setFixedWidth(48)
            campo.setAlignment(Qt.AlignCenter)
            restringir(campo, patron)
            al_perder_foco(campo, self._repartir)
            fila.addWidget(campo)
            fila.addWidget(texto(unidad))
        fila.addStretch(1)
        self._desde_variable()
        for parte in (self._dias, self._horas, self._minutos):
            parte.observar(self._desde_campos)
        var.observar(self._desde_variable)

    def _desde_campos(self):
        if self._sincronizando:
            return
        partes = [parte.get().strip() for parte in (self._dias, self._horas, self._minutos)]
        self._sincronizando = True
        try:
            total = 0
            if all((parte or "0").isdigit() for parte in partes):
                d, h, m = (int(parte or 0) for parte in partes)
                total = (d * 24 + h) * 60 + m
            self.var.set(f"{total // 60}:{total % 60:02d}" if total else '')
        finally:
            self._sincronizando = False

    def _desde_variable(self):
        if self._sincronizando:
            return
        valor = self.var.get().strip()
        partes = [parte.strip() for parte in valor.split(":")]
        dias, horas, minutos = '', valor, ''
        if len(partes) == 2:
            horas, minutos = partes
            if horas.isdigit() and minutos.isdigit():
                total = int(horas) * 60 + int(minutos)
                dias = str(total // 1440) if total >= 1440 else ''
                horas, minutos = str(total % 1440 // 60), f"{total % 60:02d}"
        self._poner(dias, horas, minutos)

    def _poner(self, dias, horas, minutos):
        self._sincronizando = True
        try:
            self._dias.set(dias)
            self._horas.set(horas)
            self._minutos.set(minutos)
        finally:
            self._sincronizando = False

    def _repartir(self):
        """Solo si sobran horas o minutos: no se toca lo que se está escribiendo en los demás campos."""
        horas, minutos = self._horas.get().strip(), self._minutos.get().strip()
        if not self.var.get() or not (horas or "0").isdigit() or not (minutos or "0").isdigit():
            return  # Vacío, o un valor viejo que no es un número.
        if int(horas or 0) < 24 and int(minutos or 0) < 60:
            return
        self._desde_variable()
        if not minutos:
            self._poner(self._dias.get(), self._horas.get(), '')  # Seguía sin escribirse.
