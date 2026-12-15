"""Boletas de un semestre cerrado, solo para consulta (sin UI).

`RepositorioArchivado` tiene la misma interfaz de lectura que los demás
repositorios (listado, búsqueda, filtro por fase, historial, reporte...), así
que las ventanas sirven igual para un semestre cerrado que para el actual.
Trabaja sobre la lista de boletas ya leída (un semestre cerrado no cambia) y
cualquier intento de escribir lanza `ErrorDatos`.
"""

from . import config
from .repositorio_base import ID, ErrorDatos, RepositorioBase


class RepositorioArchivado(RepositorioBase):
    """Las `boletas` del semestre `nombre`, en modo de solo lectura."""

    tiene_semestres = False

    def __init__(self, nombre, boletas):
        self.nombre = nombre
        self.ubicacion = nombre
        # Fases que cambiaron de nombre después de cerrar el semestre.
        self._boletas = [dict(b, **{'Fase Actual': config.FASES_RENOMBRADAS.get(b.get('Fase Actual'),
                                                                               b.get('Fase Actual', ''))})
                         for b in boletas]

    # --- Consultas --------------------------------------------------------
    def load(self):
        pass

    def all(self):
        return list(self._boletas)

    def _de_fase(self, fase):
        return [b for b in self._boletas if b['Fase Actual'] == fase]

    def get_by_id(self, boleta_id):
        return next((b for b in self._boletas if int(b[ID]) == int(boleta_id)), None)

    def numero_impresion(self, carne, boleta_id):
        carne = str(carne).strip()
        if not carne:
            return 1
        return 1 + sum(1 for b in self._boletas
                       if str(b.get('Carné', '')).strip() == carne and int(b[ID]) < int(boleta_id))

    # --- Modificaciones: ninguna ---------------------------------------------
    def _rechazar(self, *_args, **_kwargs):
        raise ErrorDatos(f"«{self.nombre}» es un semestre cerrado: sus boletas solo se pueden consultar.")

    get_next_id = reservar_numero = liberar_numero = add = update = _rechazar
    semestres = boletas_de_semestre = cerrar_semestre = reabrir_semestre = _rechazar
