"""Regresar una pieza a la Impresión (reimpresión), sin interfaz.

Cuando una pieza ya está en el Despegado o en la Entrega y hay que volver a
imprimirla (salió mal, se rompió, el usuario la rechazó...), la boleta vuelve a
la fase `config.FASE_REIMPRESION`. Para no perder lo que pasó:

- El intento anterior se **archiva** como una entrada de la lista JSON de la
  columna `Reimpresiones`: qué impresora se usó, quién y cuándo la puso, con
  qué filamento, gramos y tiempo, los datos del despegado/entrega, desde qué
  fase se regresó y el **motivo** (obligatorio), el operador, fecha y hora.
- Después se vacían `config.CAMPOS_REINICIO_REIMPRESION` para registrar la
  impresión nueva como cualquier otra.

Igual que los fallos, las reimpresiones solo se agregan: nunca se borran.
Este archivo alimenta también el historial de impresiones (`historial.py`).
"""

import json
from datetime import datetime

from . import catalogo, config


def leer(texto):
    """Lista de reimpresiones (diccionarios) guardada en la columna `Reimpresiones`."""
    texto = str(texto or '').strip()
    if not texto:
        return []
    try:
        lista = json.loads(texto)
    except json.JSONDecodeError:
        return [{"motivo": texto}]
    if not isinstance(lista, list):
        return [{"motivo": texto}]
    return [r if isinstance(r, dict) else {"motivo": str(r)} for r in lista]


def a_texto(lista):
    """Lista de reimpresiones -> texto para guardar ('' si está vacía)."""
    return json.dumps(lista, ensure_ascii=False) if lista else ''


def puede_reimprimir(fase):
    """True si desde `fase` (nombre) se puede regresar la pieza a la Impresión."""
    return fase in config.FASES_PUEDEN_REIMPRIMIR


def texto_motivo(opcion, detalle=''):
    """Motivo que se guarda: 'Se quebró al despegarla: la base' (opción + detalle).

    Con `config.MOTIVO_OTRO` es solo lo escrito ('' si falta, que no se acepta).
    """
    detalle = detalle.strip()
    if opcion == config.MOTIVO_OTRO:
        return detalle
    return f"{opcion}: {detalle}" if detalle else opcion


def nueva_entrada(datos, motivo, operador, fase_origen, ahora=None):
    """Arma la entrada que archiva el intento actual antes de reimprimir.

    `datos` son los valores actuales de la boleta (columna -> valor).
    """
    ahora = ahora or datetime.now()
    material, color = catalogo.filamento_de(datos)

    def valor(clave):
        return str(datos.get(clave, '') or '').strip()

    return {
        # La reimpresión
        "motivo": motivo.strip(),
        "operador": operador.strip(),
        "fecha": ahora.strftime(config.FORMATO_FECHA),
        "hora": ahora.strftime(config.FORMATO_HORA),
        "fase_origen": fase_origen,
        # El intento que se archiva
        "impresora": valor('Impresora_Num'),
        "operador_impresion": valor('F3_Operador'),
        "fecha_impresion": valor('F3_Fecha'),
        "hora_impresion": valor('F3_Hora'),
        "material": material,
        "color": color,
        "gramos": valor('Uso_Material_g'),
        "tiempo": valor('Tiempo_Impresion_HHMM'),
        "datos": {clave: valor(clave) for clave in config.CAMPOS_REINICIO_REIMPRESION},
    }


def valores_vacios():
    """Valores con los que quedan los campos del intento anterior (booleanos en False)."""
    booleanos = {'F3_Envio_Correo', 'F4_Imprimio_Correctamente', 'F4_Envio_Correo',
                 'Verificacion_Cobro', 'Recibido_Conforme'}
    return {clave: (False if clave in booleanos else '') for clave in config.CAMPOS_REINICIO_REIMPRESION}


def texto_entrada(entrada):
    """'12/11/2026 03:10 PM · Ana — desde Despegado · Impresora 3 — Se quebró al despegar'."""
    cuando = f"{entrada.get('fecha', '')} {entrada.get('hora', '')}".strip()
    partes = [p for p in (cuando, entrada.get('operador', '')) if p]
    detalle = []
    if entrada.get('fase_origen'):
        detalle.append(f"desde {entrada['fase_origen']}")
    if entrada.get('impresora'):
        detalle.append(f"impresora {entrada['impresora']}")
    encabezado = " · ".join(partes)
    if detalle:
        encabezado += f" ({', '.join(detalle)})"
    motivo = entrada.get('motivo', '')
    return f"{encabezado} — {motivo}" if encabezado else motivo
