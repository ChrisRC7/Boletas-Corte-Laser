"""Botón "Desde PrusaSlicer…": llena datos de la boleta a partir del slicer.

El botón está en la Recepción y llena, con un solo archivo (normalmente el
G-code):
- **parámetros** (`parametros=True`): material, resolución (altura de capa) y
  relleno de la Recepción, y el tipo de impresora de la Revisión.
- **gramos y tiempo** (`gramos_key`, `tiempo_key`): los de la Revisión (las
  variables del formulario son compartidas, así que se llenan aunque esa fase
  todavía esté bloqueada; el precio se recalcula solo). La capa y el relleno se ajustan a la opción más
  cercana de la boleta; un filamento que no está en la lista va a "Otro".

Con **varios archivos** (las piezas no caben en una sola impresión) se crea una
bandeja por archivo (`boletas/bandejas.py`), y los gramos y el tiempo de la
Revisión son los totales. Si la boleta ya tenía bandejas, se agregan, aunque sea
un solo archivo; uno que ya estaba y no se ha impreso se actualiza.

Abre un selector de archivo, llama a `prusaslicer.leer_trabajo` en segundo
plano (slicear un modelo puede tardar) y escribe el resultado en las variables
del formulario. Si cambia algo que ya estaba lleno o tuvo que aproximar un
valor, lo avisa. La lectura está en `boletas/prusaslicer.py` y la conversión a
opciones en `boletas/catalogo.py`.
"""

import os

import shiboken6

from .. import bandejas, catalogo, config, prusaslicer
from . import componentes, dialogos, theme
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
    celda.poner(texto("G-code (.gcode/.bgcode), proyecto .3mf o modelo .stl.\n"
                      "¿No caben todas las piezas en una impresión? Elija todos los G-code a la vez.", "ayuda"))
    return row


def _leer(form, boton, rutas, al_terminar):
    """Lee los archivos en segundo plano y llama a `al_terminar(resultados)`; si uno falla, lo avisa."""
    titulo = boton.text()
    boton.setEnabled(False)
    boton.setText("Leyendo…")

    def tarea():
        resultados = []
        for ruta in rutas:
            try:
                resultados.append(prusaslicer.leer_trabajo(ruta))
            except prusaslicer.ErrorSlicer as error:
                nombre = f"«{os.path.basename(ruta)}»: " if len(rutas) > 1 else ""
                return prusaslicer.ErrorSlicer(f"{nombre}{error}")
        return resultados

    def terminar(resultado):
        if shiboken6.isValid(boton):
            boton.setEnabled(True)
            boton.setText(titulo)
        if isinstance(resultado, Exception) or resultado is None:
            dialogos.error(form, "PrusaSlicer", str(resultado or "No se pudo leer el archivo."))
        else:
            al_terminar(resultado)

    form.en_segundo_plano(tarea, terminar)


def boton_prusaslicer(section, gramos_key=None, tiempo_key=None, parametros=False):
    """Crea (sin ubicar) el botón de importar desde PrusaSlicer."""
    boton = section.boton_fase(TEXTO_BOTON)

    def importar():
        rutas = dialogos.abrir_archivos(section.form, "G-code, proyecto 3MF o modelo de PrusaSlicer (uno o varios)",
                                        _TIPOS_ARCHIVO)
        if not rutas:
            return
        _leer(section.form, boton, rutas, lambda resultados: terminar(rutas, resultados))

    def terminar(rutas, resultado):
        if len(rutas) > 1 or bandejas.leer(section.form.vars['Bandejas'].get()):
            importar_bandejas(section.form, rutas, resultado)
            return

        ruta, resultado = rutas[0], resultado[0]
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


def importar_bandejas(form, rutas, resultados):
    """Una bandeja por archivo. Los parámetros salen del primero y se avisa si los demás no coinciden."""
    anteriores = bandejas.leer(form.vars['Bandejas'].get())
    if not anteriores and form.vars['Impresora_Num'].get().strip():
        dialogos.aviso(form, "PrusaSlicer", "Esta boleta ya se puso a imprimir como una sola pieza.\n\nPara añadirle "
                       "otra impresión, use «Dividir en bandejas…» en la Revisión.")
        return
    avisos = []
    if not anteriores:
        nuevos, avisos = _parametros(resultados[0])
        avisos = _aplicar(form, nuevos) + avisos
    avisos += _diferencias(form, rutas, resultados)
    nuevas = [_bandeja(ruta, resultado) for ruta, resultado in zip(rutas, resultados)]
    lista, actualizadas = bandejas.agregar(anteriores, nuevas)
    form.vars['Bandejas'].set(bandejas.a_texto(lista))
    avisos = [f"Se actualizó la bandeja de «{archivo}», que ya estaba." for archivo in actualizadas] + avisos

    gramos, tiempo = bandejas.total_gramos(lista), bandejas.total_tiempo(lista)
    totales = f": {gramos} g y {tiempo} h en total" if gramos and tiempo else ""
    dialogos.info(form, "PrusaSlicer",
                  f"La boleta tiene {len(lista)} bandejas{totales}.\n"
                  "Puede cambiar el contenido de cada una en la Revisión."
                  + ("\n\n" + "\n".join(f"• {aviso}" for aviso in avisos) if avisos else ""))


def _bandeja(ruta, resultado):
    archivo = os.path.basename(ruta)
    return bandejas.nueva(contenido=os.path.splitext(archivo)[0], archivo=archivo,
                          gramos=resultado.gramos_texto, tiempo=resultado.tiempo_hhmm)


def boton_bandeja(section, indice):
    """Crea (sin ubicar) el botón que llena los gramos y el tiempo de la bandeja `indice` con su G-code."""
    form = section.form
    boton = componentes.boton("PrusaSlicer…")
    theme.marcar(boton, compacto=True)
    boton.setToolTip("Llenar el peso y el tiempo de esta bandeja con su G-code")

    def importar():
        ruta = dialogos.abrir_archivo(form, f"G-code de la bandeja {indice + 1}", _TIPOS_ARCHIVO)
        if ruta:
            cantidad = len(bandejas.leer(form.vars['Bandejas'].get()))
            _leer(form, boton, [ruta], lambda resultados: terminar(ruta, resultados[0], cantidad))

    def terminar(ruta, resultado, cantidad):
        lista = bandejas.leer(form.vars['Bandejas'].get())
        if len(lista) != cantidad:
            dialogos.aviso(form, "PrusaSlicer", "Las bandejas cambiaron mientras se leía el archivo. "
                                                "Vuelva a elegirlo en la bandeja que corresponde.")
            return
        leida = _bandeja(ruta, resultado)
        repetidas = [str(n) for n, b in enumerate(lista, 1) if n != indice + 1 and b["archivo"] == leida["archivo"]]
        # El contenido escrito por el operador se respeta.
        lista[indice] = dict(lista[indice], archivo=leida["archivo"], gramos=leida["gramos"], tiempo=leida["tiempo"],
                             contenido=lista[indice]["contenido"] or leida["contenido"])
        form.vars['Bandejas'].set(bandejas.a_texto(lista))
        section.fecha_si_vacia()
        avisos = _diferencias(form, [ruta], [resultado])
        if repetidas:
            avisos.insert(0, f"⚠ «{leida['archivo']}» también está en la bandeja {', '.join(repetidas)}: "
                             "revise que no se cobre dos veces.")
        if avisos:
            dialogos.info(form, "PrusaSlicer", "\n".join(f"• {aviso}" for aviso in avisos))

    boton.clicked.connect(lambda _marcado=False: importar())
    return boton


def _diferencias(form, rutas, resultados):
    """Avisos de los archivos cuyo material, resolución, relleno o impresora no son los de la boleta.

    También si los gramos de alguno son una estimación.
    """
    avisos, tipos = [], set()
    for ruta, resultado in zip(rutas, resultados):
        if resultado.gramos_estimados:
            avisos.append(f"«{os.path.basename(ruta)}»: el perfil no tiene densidad de filamento; los "
                          f"{resultado.gramos_texto} g se estimaron con el volumen.")
        propios, _avisos = _parametros(resultado)
        if propios.get('Tipo_Impresora'):
            tipos.add(propios['Tipo_Impresora'])
        if propios.get('Material') != config.MATERIAL_OTRO:
            propios.pop('Material_Otro_Detalle', None)
        distintos = []
        for clave, nombre in (('Material', "material"), ('Material_Otro_Detalle', "material"),
                              ('Resolucion', "resolución"), ('Relleno', "relleno")):
            actual = form.vars[clave].get().strip()
            if propios.get(clave) and actual and propios[clave] != actual:
                distintos.append(f"{nombre} {propios[clave]} (la boleta, {actual})")
        if distintos:
            avisos.append(f"⚠ «{os.path.basename(ruta)}» no coincide con la boleta: {', '.join(distintos)}. "
                          "Si es correcto, haga otra boleta para ese archivo.")
    tipo = form.vars['Tipo_Impresora']
    pedido = tipo.get().strip()
    if not config.USAR_TIPO_IMPRESORA or not tipos - {pedido} or pedido == config.TIPO_IMPRESORA_CUALQUIERA:
        pass
    elif not pedido and len(tipos) == 1:
        tipo.set(tipos.pop())
    else:
        tipo.set(config.TIPO_IMPRESORA_CUALQUIERA)
        avisos.append("Los archivos son para tipos de impresora distintos: se marcó «"
                      f"{config.TIPO_IMPRESORA_CUALQUIERA}». Al iniciar cada bandeja, elija la que le corresponde.")
    return avisos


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
