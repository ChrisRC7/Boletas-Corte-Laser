"""Seguimiento de impresiones para el estudiante (sin interfaz).

Convierte las boletas de un carné en lo que ve el estudiante en el portal web
(`boletas/web/`): en qué paso va cada pieza, cuándo pasó por cada fase, el
material, el costo y las reimpresiones. Devuelve diccionarios y listas simples,
listos para enviarse como JSON; los textos ya van redactados aquí para que la
página solo tenga que mostrarlos.

Qué se muestra y qué no:
- Solo datos de la pieza y de su avance. No salen los operadores, el teléfono,
  la cuenta, las notas internas, las observaciones ni los fallos.
- Tampoco el nombre del estudiante: así, conocer un carné ajeno no basta para
  saber de quién es.

Cómo se interpreta cada fase (el operador y la fecha de una fase se llenan al
terminarla, salvo en la Impresión, donde marcan el **inicio** de la impresión):

    Recepción                   -> Recibida (sigue la revisión)
    Revisión sin operador       -> En revisión
    Revisión con operador       -> Revisada (costo calculado; sigue la impresión)
      con reimpresiones         -> En cola de impresión (espera volver a imprimirse)
    Impresión sin impresora     -> En cola de impresión
    Impresión con impresora     -> Imprimiendo (con fin estimado)
      con bandejas              -> En cola / Imprimiendo / Impresión terminada, según cómo vayan todas
    Despegado sin operador      -> Impresión terminada (se está despegando)
    Despegado con operador      -> Lista para retirar
    Entrega sin operador        -> Lista para retirar
    Entrega con operador        -> Entregada
    Cancelación                 -> Cancelada (con el motivo)
"""

import re
from datetime import timedelta

from . import bandejas, catalogo, config, reimpresion
from .directorio_ad import es_carne
from .fechas import hora_valida, leer_fecha_hora
from .services import PhaseDetector, minutos_desde_texto

# Posición de cada fase en `config.FASES` (los prefijos F1..F6 de sus columnas).
RECEPCION, REVISION, IMPRESION, DESPEGADO, ENTREGA = range(5)

# Estados que ve el estudiante (claves estables: la página les da color e icono).
RECIBIDA = "recibida"
EN_REVISION = "revision"
REVISADA = "revisada"
EN_COLA = "en_cola"
IMPRIMIENDO = "imprimiendo"
TERMINADA = "terminada"
PARA_RETIRAR = "para_retirar"
ENTREGADA = "entregada"
CANCELADA = "cancelada"

TITULOS = {
    RECIBIDA: "Recibida",
    EN_REVISION: "En revisión",
    REVISADA: "Revisada",
    EN_COLA: "En cola de impresión",
    IMPRIMIENDO: "Imprimiendo",
    TERMINADA: "Impresión terminada",
    PARA_RETIRAR: "Lista para retirar",
    ENTREGADA: "Entregada",
    CANCELADA: "Cancelada",
}

# Estado de cada paso de la línea de tiempo.
PASO_HECHO = "hecho"
PASO_ACTUAL = "actual"
PASO_PENDIENTE = "pendiente"

_MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]


# --- Carné -------------------------------------------------------------------
def normalizar_carne(texto):
    """'2021-012345 ' -> '2021012345' (se quitan espacios y guiones)."""
    return re.sub(r"[\s-]", "", str(texto or ""))


def carne_valido(texto):
    """True si el texto (ya normalizado) tiene forma de carné: solo dígitos, de 6 a 12."""
    return es_carne(texto)


# --- API pública -------------------------------------------------------------
def armar(registros):
    """Resumen y detalle de las boletas de un estudiante (listo para JSON).

    Las boletas listas para retirar van primero, luego las que están en curso
    y al final las terminadas; dentro de cada grupo, de la más nueva a la más
    vieja.
    """
    boletas = [boleta(registro) for registro in registros]
    boletas.sort(key=lambda b: (0 if b["estado"] == PARA_RETIRAR else 1 if b["activa"] else 2, -b["id"]))
    conteo = {estado: sum(1 for b in boletas if b["estado"] == estado) for estado in TITULOS}
    return {
        "resumen": {
            "en_curso": sum(1 for b in boletas if b["activa"]) - conteo[PARA_RETIRAR],
            "para_retirar": conteo[PARA_RETIRAR],
            "entregadas": conteo[ENTREGADA],
            "canceladas": conteo[CANCELADA],
        },
        "boletas": boletas,
        "actualizar_cada": max(0, int(config.PORTAL_SEGUNDOS_ACTUALIZACION)),
    }


def boleta(registro):
    """Lo que ve el estudiante de una boleta (diccionario)."""
    fase = _fase(registro)
    estado, paso_actual = _estado(registro, fase)
    return {
        "id": int(registro.get('ID Boleta') or 0),
        "archivo": _texto(registro, 'Nombre_Pieza'),
        "estado": estado,
        "titulo": TITULOS[estado],
        "descripcion": _descripcion(registro, estado),
        "activa": estado not in (ENTREGADA, CANCELADA),
        "recibida": _cuando(registro, RECEPCION),
        "pasos": _pasos(registro, estado, paso_actual),
        "detalles": _detalles(registro, estado),
        "reimpresiones": _reimpresiones(registro),
        "motivo_cancelacion": _texto(registro, f'F{_indice_cancelacion() + 1}_Motivo_Cancelacion')
        if estado == CANCELADA else '',
    }


# --- Fase y estado -----------------------------------------------------------
def _texto(registro, clave):
    return str(registro.get(clave, '') or '').strip()


def _operador(registro, indice):
    return _texto(registro, f'F{indice + 1}_Operador')


def _indice_cancelacion():
    return config.FASES.index(config.FASES_SIN_ORDEN[0])


def _fase(registro):
    """Índice de la fase en la que está la boleta (la guardada; si no, la deducida)."""
    guardada = _texto(registro, 'Fase Actual')
    guardada = config.FASES_RENOMBRADAS.get(guardada, guardada)
    if guardada not in config.FASES:
        guardada = PhaseDetector.detectar_fase_actual(registro)
    return config.FASES.index(guardada)


def _cancelada(registro, fase):
    if config.FASES[fase] in config.FASES_SIN_ORDEN:
        return True
    return any(_operador(registro, config.FASES.index(f)) for f in config.FASES_SIN_ORDEN)


def _estado(registro, fase):
    """(estado, índice de la fase donde está ahora la pieza o None si ya terminó)."""
    if _cancelada(registro, fase):
        return CANCELADA, None
    registrada = bool(_operador(registro, fase))
    if fase == RECEPCION:
        return RECIBIDA, REVISION
    if fase == REVISION and registrada and reimpresion.leer(registro.get('Reimpresiones')):
        return EN_COLA, IMPRESION  # Ya se imprimió y espera volver a imprimirse.
    if fase == REVISION:
        return (REVISADA, IMPRESION) if registrada else (EN_REVISION, REVISION)
    lista = bandejas.de(registro)
    if fase == IMPRESION and lista:
        if bandejas.todas_impresas(lista):
            return TERMINADA, DESPEGADO
        return (EN_COLA if bandejas.resumen_impresion(lista) is None else IMPRIMIENDO), IMPRESION
    if fase == IMPRESION:
        return (IMPRIMIENDO if registrada and _texto(registro, 'Impresora_Num') else EN_COLA), IMPRESION
    if fase == DESPEGADO:
        return (PARA_RETIRAR, ENTREGA) if registrada else (TERMINADA, DESPEGADO)
    return (ENTREGADA, None) if registrada else (PARA_RETIRAR, ENTREGA)


def _descripcion(registro, estado):
    """Frase que explica el estado y lo que sigue."""
    if estado == RECIBIDA:
        return "Recibimos su solicitud. El siguiente paso es revisar el archivo y calcular el costo."
    if estado == EN_REVISION:
        return "Se está revisando el archivo para calcular el material, el tiempo y el costo."
    if estado == REVISADA:
        return ("Ya se calculó el costo y la pieza está en espera para imprimirse. Si le llegó el "
                "correo de autorización, respóndalo para poder continuar.")
    if estado == EN_COLA:
        if reimpresion.leer(registro.get('Reimpresiones')):
            return "La pieza se volverá a imprimir y está en la fila de impresión."
        return "La pieza está en la fila para imprimirse."
    if estado == IMPRIMIENDO and bandejas.de(registro):
        return _avance_bandejas(bandejas.de(registro))
    if estado == IMPRIMIENDO:
        return f"Se está imprimiendo en la impresora {_texto(registro, 'Impresora_Num')}."
    if estado == TERMINADA:
        return "La impresión terminó. Falta retirar la pieza de la impresora y revisarla."
    if estado == PARA_RETIRAR:
        return "Su pieza está lista. Puede pasar a retirarla al laboratorio."
    if estado == ENTREGADA:
        cuando = _cuando(registro, ENTREGA)
        return f"La pieza se entregó el {cuando}." if cuando else "La pieza ya se entregó."
    return "La solicitud se canceló."


def _avance_bandejas(lista):
    """'Se imprime en 3 partes (bandejas): 1 lista, 1 imprimiéndose (impresora 5) y 1 en espera.'"""
    listas = len(bandejas.con_estado(lista, bandejas.IMPRESA))
    en_curso = [b for _n, b in bandejas.con_estado(lista, bandejas.IMPRIMIENDO)]
    pendientes = len(bandejas.con_estado(lista, bandejas.PENDIENTE))
    partes = []
    if listas:
        partes.append(f"{listas} {'lista' if listas == 1 else 'listas'}")
    if en_curso:
        partes.append(f"{len(en_curso)} imprimiéndose ({_impresoras(en_curso)})")
    if pendientes:
        partes.append(f"{pendientes} en espera")
    texto = partes[0] if len(partes) == 1 else ", ".join(partes[:-1]) + " y " + partes[-1]
    total = len(lista)
    return f"Se imprime en {total} {'parte (bandeja)' if total == 1 else 'partes (bandejas)'}: {texto}."


def _impresoras(lista):
    """'impresora 5' o 'impresoras 3, 5' (sin repetir)."""
    numeros = list(dict.fromkeys(b["impresora"] for b in lista if b["impresora"]))
    return f"{'impresora' if len(numeros) == 1 else 'impresoras'} {', '.join(numeros)}"


# --- Línea de tiempo ---------------------------------------------------------
def _nombre_paso(fase):
    """'2. Revisión y Preparación' -> 'Revisión' (la primera palabra, sin el número)."""
    sin_numero = re.sub(r"^\d+\.\s*", "", fase)
    return sin_numero.split()[0] if sin_numero.split() else sin_numero


def _pasos(registro, estado, paso_actual):
    """Pasos de la línea de tiempo (todas las fases menos la Cancelación)."""
    pasos = []
    for indice, fase in enumerate(config.FASES):
        if fase in config.FASES_SIN_ORDEN:
            continue
        if estado == CANCELADA:
            situacion = PASO_HECHO if _operador(registro, indice) else PASO_PENDIENTE
        elif paso_actual is None or indice < paso_actual:
            situacion = PASO_HECHO
        elif indice == paso_actual:
            situacion = PASO_ACTUAL
        else:
            situacion = PASO_PENDIENTE
        cuando = _cuando(registro, indice) if situacion != PASO_PENDIENTE else ''
        pasos.append({"nombre": _nombre_paso(fase), "estado": situacion, "cuando": cuando})
    return pasos


# --- Formato -----------------------------------------------------------------
def _formato_fecha(fecha, hora):
    """'01/12/2026', '02:30 PM' -> '1 dic 2026, 02:30 PM'. El texto tal cual si no se entiende."""
    momento = leer_fecha_hora(fecha, hora)
    if momento is None:
        return " ".join(p for p in (str(fecha or '').strip(), str(hora or '').strip()) if p)
    texto = f"{momento.day} {_MESES[momento.month - 1]} {momento.year}"
    if hora_valida(hora):
        texto += f", {momento.strftime(config.FORMATO_HORA)}"
    return texto


def _cuando(registro, indice):
    """Fecha y hora registradas en la fase `indice` ('' si no tiene)."""
    numero = indice + 1
    return _formato_fecha(_texto(registro, f'F{numero}_Fecha'), _texto(registro, f'F{numero}_Hora'))


def _numero(texto):
    try:
        return float(str(texto or '').strip().replace(',', '.'))
    except ValueError:
        return None


def _cifra(valor):
    """12.0 -> '12'; 12.5 -> '12.5'; 1750 -> '1 750' (espacio duro como separador de miles)."""
    texto = f"{valor:,.0f}" if float(valor).is_integer() else f"{valor:,.2f}".rstrip('0').rstrip('.')
    return texto.replace(',', '\u00a0')


def _duracion(texto):
    """'2:30' -> '2 h 30 min'; '0:45' -> '45 min'. '' si no se entiende."""
    minutos = minutos_desde_texto(texto)
    if minutos is None:
        return ''
    horas, resto = divmod(minutos, 60)
    if not horas:
        return f"{resto} min"
    return f"{horas} h {resto} min" if resto else f"{horas} h"


def _sin_numero(texto):
    """'1. Curso' -> 'Curso'."""
    return re.sub(r"^\d+\.\s*", "", texto)


# --- Detalles y reimpresiones --------------------------------------------------
def _detalles(registro, estado):
    """Datos de la pieza como pares [etiqueta, valor] (solo los que tienen valor)."""
    material, color = catalogo.filamento_de(registro)
    filas = []

    uso = _sin_numero(_texto(registro, 'Uso'))
    if uso and _texto(registro, 'Uso_Detalle'):
        uso = f"{uso}: {_texto(registro, 'Uso_Detalle')}"
    filas.append(("Uso", uso))
    filas.append(("Copias", _texto(registro, 'Cantidad_Copias')))
    if material != catalogo.SIN_MATERIAL:
        filas.append(("Filamento", material if color == catalogo.SIN_COLOR else f"{material} {color.lower()}"))
    resolucion = _numero(_texto(registro, 'Resolucion'))
    filas.append(("Altura de capa", f"{_cifra(resolucion)} mm" if resolucion is not None else ''))
    relleno = _numero(_texto(registro, 'Relleno'))
    filas.append(("Relleno", f"{_cifra(relleno)} %" if relleno is not None else ''))

    gramos = _numero(_texto(registro, 'Uso_Material_g'))
    filas.append(("Material estimado", f"{_cifra(gramos)} g" if gramos else ''))
    filas.append(("Tiempo estimado", _duracion(_texto(registro, 'Tiempo_Impresion_HHMM'))))
    precio = _numero(_texto(registro, 'Precio'))
    filas.append(("Costo", f"₡{_cifra(precio)}" if precio else ''))

    if estado == IMPRIMIENDO:
        filas.append(("Fin estimado", _fin_estimado(registro)))
    lista = bandejas.de(registro)
    if lista:
        filas.append(("Bandejas", f"{len(bandejas.con_estado(lista, bandejas.IMPRESA))} de {len(lista)} impresas"))
        numeros = list(dict.fromkeys(b["impresora"] for b in lista if b["impresora"]))
        filas.append(("Impresoras", ", ".join(f"N.º {numero}" for numero in numeros)
                      if estado != CANCELADA else ''))
    elif estado != CANCELADA:
        impresora = _texto(registro, 'Impresora_Num')
        if impresora:
            tipo = catalogo.tipo_de_impresora(impresora)
            filas.append(("Impresora", f"N.º {impresora} ({tipo})" if tipo else f"N.º {impresora}"))
    return [[etiqueta, valor] for etiqueta, valor in filas if valor]


def _fin_estimado(registro):
    """Inicio de la impresión + tiempo estimado ('' si falta alguno de los dos)."""
    lista = bandejas.de(registro)
    if lista:
        # Solo se sabe cuándo termina todo si ya no quedan bandejas en espera.
        if bandejas.con_estado(lista, bandejas.PENDIENTE):
            return ''
        fines = [_fin_de(b["fecha"], b["hora"], b["tiempo"])
                 for _n, b in bandejas.con_estado(lista, bandejas.IMPRIMIENDO)]
        fin = max(fines) if fines and None not in fines else None
    else:
        fin = _fin_de(_texto(registro, 'F3_Fecha'), _texto(registro, 'F3_Hora'),
                      _texto(registro, 'Tiempo_Impresion_HHMM'))
    if fin is None:
        return ''
    return _formato_fecha(fin.strftime(config.FORMATO_FECHA), fin.strftime(config.FORMATO_HORA))


def _fin_de(fecha, hora, tiempo):
    """Inicio + duración (None si falta alguno de los dos)."""
    inicio, minutos = leer_fecha_hora(fecha, hora), minutos_desde_texto(tiempo)
    if inicio is None or not minutos or not hora_valida(hora):
        return None
    return inicio + timedelta(minutes=minutos)


def _reimpresiones(registro):
    """Veces que la pieza volvió a la impresión: cuándo, en qué impresora estaba y por qué."""
    lista = []
    for entrada in reimpresion.leer(registro.get('Reimpresiones')):
        lista.append({
            "cuando": _formato_fecha(entrada.get('fecha', ''), entrada.get('hora', '')),
            "impresora": str(entrada.get('impresora', '') or '').strip(),
            "motivo": (f"Bandeja {entrada['bandeja']}: " if entrada.get('bandeja') else '')
            + str(entrada.get('motivo', '') or '').strip(),
        })
    return lista
