"""Configuración y constantes de la aplicación de boletas.

Centraliza en un único lugar todo lo que define el "qué" del dominio (fases,
columnas de la tabla, opciones de los desplegables, valores por defecto y
precio). Así, para cambiar una fase o una opción no hay que tocar la lógica ni
la interfaz: basta con editar este archivo.

Los valores marcados como "editables" (ver `ajustes.EDITABLES`) son solo los
valores **por defecto**: desde la ventana "⚙ Configuración" de la aplicación se
pueden cambiar y se guardan en `configuracion.json`, que se aplica encima de
este archivo al arrancar. Así se pueden ajustar sin recompilar el `.exe`.
Las consultas derivadas (opciones de uso, colores disponibles...) están en
`catalogo.py`.
"""

# --- Persistencia ---------------------------------------------------------
# Base de datos SQLite donde se guardan todas las boletas. Es una ruta relativa
# al directorio de trabajo desde donde se ejecuta la aplicación (puede ser una
# carpeta compartida para que varias PCs usen la misma).
DB_FILE = "control_impresiones.db"
# Excel de las versiones anteriores. Solo se lee una vez, para importar sus
# boletas cuando todavía no existe la base de datos; nunca se modifica.
EXCEL_FILE = "control_impresiones.xlsx"

# --- Servidor de boletas (Jetson) -------------------------------------------
# Dirección del servidor que guarda las boletas para todas las PCs (`servidor.py`
# corriendo en la Jetson), p. ej. "https://192.168.1.50:8765". Vacío = usar el
# archivo SQLite `DB_FILE` de esta PC. Las PCs del laboratorio usan la IP de la
# Jetson en la red local; por Tailscale se usa su IP 100.x.
SERVIDOR_URL = ""
# Clave compartida con el servidor (la misma que se le pasa con --clave).
# Vacío = el servidor no pide clave.
SERVIDOR_CLAVE = ""
# Huella SHA-256 del certificado HTTPS del servidor, confirmada por el operador la primera
# vez que se conectó (ver `conexion_segura.py`). La llena la aplicación, no se escribe a mano.
SERVIDOR_HUELLA = ""
# Segundos máximos que se espera una respuesta del servidor.
SERVIDOR_TIMEOUT_SEGUNDOS = 10
# Cada cuántos segundos la lista de boletas revisa si hay cambios (de esta u otra PC).
SEGUNDOS_ACTUALIZACION = 10
# Copia local para trabajar sin conexión (`respaldo_local.py`): se guarda cada vez que cambian los
# datos y, aunque no cambien, al menos cada tantos segundos (para que su hora esté al día).
SEGUNDOS_RESPALDO = 300
# Subcarpeta (junto a `configuracion.json`) donde se guardan esas copias.
CARPETA_RESPALDO = "respaldo"
# Segundos que se espera al servidor al arrancar o al revisar si volvió, si ya hay copia local.
SERVIDOR_TIMEOUT_REVISION = 5
# Primer número de las boletas creadas sin conexión. Es provisional y, a propósito, imposible de
# confundir con uno real: el definitivo lo asigna el servidor al sincronizar.
PRIMER_NUMERO_PROVISIONAL = 90001
# Puerto en el que escucha el servidor si no se indica otro.
SERVIDOR_PUERTO = 8765

# --- Active Directory (solo lectura) --------------------------------------
# Dominio de los correos institucionales: en el AD solo se guarda el usuario.
AD_DOMINIO_CORREO = "@estudiantec.cr"
# Tiempo máximo de espera de una búsqueda en el AD.
AD_TIMEOUT_SEGUNDOS = 8

# Datos del usuario (estudiante) que se autocompletan en la Recepción.
CAMPOS_DATOS_USUARIO = ['Nombre_Usuario', 'Cuenta', 'Carrera', 'Carné', 'Teléfono']

# Precio cobrado por cada gramo de material usado (en colones).
PRECIO_POR_GRAMO = 50

# Gramos de material que trae un rollo de filamento (para el orden de impresión).
GRAMOS_POR_ROLLO = 1000

# Filas de cada página de la hoja de firmas (PDF tamaño carta; con 30, unos 8 mm cada una).
# Siempre se generan páginas completas.
BOLETAS_POR_HOJA_FIRMAS = 30

# --- Portal web de seguimiento (estudiantes) -------------------------------
# Página donde cada estudiante consulta, con su carné, el estado y el historial
# de sus impresiones desde el teléfono o la computadora (ver `boletas/web/`).
# Solo lee la base de datos. Se arranca con `python web.py` (p. ej. en la
# Jetson); las opciones de la línea de comandos tienen prioridad sobre estas.
PORTAL_HOST = "0.0.0.0"          # 0.0.0.0 = aceptar conexiones de toda la red
# 8766: junto al 8765 de las boletas. En la Jetson, 5000, 8080 y 8090 ya los usan otros programas.
PORTAL_PUERTO = 8766
# Consultas permitidas por dirección IP y minuto (frena a quien pruebe carnés al azar).
PORTAL_CONSULTAS_POR_MINUTO = 20
# Cada cuánto la página abierta vuelve a pedir el estado (0 = no se actualiza sola).
PORTAL_SEGUNDOS_ACTUALIZACION = 60

# --- PrusaSlicer ------------------------------------------------------------
# Ruta de prusa-slicer-console.exe. Vacío = buscarlo en la instalación habitual.
PRUSASLICER_RUTA = ""
# Perfil exportado de PrusaSlicer (.ini) para slicear STL/OBJ. Los proyectos
# .3mf y los G-code no lo necesitan.
PRUSASLICER_PERFIL = ""
# Tiempo máximo que se espera a que PrusaSlicer termine de slicear.
PRUSASLICER_TIMEOUT_SEGUNDOS = 300
# Densidad (g/cm³) para estimar los gramos si el perfil no la trae (PLA ≈ 1.24).
DENSIDAD_FILAMENTO = 1.24

# --- Versión y actualizaciones ----------------------------------------------
# Versión de esta aplicación. Antes de compilar un .exe para publicarlo, súbala
# y cree en GitHub un release con la etiqueta "v" + VERSION_APP (p. ej. v1.1.0)
# con el .exe adjunto. No es editable desde la Configuración.
VERSION_APP = "1.6.3"
# Repositorio de GitHub ("dueño/nombre") donde se publican los releases.
GITHUB_REPO = "ChrisRC7/Boletas-Corte-Laser"
# Segundos máximos de espera al consultar o descargar una actualización.
ACTUALIZACION_TIMEOUT_SEGUNDOS = 30


# --- Fases del flujo de una boleta ----------------------------------------
# El orden de esta lista define el avance natural de una boleta. El índice de
# cada fase (0..5) se usa para validaciones y para los prefijos F1..F6 de sus
# columnas (`F{índice + 1}_Operador`, etc.).
FASES = [
    "1. Recepción",
    "2. Revisión y Preparación",
    "3. Impresión",
    "4. Despegado de Piezas",
    "5. Entrega de Piezas",
    "6. Cancelación",
]

# Nombres viejos de fases -> nombre actual. El repositorio los migra al cargar
# el Excel, porque `Fase Actual` guarda el nombre de la fase tal cual.
# La fase "6. Reimpresión" se eliminó: solo se abría con la Entrega completa,
# así que esas boletas pasan a la Entrega.
FASES_RENOMBRADAS = {
    "7. Cancelada": "6. Cancelación",
    "7. Cancelación": "6. Cancelación",
    "6. Reimpresión": "5. Entrega de Piezas",
}

# Columnas viejas -> nombre actual (al eliminar la Reimpresión, la Cancelación
# pasó de F7 a F6). Los datos de la antigua Reimpresión no se pierden: se
# conservan en columnas `Reimpresion_Antigua_*` al final del Excel.
COLUMNAS_RENOMBRADAS = {
    'F6_Operador': 'Reimpresion_Antigua_Operador',
    'F6_Fecha': 'Reimpresion_Antigua_Fecha',
    'F6_Hora': 'Reimpresion_Antigua_Hora',
    'F6_Observaciones': 'Reimpresion_Antigua_Observaciones',
    'F6_Uso_Material_g': 'Reimpresion_Antigua_Uso_Material_g',
    'F6_Tiempo_Impresion_HHMM': 'Reimpresion_Antigua_Tiempo_Impresion_HHMM',
    'F6_Precio': 'Reimpresion_Antigua_Precio',
    'F7_Operador': 'F6_Operador',
    'F7_Fecha': 'F6_Fecha',
    'F7_Hora': 'F6_Hora',
    'F7_Motivo_Cancelacion': 'F6_Motivo_Cancelacion',
}
# Si el Excel tiene esta columna, es del formato con 7 fases y hay que migrarlo.
COLUMNA_FORMATO_VIEJO = 'F7_Operador'

# Fases en las que aplica el ordenamiento por prioridad de impresión.
FASES_CON_PRIORIDAD = ["2. Revisión y Preparación", "3. Impresión"]

# Tipos de uso, en el orden en que se muestran. `prioridad`: menor número =
# más prioritario. `detalle`: habilita el campo "Indicar" (curso/evento).
USOS = [
    {"nombre": "1. Curso", "prioridad": 1, "detalle": True},
    {"nombre": "1. Evento de participación", "prioridad": 1, "detalle": True},
    {"nombre": "2. Asistencia", "prioridad": 2, "detalle": False},
    {"nombre": "3. Personal", "prioridad": 3, "detalle": False},
]
PRIORIDAD_POR_DEFECTO = 4


# --- Columnas de la tabla de boletas --------------------------------------
# Orden canónico de las columnas (en la base de datos y en el reporte).
COLUMNAS = [
    'ID Boleta', 'Fase Actual',
    # Fase 1
    'F1_Operador', 'F1_Fecha', 'F1_Hora', 'Nombre_Usuario', 'Cuenta', 'Carrera', 'Carné', 'Teléfono',
    'Uso', 'Uso_Detalle', 'Nombre_Pieza', 'Observaciones_Usuario', 'Cantidad_Copias',
    'Material', 'Material_Otro_Detalle', 'Color_Filamento', 'Resolucion', 'Relleno', 'Autoriza_Recoger',
    'Autoriza_Identificacion',
    # Fase 2
    'F2_Operador', 'F2_Fecha', 'F2_Hora', 'Uso_Material_g', 'Tiempo_Impresion_HHMM', 'Precio',
    'Tipo_Impresora', 'Bandejas',
    # Fase 3
    'F3_Operador', 'F3_Fecha', 'F3_Hora', 'Confirmacion_Usuario', 'Impresora_Num', 'F3_Envio_Correo',
    'Fallo_Lista', 'F3_Notas', 'Reimpresiones',
    # Fase 4 (Despegado)
    'F4_Operador', 'F4_Fecha', 'F4_Hora', 'Observaciones_Despegado', 'F4_Imprimio_Correctamente',
    'F4_Piezas_Verificadas', 'F4_Envio_Correo',
    # Fase 5 (Entrega)
    'F5_Operador', 'F5_Fecha', 'F5_Hora', 'Verificacion_Cobro', 'Recibido_Conforme',
    # Fase 6 (Cancelación)
    'F6_Operador', 'F6_Fecha', 'F6_Hora', 'F6_Motivo_Cancelacion',
]

# Campos por los que se puede buscar desde la ventana principal.
CAMPOS_BUSQUEDA = ["ID Boleta", "Carné", "Operador", "Cuenta", "Autorizado"]

# Columnas de operador de cada fase (para búsquedas por "Operador").
COLUMNAS_OPERADOR = [f'F{n}_Operador' for n in range(1, len(FASES) + 1)]
# Columnas de la persona autorizada a recoger (para búsquedas por "Autorizado"). Las boletas
# anteriores tienen el nombre y la identificación juntos en la primera.
COLUMNAS_AUTORIZADO = ['Autoriza_Recoger', 'Autoriza_Identificacion']


# --- Etiquetas legibles de los campos (para mensajes de validación) -------
FIELD_NAMES = {
    'F1_Operador': 'Operador (Recepción)', 'Nombre_Usuario': 'Nombre del Usuario', 'Carné': 'Carné', 'Cuenta': 'Cuenta',
    'Uso': 'Uso', 'Nombre_Pieza': 'Nombre de la Pieza', 'Material': 'Material',
    'F1_Fecha': 'Fecha (Recepción)', 'F1_Hora': 'Hora (Recepción)',
    'Teléfono': 'Teléfono', 'Cantidad_Copias': 'Cantidad de Copias',
    'Resolucion': 'Resolución', 'Relleno': 'Relleno', 'Color_Filamento': 'Color del Filamento',
    'Autoriza_Recoger': 'Autoriza a Recoger (nombre)',
    'Autoriza_Identificacion': 'Autoriza a Recoger (carné o cédula)',

    'F2_Operador': 'Operador (Revisión)', 'Uso_Material_g': 'Uso de Material (g)',
    'F2_Fecha': 'Fecha (Revisión)', 'F2_Hora': 'Hora (Revisión)',
    'Tiempo_Impresion_HHMM': 'Tiempo de Impresión', 'Tipo_Impresora': 'Tipo de Impresora',

    'F3_Operador': 'Operador (Impresión)', 'Impresora_Num': 'Número de Impresora',
    'F3_Fecha': 'Fecha (Impresión)', 'F3_Hora': 'Hora (Impresión)',
    'Reimpresiones': 'Reimpresiones',

    'F4_Operador': 'Operador (Despegado)',
    'F4_Fecha': 'Fecha (Despegado)', 'F4_Hora': 'Hora (Despegado)',

    'F5_Operador': 'Operador (Entrega)',
    'F5_Fecha': 'Fecha (Entrega)', 'F5_Hora': 'Hora (Entrega)',

    'F6_Operador': 'Operador (Cancelación)',
    'F6_Fecha': 'Fecha (Cancelación)', 'F6_Hora': 'Hora (Cancelación)',
    'F6_Motivo_Cancelacion': 'Motivo de Cancelación',
}

# Campos obligatorios por índice de fase (0 = Recepción, 1 = Revisión, ...).
# 'Tipo_Impresora' solo se exige si USAR_TIPO_IMPRESORA está activo (lo
# resuelve `catalogo.campos_obligatorios`).
REQUIRED_FIELDS = {
    0: ['F1_Operador', 'F1_Fecha', 'F1_Hora', 'Carné', 'Cuenta', 'Uso', 'Nombre_Pieza', 'Teléfono', 'Cantidad_Copias', 'Material', 'Color_Filamento', 'Resolucion', 'Relleno'],
    1: ['F2_Operador', 'F2_Fecha', 'F2_Hora', 'Uso_Material_g', 'Tiempo_Impresion_HHMM', 'Tipo_Impresora'],
    2: ['F3_Operador', 'F3_Fecha', 'F3_Hora', 'Impresora_Num'],
    3: ['F4_Operador', 'F4_Fecha', 'F4_Hora'],
    4: ['F5_Operador', 'F5_Fecha', 'F5_Hora'],
    5: ['F6_Operador', 'F6_Fecha', 'F6_Hora', 'F6_Motivo_Cancelacion'],
}


# --- Volver a imprimir (reimpresión) -------------------------------------
# Desde estas fases se puede devolver la pieza a la Impresión (escribiendo el
# motivo). El intento anterior se archiva en la columna `Reimpresiones` (JSON)
# y luego se vacían estos campos para registrar la impresión nueva. Los fallos,
# las notas y la confirmación del usuario se conservan.
FASE_REIMPRESION = "3. Impresión"
# Donde queda la boleta mientras espera volver a imprimirse: una fase completa, para
# que no aparezca en la Impresión sin que nada se esté imprimiendo.
FASE_TRAS_REIMPRESION = "2. Revisión y Preparación"
FASES_PUEDEN_REIMPRIMIR = ["4. Despegado de Piezas", "5. Entrega de Piezas"]
# Motivos que se ofrecen al reimprimir (editables). El estudiante los ve en el portal.
# `MOTIVO_OTRO` siempre se ofrece al final y pide escribir el motivo.
MOTIVOS_REIMPRESION = [
    "Se despegó de la cama", "Se quebró al despegarla", "Material o color equivocado",
    "Falla de la impresora", "Mala calidad de impresión",
]
MOTIVO_OTRO = "Otro"
CAMPOS_REINICIO_REIMPRESION = [
    'F3_Operador', 'F3_Fecha', 'F3_Hora', 'Impresora_Num', 'F3_Envio_Correo',
    'F4_Operador', 'F4_Fecha', 'F4_Hora', 'Observaciones_Despegado', 'F4_Imprimio_Correctamente',
    'F4_Piezas_Verificadas', 'F4_Envio_Correo',
    'F5_Operador', 'F5_Fecha', 'F5_Hora', 'Verificacion_Cobro', 'Recibido_Conforme',
]


# Fases a las que se puede pasar desde cualquier punto (sin completar las
# intermedias), siempre que la Recepción esté completa.
FASES_SIN_ORDEN = ["6. Cancelación"]


# --- Opciones de los desplegables del formulario --------------------------
MATERIAL_OPTIONS = ["PLA", "PETG", "ABS", "Flex (TPU)", "ASA", "Otro"]
MATERIAL_OTRO = "Otro"

RESOLUCION_OPTIONS = [0.28, 0.2, 0.15, 0.10, 0.07, 0.05]
RESOLUCION_DEFAULT = '0.2'

RELLENO_OPTIONS = [0, 5, 10, 15, 20, 25, 30, 40, 50, 60, 70, 80, 90, 100]
RELLENO_DEFAULT = '10'

# Colores de filamento por material: los de la lista del proveedor, con su
# nombre en inglés. `disponible` = False lo oculta de la lista (p. ej. cuando
# se acaba ese color). Un material sin colores (como "ASA" u "Otro") permite
# escribir el color a mano.
def _colores(*nombres):
    return [{"color": nombre, "disponible": True} for nombre in nombres]


# Los 19 colores normales del proveedor (PLA y ABS), en el orden de su lista.
_COLORES_NORMALES = (
    "White", "Skin", "Yellow", "Green", "Grass Green", "Fuchsia", "Purple",
    "Silver", "Grey", "Light Gold", "Cyan", "Blue", "Blue Grey", "Orange",
    "Pink", "Coffee", "Gold", "Black", "Red",
)

COLORES_POR_MATERIAL = {
    "PLA": _colores(*_COLORES_NORMALES,
                    "Transparent Yellow", "Transparent Blue", "Transparent Green", "Transparent Purple",
                    "Transparent Red", "Transparent Orange", "Transparent White",
                    "Fluorescent Yellow", "Fluorescent Blue", "Fluorescent Green", "Fluorescent Purple",
                    "Fluorescent Red", "Fluorescent Orange"),
    "PETG": _colores("Black", "White", "Blue", "Green", "Red", "Orange", "Silver", "Gray"),
    "ABS": _colores(*_COLORES_NORMALES),
    "Flex (TPU)": _colores("White", "Red", "Blue", "Green", "Black", "Orange", "Gray", "Yellow"),
}

# --- Impresoras -------------------------------------------------------------
# Tipos (modelos) de impresora. Si USAR_TIPO_IMPRESORA es False, en la Revisión
# no se pide el tipo y en la Impresión se puede usar cualquier impresora.
TIPOS_IMPRESORA = ["MK4S", "Core One Plus", "XL"]
USAR_TIPO_IMPRESORA = True
# Dimensiones de impresión de cada tipo: [ancho X, fondo Y, alto Z] en mm. Se muestran en
# la Revisión. Un tipo sin dimensiones no está en el diccionario.
DIMENSIONES_IMPRESORA = {
    "MK4S": [250, 210, 220],
    "Core One Plus": [250, 220, 270],
    "XL": [360, 360, 360],
}
# Valor de "Tipo de impresora" que significa que sirve cualquiera (ambas).
TIPO_IMPRESORA_CUALQUIERA = "Cualquiera"

# Impresoras del laboratorio. `activa` = False la saca de la lista (p. ej. en
# mantenimiento) sin perder su número.
IMPRESORAS = [
    {"numero": 1, "tipo": "MK4S", "activa": True},
    {"numero": 2, "tipo": "MK4S", "activa": True},
    {"numero": 3, "tipo": "MK4S", "activa": True},
    {"numero": 4, "tipo": "MK4S", "activa": True},
    {"numero": 5, "tipo": "MK4S", "activa": True},
    {"numero": 6, "tipo": "MK4S", "activa": True},
    {"numero": 7, "tipo": "Core One Plus", "activa": True},
]

# Cómo confirmó el usuario el inicio de la impresión (Fase 3).
CONFIRMACION_OPTIONS = ["Correo Institucional", "En persona (requiere firma)"]


# --- Formatos de fecha/hora ------------------------------------------------
FORMATO_FECHA = "%d/%m/%Y"
FORMATO_HORA = "%I:%M %p"
