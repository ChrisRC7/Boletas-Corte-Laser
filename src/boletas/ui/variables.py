"""Variables observables: el "modelo" de cada formulario (sin widgets ni Qt).

Cada campo de una boleta se guarda en una `Variable` (texto o booleano). Los
widgets se enlazan a ella con `ui/enlaces.py`; la lógica de las fases lee y
escribe las variables, nunca los widgets. Así la lógica no depende de cómo se
dibuja cada campo.

Igual que las variables de Tk que sustituyen: `observar(funcion)` registra una
función que se llama **cada vez** que se hace `set`, aunque el valor no
cambie.
"""


class Variable:
    """Valor de texto que avisa a sus observadores en cada `set`."""

    es_bool = False

    def __init__(self, valor=""):
        self._valor = self._convertir(valor)
        self._observadores = []

    @staticmethod
    def _convertir(valor):
        return "" if valor is None else str(valor)

    def get(self):
        return self._valor

    def set(self, valor):
        self._valor = self._convertir(valor)
        for observador in list(self._observadores):
            observador()

    def observar(self, funcion):
        """Llama a `funcion()` (sin argumentos) después de cada `set`."""
        self._observadores.append(funcion)
        return funcion


class VariableBool(Variable):
    """Variable de una casilla de verificación (True/False)."""

    es_bool = True

    def __init__(self, valor=False):
        super().__init__(valor)

    @staticmethod
    def _convertir(valor):
        return bool(valor)
