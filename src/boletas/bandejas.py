"""Bandejas de una boleta: piezas que no caben en una sola impresión (sin interfaz).

Cuando las piezas de una boleta comparten material, color, resolución y relleno
pero no caben juntas, se exportan varios G-code. Cada G-code es una **bandeja**:
una tanda en una impresora. Siguen siendo una sola boleta, con un solo cobro y
una sola entrega.

Se guardan como una lista JSON en la columna `Bandejas`. Lista vacía = boleta
normal, que funciona como siempre. Cada bandeja es un diccionario:

    {"contenido": "Base y tapa", "archivo": "base.gcode", "gramos": "120", "tiempo": "5:30",
     "estado": "pendiente" | "imprimiendo" | "impresa", "intentos": 0,
     "impresora": "3", "operador": "Ana", "fecha": "01/12/2026", "hora": "02:30 PM"}

- `gramos` es el peso de **todo** lo que trae el G-code, copias incluidas: por
  eso el precio es la suma de las bandejas y no se multiplica por las copias.
- `Uso_Material_g` y `Tiempo_Impresion_HHMM` de la boleta son los totales
  (vacíos mientras a alguna bandeja le falte el dato), así el reporte, los
  correos y los campos obligatorios funcionan igual que en las demás boletas.
- `F3_Operador/Fecha/Hora` son los de la primera bandeja que se inició e
  `Impresora_Num` la de la última (ver `resumen_impresion`).
- El número de una bandeja es su posición. No cambia después de iniciarla:
  solo se pueden quitar las que no tienen detrás otra ya iniciada.

Los módulos que preguntan "¿dónde se imprime esta boleta?" deben mirar las
bandejas antes que `Impresora_Num`.
"""

import json

from .fechas import leer_fecha_hora
from .services import PricingService, minutos_desde_texto

PENDIENTE = "pendiente"
IMPRIMIENDO = "imprimiendo"
IMPRESA = "impresa"

# Lo que se llena al iniciar una bandeja (y se vacía si hay que repetirla).
CAMPOS_INICIO = ("impresora", "operador", "fecha", "hora")


# --- Lectura y escritura ----------------------------------------------------
def leer(texto):
    """Lista de bandejas guardada en la columna `Bandejas` ([] si no tiene o no se entiende)."""
    try:
        lista = json.loads(str(texto or '').strip() or '[]')
    except ValueError:
        return []
    return [_completa(b) for b in lista if isinstance(b, dict)] if isinstance(lista, list) else []


def a_texto(lista):
    """Lista de bandejas -> texto para guardar ('' si está vacía)."""
    return json.dumps(lista, ensure_ascii=False) if lista else ''


def de(registro):
    """Bandejas de una boleta (diccionario columna -> valor)."""
    return leer(registro.get('Bandejas'))


def nueva(contenido='', gramos='', tiempo='', archivo=''):
    return _completa({"contenido": contenido, "archivo": archivo, "gramos": gramos, "tiempo": tiempo})


def _completa(bandeja):
    """Copia con todas las claves como texto y un estado conocido."""
    completa = {clave: str(bandeja.get(clave) or '').strip()
                for clave in ("contenido", "archivo", "gramos", "tiempo") + CAMPOS_INICIO}
    estado = bandeja.get("estado")
    completa["estado"] = estado if estado in (IMPRIMIENDO, IMPRESA) else PENDIENTE
    try:
        completa["intentos"] = int(bandeja.get("intentos") or 0)
    except (TypeError, ValueError):
        completa["intentos"] = 0
    return completa


# --- Totales ------------------------------------------------------------------
def gramos_de(bandeja):
    """Gramos como número, o None si faltan, no se entienden o son 0."""
    return PricingService.gramos(bandeja["gramos"]) or None


def minutos_de(bandeja):
    return minutos_desde_texto(bandeja["tiempo"]) or None


def total_gramos(lista):
    """Suma de los gramos como texto ('' si a alguna bandeja le faltan)."""
    gramos = [gramos_de(b) for b in lista]
    if not gramos or None in gramos:
        return ''
    return f"{sum(gramos):.2f}".rstrip('0').rstrip('.')


def total_tiempo(lista):
    """Suma de los tiempos como 'H:MM' ('' si a alguna bandeja le falta)."""
    minutos = [minutos_de(b) for b in lista]
    if not minutos or None in minutos:
        return ''
    return hhmm(sum(minutos))


def hhmm(minutos):
    return f"{minutos // 60}:{minutos % 60:02d}"


def datos_faltantes(lista):
    """['Bandeja 2: gramos', ...] de las bandejas sin gramos o sin tiempo."""
    faltan = []
    for n, bandeja in enumerate(lista, 1):
        partes = [nombre for nombre, valor in (("gramos", gramos_de(bandeja)), ("tiempo", minutos_de(bandeja)))
                  if valor is None]
        if partes:
            faltan.append(f"Bandeja {n}: {' y '.join(partes)}")
    return faltan


# --- Avance -------------------------------------------------------------------
def con_estado(lista, estado):
    """[(número, bandeja)] de las que están en `estado`."""
    return [(n, b) for n, b in enumerate(lista, 1) if b["estado"] == estado]


def todas_impresas(lista):
    return all(b["estado"] == IMPRESA for b in lista)


def texto_avance(lista):
    """'1 de 3 bandejas impresas'."""
    total = len(lista)
    return f"{len(con_estado(lista, IMPRESA))} de {total} bandeja{'s impresas' if total != 1 else ' impresa'}"


def etiqueta(numero, total):
    """'2 de 3'."""
    return f"{numero} de {total}"


def puede_quitar(lista, indice):
    """True si ni esa bandeja ni las siguientes se han puesto a imprimir (no cambia ningún número usado)."""
    return all(b["estado"] == PENDIENTE and not b["intentos"] for b in lista[indice:])


def resumen_impresion(lista):
    """Columnas de la Fase 3 que se deducen de las bandejas iniciadas (None si no hay ninguna)."""
    iniciadas = [b for b in lista if b["estado"] != PENDIENTE]
    if not iniciadas:
        return None
    con_hora = [(leer_fecha_hora(b["fecha"], b["hora"]), b) for b in iniciadas]
    con_hora = sorted((par for par in con_hora if par[0] is not None), key=lambda par: par[0])
    primera = con_hora[0][1] if con_hora else iniciadas[0]
    ultima = con_hora[-1][1] if con_hora else iniciadas[-1]
    return {'F3_Operador': primera["operador"], 'F3_Fecha': primera["fecha"], 'F3_Hora': primera["hora"],
            'Impresora_Num': ultima["impresora"]}


# --- Cambios (devuelven la lista nueva; no modifican la recibida) ---------------
def _cambiar(lista, indice, **valores):
    return [dict(b, **valores) if i == indice else b for i, b in enumerate(lista)]


def iniciar(lista, indice, impresora, operador, fecha, hora):
    """Pone la bandeja a imprimir, o corrige esos datos si ya se había iniciado."""
    estado = lista[indice]["estado"]
    return _cambiar(lista, indice, estado=IMPRIMIENDO if estado == PENDIENTE else estado,
                    impresora=str(impresora), operador=operador, fecha=fecha, hora=hora)


def marcar(lista, indice, estado):
    return _cambiar(lista, indice, estado=estado)


def reiniciar(lista, indice):
    """La deja pendiente para volver a imprimirla (el intento se archiva aparte, ver `reimpresion.py`)."""
    return _cambiar(lista, indice, estado=PENDIENTE, intentos=lista[indice]["intentos"] + 1,
                    **{clave: '' for clave in CAMPOS_INICIO})


def agregar(lista, nuevas):
    """Añade bandejas al final; una pendiente con el mismo archivo se actualiza en lugar de repetirse.

    Devuelve (lista, actualizadas): los nombres de archivo que ya estaban.
    """
    lista, actualizadas = list(lista), []
    for bandeja in nuevas:
        repetida = next((i for i, b in enumerate(lista) if b["estado"] == PENDIENTE and b["archivo"]
                         and b["archivo"] == bandeja["archivo"]), None)
        if repetida is None:
            lista.append(bandeja)
        else:
            lista = _cambiar(lista, repetida, gramos=bandeja["gramos"], tiempo=bandeja["tiempo"])
            actualizadas.append(bandeja["archivo"])
    return lista, actualizadas


def desde_boleta(registro, terminada=False):
    """Primera bandeja al dividir una boleta normal: conserva lo que ya tenía escrito.

    Con copias, los gramos de la boleta son los de una sola pieza y no los del
    G-code, así que los datos se dejan vacíos para que se escriban los de la bandeja.
    """
    def valor(clave):
        return str(registro.get(clave) or '').strip()

    bandeja = nueva()
    if PricingService.piezas(valor('Cantidad_Copias')) == 1:
        bandeja.update(gramos=valor('Uso_Material_g'), tiempo=valor('Tiempo_Impresion_HHMM'))
    if valor('Impresora_Num'):
        bandeja.update(estado=IMPRESA if terminada else IMPRIMIENDO, impresora=valor('Impresora_Num'),
                       operador=valor('F3_Operador'), fecha=valor('F3_Fecha'), hora=valor('F3_Hora'))
    return bandeja
