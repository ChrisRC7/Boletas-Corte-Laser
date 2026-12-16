"""Historial de impresiones (sin interfaz).

Cada vez que una pieza se pone en una impresora queda un "intento" de
impresión. El historial se arma a partir de las boletas, sin una tabla aparte
que haya que mantener sincronizada:

- El **intento actual** de cada boleta: el que tiene `Impresora_Num` en sus
  columnas de la Fase 3.
- Los **intentos anteriores** archivados al regresar la pieza a la Impresión
  (lista `Reimpresiones`, ver `reimpresion.py`), con su motivo.

Si la boleta tiene bandejas (`bandejas.py`), cada bandeja puesta en una
impresora es un intento.

Así se puede consultar qué impresora imprimió cada pieza, con qué filamento
(material y color), cuánto material y tiempo, quién la puso y cómo terminó.
"""

from dataclasses import dataclass
from datetime import datetime

from . import bandejas, catalogo, config, reimpresion
from .fechas import leer_fecha_hora
from .services import PricingService

# Resultado de un intento.
EN_IMPRESION = "En impresión"
IMPRESA = "Impresa"         # Bandeja terminada; las demás de la boleta pueden seguir pendientes.
DESPEGADA = "Despegada"
ENTREGADA = "Entregada"
CANCELADA = "Cancelada"
REIMPRESA = "Reimpresa"


@dataclass
class Impresion:
    boleta: int
    inicio: datetime          # fecha y hora en que se puso a imprimir (None si no se pueden leer)
    fecha: str
    hora: str
    impresora: str
    tipo_impresora: str
    operador: str
    material: str
    color: str
    gramos: float             # None si no se indicaron
    tiempo: str               # "H:MM"
    usuario: str
    carne: str
    pieza: str
    resultado: str
    motivo: str = ''          # motivo de la reimpresión (solo intentos anteriores)
    bandeja: str = ''         # número de bandeja, si la boleta tiene varias

    @property
    def filamento(self):
        return f"{self.material} {self.color}"


def _texto(registro, clave):
    return str(registro.get(clave, '') or '').strip()


def _resultado_actual(registro):
    """Cómo va (o terminó) el intento actual de una boleta."""
    for indice, fase in enumerate(config.FASES):
        if fase in config.FASES_SIN_ORDEN and _texto(registro, f'F{indice + 1}_Operador'):
            return CANCELADA
    if _texto(registro, 'F5_Operador'):
        return ENTREGADA
    if _texto(registro, 'F4_Operador'):
        return DESPEGADA
    return EN_IMPRESION


def _impresion(registro, numero, impresora, operador, fecha, hora, material, color, gramos, tiempo,
               resultado, motivo='', bandeja=''):
    return Impresion(
        boleta=numero,
        inicio=leer_fecha_hora(fecha, hora),
        fecha=fecha, hora=hora,
        impresora=impresora,
        tipo_impresora=catalogo.tipo_de_impresora(impresora) or '',
        operador=operador,
        material=material, color=color,
        gramos=PricingService.gramos(gramos) if str(gramos or '').strip() else None,
        tiempo=tiempo,
        usuario=_texto(registro, 'Nombre_Usuario') or _texto(registro, 'Cuenta'),
        carne=_texto(registro, 'Carné'),
        pieza=_texto(registro, 'Nombre_Pieza'),
        resultado=resultado,
        motivo=motivo,
        bandeja=str(bandeja or ''),
    )


def impresiones_de(registro):
    """Intentos de impresión de una boleta (los archivados primero, luego el actual)."""
    numero = int(registro.get('ID Boleta') or 0)
    intentos = []
    for entrada in reimpresion.leer(registro.get('Reimpresiones')):
        if not str(entrada.get('impresora', '') or '').strip():
            continue  # Se regresó sin haberse puesto en una impresora.
        intentos.append(_impresion(
            registro, numero, str(entrada.get('impresora', '')).strip(),
            str(entrada.get('operador_impresion', '') or ''),
            str(entrada.get('fecha_impresion', '') or ''), str(entrada.get('hora_impresion', '') or ''),
            str(entrada.get('material', '') or catalogo.SIN_MATERIAL),
            str(entrada.get('color', '') or catalogo.SIN_COLOR),
            entrada.get('gramos', ''), str(entrada.get('tiempo', '') or ''),
            REIMPRESA, str(entrada.get('motivo', '') or ''), entrada.get('bandeja')))
    material, color = catalogo.filamento_de(registro)
    lista = bandejas.de(registro)
    if lista:
        actual = _resultado_actual(registro)
        for n, b in enumerate(lista, 1):
            if b["impresora"]:
                resultado = IMPRESA if actual == EN_IMPRESION and b["estado"] == bandejas.IMPRESA else actual
                intentos.append(_impresion(registro, numero, b["impresora"], b["operador"], b["fecha"], b["hora"],
                                           material, color, b["gramos"], b["tiempo"], resultado, bandeja=n))
        return intentos
    impresora = _texto(registro, 'Impresora_Num')
    if impresora:
        intentos.append(_impresion(
            registro, numero, impresora, _texto(registro, 'F3_Operador'),
            _texto(registro, 'F3_Fecha'), _texto(registro, 'F3_Hora'), material, color,
            _texto(registro, 'Uso_Material_g'), _texto(registro, 'Tiempo_Impresion_HHMM'),
            _resultado_actual(registro)))
    return intentos


def impresiones(registros):
    """Todas las impresiones, de la más reciente a la más antigua."""
    lista = [i for registro in registros for i in impresiones_de(registro)]
    lista.sort(key=lambda i: (i.inicio or datetime.min, i.boleta), reverse=True)
    return lista


def filtrar(lista, impresora=None, material=None, color=None, texto=''):
    """Filtra impresiones. `None` o '' en un filtro = no filtrar por ese dato.

    `texto` busca (sin distinguir mayúsculas) en boleta, carné, usuario,
    pieza, operador y motivo.
    """
    texto = str(texto or '').strip().lower()

    def coincide(i):
        if impresora and i.impresora != str(impresora):
            return False
        if material and i.material != material:
            return False
        if color and i.color != color:
            return False
        if texto:
            campos = (str(i.boleta), i.carne, i.usuario, i.pieza, i.operador, i.motivo)
            return any(texto in c.lower() for c in campos)
        return True

    return [i for i in lista if coincide(i)]


def valores(lista, atributo):
    """Valores distintos de un atributo (para llenar los filtros), ordenados."""
    distintos = {getattr(i, atributo) for i in lista if getattr(i, atributo)}
    if atributo == 'impresora':
        return sorted(distintos, key=lambda v: (not v.isdigit(), int(v) if v.isdigit() else 0, v))
    return sorted(distintos, key=str.lower)
