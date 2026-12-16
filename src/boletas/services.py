"""Lógica de negocio reutilizable, independiente de la interfaz gráfica.

Separar estos cálculos de los widgets permite probarlos por separado y reusarlos
sin abrir ventanas.
"""

import math
import re

from . import config
from .directorio_ad import es_carne, es_correo, es_cuenta, normalizar_cuenta


def minutos_desde_texto(texto):
    """'2:30' -> 150. Un número solo se toma como horas ('1.5' -> 90). None si no se entiende."""
    texto = str(texto or "").strip()
    coincidencia = re.fullmatch(r"(\d+)\s*[:hH]\s*(\d{1,2})", texto)
    if coincidencia:
        return int(coincidencia.group(1)) * 60 + int(coincidencia.group(2))
    try:
        horas = float(texto.replace(",", "."))
    except ValueError:
        return None
    return round(horas * 60) if math.isfinite(horas) and horas >= 0 else None


class PricingService:
    """Cálculo del precio a partir del material usado."""

    @staticmethod
    def gramos(texto):
        """'12,5' o '12.5' -> 12.5. None si no es un número finito >= 0 ('-3', 'nan', 'abc')."""
        try:
            gramos = float(str(texto or "").strip().replace(",", "."))
        except ValueError:
            return None
        return gramos if math.isfinite(gramos) and gramos >= 0 else None

    @staticmethod
    def piezas(copias_texto):
        """Piezas a imprimir: la original más las copias ('2' -> 3). Vacío o inválido -> 1."""
        try:
            copias = int(str(copias_texto or "").strip())
        except ValueError:
            return 1
        return copias + 1 if copias >= 0 else 1

    @staticmethod
    def describir_piezas(copias_texto):
        """'2' -> '3 piezas (la original + 2 copias)'; '0' -> '1 pieza (solo la original)'."""
        piezas = PricingService.piezas(copias_texto)
        if piezas == 1:
            return "1 pieza (solo la original)"
        copias = piezas - 1
        return f"{piezas} piezas (la original + {copias} {'copia' if copias == 1 else 'copias'})"

    @staticmethod
    def calcular(gramos_texto, copias_texto=""):
        """Devuelve el precio formateado a partir de los gramos de una pieza y las copias (como texto).

        El precio es gramos × precio por gramo × piezas (original + copias).
        Si los gramos no son un número válido devuelve una cadena vacía.
        """
        gramos = PricingService.gramos(gramos_texto)
        if gramos is None:
            return ""
        return f"{gramos * config.PRECIO_POR_GRAMO * PricingService.piezas(copias_texto):.2f}"


class PhaseDetector:
    """Determina en qué fase se encuentra una boleta según sus operadores."""

    @staticmethod
    def detectar_fase_actual(boleta_data):
        """Devuelve la fase más avanzada que tiene operador asignado.

        Se recorre de la última fase a la primera; la primera que tenga
        operador es la fase actual. Si ninguna lo tiene, es la fase inicial.
        """
        for indice in range(len(config.FASES) - 1, 0, -1):
            operador = boleta_data.get(f'F{indice + 1}_Operador')
            if operador and str(operador).strip():
                return config.FASES[indice]
        return config.FASES[0]



class UsuarioService:
    """Autocompletado de datos de estudiantes: primero el historial, luego el AD.

    - `datos_desde_historial` es instantáneo (lee las boletas cargadas).
    - `datos_desde_directorio` y `nombre_operador` consultan el AD y pueden
      tardar unos segundos: la UI debe llamarlos en segundo plano.
    """

    def __init__(self, repositorio, directorio):
        self.repositorio = repositorio
        self.directorio = directorio

    @staticmethod
    def identificar(texto):
        """Clasifica lo escrito: ('Carné', carne), ('Cuenta', usuario) o (None, texto).

        Una cuenta puede escribirse con o sin @estudiantec.cr. Un texto con
        espacios (p. ej. un nombre completo) no se considera cuenta.
        """
        texto = (texto or "").strip()
        if es_carne(texto):
            return 'Carné', texto
        if es_correo(texto) or es_cuenta(texto):
            return 'Cuenta', normalizar_cuenta(texto)
        return None, texto

    def datos_desde_historial(self, campo, valor):
        """Nombre, cuenta, carrera, carné y teléfono de la boleta más reciente del usuario."""
        return self.repositorio.buscar_datos_usuario(campo, valor)

    def datos_desde_directorio(self, campo, valor):
        """Nombre, cuenta, carrera, carné y teléfono del usuario según el AD."""
        if campo == 'Carné':
            usuario = self.directorio.buscar_por_carne(valor)
        else:
            usuario = self.directorio.buscar_por_cuenta(valor)
        if not usuario:
            return None
        usuario = dict(usuario, Nombre_Usuario=usuario.get("Nombre", ""))
        return {campo: usuario[campo] for campo in config.CAMPOS_DATOS_USUARIO if usuario.get(campo)}

    def nombre_operador(self, texto):
        """Nombre completo para un correo, cuenta o carné escrito como operador (o None)."""
        campo, valor = self.identificar(texto)
        if campo is None:
            return None
        usuario = self.directorio.buscar(valor)
        return usuario["Nombre"] if usuario and usuario.get("Nombre") else None
