"""Botón "Desde PrusaSlicer…": llena datos de la boleta a partir del slicer.

El botón está en la Recepción y llena, con un solo archivo (normalmente el
G-code):
- **parámetros** (`parametros=True`): material, resolución (altura de capa) y
  relleno de la Recepción, y el tipo de impresora de la Revisión.
- **gramos y tiempo** (`gramos_key`, `tiempo_key`): los de la Revisión (las
  variables del formulario son compartidas, así que se llenan aunque esa fase
  todavía esté bloqueada; el precio se recalcula solo). La capa y el relleno se ajustan a la opción más
  cercana de la boleta; un filamento que no está en la lista va a "Otro".

Abre un selector de archivo, llama a `prusaslicer.leer_trabajo` en segundo
plano (slicear un modelo puede tardar) y escribe el resultado en las variables
del formulario. Si cambia algo que ya estaba lleno o tuvo que aproximar un
valor, lo avisa. La lectura está en `boletas/prusaslicer.py` y la conversión a
opciones en `boletas/catalogo.py`.
"""

import os

import shiboken6

from .. import catalogo, config, prusaslicer
from . import dialogos
from .componentes import texto

TEXTO_BOTON = "Desde PrusaSlicer…"

_TIPOS_ARCHIVO = [
    ("Archivos de PrusaSlicer", " ".join(f"*{e}" for e in prusaslicer.EXTENSIONES)),
    ("G-code", "*.gcode *.bgcode"),
    ("Proyecto 3MF", "*.3mf"),
    ("Modelo STL/OBJ", "*.stl *.obj"),
]


def fila_prusaslicer(section, gramos_key=None, tiempo_key=None, parametros=False):
    """Fila con el botón y una ayuda que dice qué se va a llenar."""
    que = []
    if parametros:
        que.append("material, resolución y relleno")
    if gramos_key:
        que.append("gramos, tiempo e impresora\n(Revisión)" if parametros else "gramos y tiempo (Revisión)")
    row = section.new_row()
    section.label(row, 0, "PRUSASLICER", "Llena " + "\n+ ".join(que))
    celda = section.cell(row, 1, colspan=3)
    celda.poner(boton_prusaslicer(section, gramos_key, tiempo_key, parametros))
    celda.poner(texto("G-code (.gcode/.bgcode), proyecto .3mf o modelo .stl", "ayuda"))
    return row


def boton_prusaslicer(section, gramos_key=None, tiempo_key=None, parametros=False):
    """Crea (sin ubicar) el botón de importar desde PrusaSlicer."""
    boton = section.boton_fase(TEXTO_BOTON)

    def importar():
        ruta = dialogos.abrir_archivo(section.form, "G-code, proyecto 3MF o modelo de PrusaSlicer",
                                      _TIPOS_ARCHIVO)
        if not ruta:
            return
        boton.setEnabled(False)
        boton.setText("Leyendo…")

        def tarea():
            try:
                return prusaslicer.leer_trabajo(ruta)
            except prusaslicer.ErrorSlicer as error:
                return error

        section.form.en_segundo_plano(tarea, lambda resultado: terminar(ruta, resultado))

    def terminar(ruta, resultado):
        if shiboken6.isValid(boton):
            boton.setEnabled(True)
            boton.setText(TEXTO_BOTON)
        if isinstance(resultado, Exception) or resultado is None:
            dialogos.error(section.form, "PrusaSlicer", str(resultado or "No se pudo leer el archivo."))
            return

        nuevos, avisos = {}, []
        if gramos_key and tiempo_key:
            nuevos[gramos_key] = resultado.gramos_texto
            nuevos[tiempo_key] = resultado.tiempo_hhmm
            if resultado.gramos_estimados:
                avisos.append(f"El perfil no tiene densidad de filamento: los {resultado.gramos_texto} g "
                              "se estimaron con el volumen.")
        if parametros:
            parametros_nuevos, avisos_parametros = _parametros(resultado)
            nuevos.update(parametros_nuevos)
            avisos += avisos_parametros

        avisos = _aplicar(section.form, nuevos) + avisos
        if avisos:
            dialogos.info(section.form, "PrusaSlicer",
                          f"Datos tomados de «{os.path.basename(ruta)}».\n\n"
                          + "\n".join(f"• {a}" for a in avisos))

    boton.clicked.connect(lambda _marcado=False: importar())
    return boton


def _parametros(resultado):
    """Material, resolución, relleno y tipo de impresora del trabajo como opciones de la boleta, más avisos."""
    nuevos, avisos = {}, []

    material, detalle = catalogo.material_desde_slicer(resultado.filamento)
    if material:
        nuevos['Material'] = material
        nuevos['Material_Otro_Detalle'] = detalle
    elif resultado.filamento:
        avisos.append(f"El filamento «{resultado.filamento}» no corresponde a ningún material.")

    if config.USAR_TIPO_IMPRESORA and resultado.impresora:
        tipo = catalogo.tipo_desde_slicer(resultado.impresora)
        if tipo:
            nuevos['Tipo_Impresora'] = tipo
        else:
            avisos.append(f"La impresora «{resultado.impresora}» no corresponde a ningún tipo de la "
                          "Configuración: elíjalo en la Revisión.")

    for clave, valor, opciones, unidad in (
            ('Resolucion', resultado.capa, config.RESOLUCION_OPTIONS, " mm"),
            ('Relleno', resultado.relleno, config.RELLENO_OPTIONS, " %")):
        opcion = catalogo.opcion_cercana(opciones, valor)
        if not opcion:
            continue
        nuevos[clave] = opcion
        if float(opcion) != float(valor):
            avisos.append(f"{config.FIELD_NAMES.get(clave, clave)}: el archivo usa {valor:g}{unidad}; "
                          f"se marcó {opcion}{unidad}, la opción más cercana.")
    return nuevos, avisos


def _aplicar(form, nuevos):
    """Escribe los valores y avisa a las fases. Devuelve los cambios sobre valores ya llenos.

    No se avisa si el valor anterior era el predeterminado de una boleta nueva.
    """
    por_defecto = {'Resolucion': config.RESOLUCION_DEFAULT, 'Relleno': config.RELLENO_DEFAULT}
    cambios = []
    for clave, valor in nuevos.items():
        anterior = form.vars[clave].get().strip()
        if (anterior and anterior != valor and anterior != por_defecto.get(clave)
                and clave != 'Material_Otro_Detalle'):
            cambios.append(f"{config.FIELD_NAMES.get(clave, clave)}: {anterior} → {valor}")
        form.vars[clave].set(valor)
    for fase in form.phases:
        fase.on_valores_externos(set(nuevos))
    return cambios
