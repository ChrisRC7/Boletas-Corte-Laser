"""Demanda de filamento por material y color (sin interfaz).

Responde "¿cuánto se necesita de cada material y color?":

- **Pendiente**: boletas que todavía no se han puesto a imprimir (Recepción,
  Revisión, o Impresión sin impresora asignada), sin contar las canceladas.
  Una pieza regresada a la Impresión vuelve a contar aquí. Se suman los gramos
  conocidos (de la Revisión) y se cuentan las que aún no tienen gramos.
- **En impresión**: boletas en la Impresión con impresora asignada.
- **Consumido**: gramos de todas las impresiones del historial (incluidos los
  intentos que hubo que reimprimir), en total y en los últimos
  `DIAS_RECIENTES` días.

Si la boleta tiene bandejas, cada una cuenta según su propio estado.

Los rollos necesarios se estiman con `config.GRAMOS_POR_ROLLO`.
"""

import math
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from . import bandejas, catalogo, config, historial
from .services import PhaseDetector, PricingService

DIAS_RECIENTES = 30


@dataclass
class Demanda:
    material: str
    color: str
    pendientes: list = field(default_factory=list)    # n.º de boleta
    gramos_pendientes: float = 0.0
    sin_gramos: int = 0                                # pendientes sin gramos todavía
    en_impresion: list = field(default_factory=list)
    gramos_en_impresion: float = 0.0
    consumido: float = 0.0
    consumido_reciente: float = 0.0
    impresiones: int = 0

    @property
    def rollos(self):
        """Rollos que hacen falta para lo pendiente (0 si no hay gramos)."""
        if not self.gramos_pendientes or not config.GRAMOS_POR_ROLLO:
            return 0
        return math.ceil(self.gramos_pendientes / config.GRAMOS_POR_ROLLO)

    @property
    def disponible(self):
        """True/False según la Configuración; None si el material no tiene colores configurados."""
        if not catalogo.material_tiene_colores(self.material):
            return None
        return self.color in catalogo.colores_disponibles(self.material)


def _fase(registro):
    fase = str(registro.get('Fase Actual', '') or '').strip()
    return fase if fase in config.FASES else PhaseDetector.detectar_fase_actual(registro)


def _cancelada(registro):
    return _fase(registro) in config.FASES_SIN_ORDEN or any(
        str(registro.get(f'F{i + 1}_Operador', '') or '').strip()
        for i, f in enumerate(config.FASES) if f in config.FASES_SIN_ORDEN)


def estado_de(registro):
    """'pendiente', 'impresion' o None (ya impresa, entregada o cancelada)."""
    if _cancelada(registro):
        return None
    indice = config.FASES.index(_fase(registro))
    impresion = config.FASES.index(config.FASE_REIMPRESION)
    if indice < impresion:
        return 'pendiente'
    if indice == impresion:
        return 'impresion' if str(registro.get('Impresora_Num', '') or '').strip() else 'pendiente'
    return None


def trabajos_de(registro):
    """[(estado, gramos o None)] de lo que falta por imprimir o se está imprimiendo.

    Es la boleta completa o, si tiene bandejas, una por cada una.
    """
    estado = estado_de(registro)
    if estado is None:
        return []
    lista = bandejas.de(registro)
    if not lista:
        escrito = str(registro.get('Uso_Material_g', '') or '').strip()
        return [(estado, PricingService.gramos(escrito) if escrito else None)]
    estados = {bandejas.PENDIENTE: 'pendiente', bandejas.IMPRIMIENDO: 'impresion'}
    return [(estados[b["estado"]], bandejas.gramos_de(b)) for b in lista if b["estado"] in estados]


def pendiente_de(registro):
    """(gramos, tiempo) que le faltan por imprimir a una boleta, como textos."""
    lista = [b for b in bandejas.de(registro) if b["estado"] == bandejas.PENDIENTE]
    if lista:
        return bandejas.total_gramos(lista), bandejas.total_tiempo(lista)
    return registro.get('Uso_Material_g', ''), registro.get('Tiempo_Impresion_HHMM', '')


def calcular(registros, ahora=None):
    """Lista de `Demanda` por (material, color), la de más gramos pendientes primero."""
    ahora = ahora or datetime.now()
    desde = ahora - timedelta(days=DIAS_RECIENTES)
    grupos = {}

    def grupo(material, color):
        clave = (material, color)
        if clave not in grupos:
            grupos[clave] = Demanda(material, color)
        return grupos[clave]

    for registro in registros:
        trabajos = trabajos_de(registro)
        if not trabajos:
            continue
        d = grupo(*catalogo.filamento_de(registro))
        numero = int(registro.get('ID Boleta') or 0)
        pendientes = [gramos for estado, gramos in trabajos if estado == 'pendiente']
        imprimiendo = [gramos for estado, gramos in trabajos if estado == 'impresion']
        if pendientes:
            d.pendientes.append(numero)
            d.gramos_pendientes += sum(gramos or 0 for gramos in pendientes)
            d.sin_gramos += not all(pendientes)
        if imprimiendo:
            d.en_impresion.append(numero)
            d.gramos_en_impresion += sum(gramos or 0 for gramos in imprimiendo)

    for impresion in historial.impresiones(registros):
        d = grupo(impresion.material, impresion.color)
        d.impresiones += 1
        d.consumido += impresion.gramos or 0
        if impresion.inicio and impresion.inicio >= desde:
            d.consumido_reciente += impresion.gramos or 0

    return sorted(grupos.values(),
                  key=lambda d: (-d.gramos_pendientes, -len(d.pendientes), -d.consumido,
                                 d.material.lower(), d.color.lower()))
