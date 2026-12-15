"""Dibuja la hoja de firmas en un PDF tamaño carta (Qt, sin dependencias nuevas).

Cada página lleva título, rango de boletas y la tabla de tres columnas
(`hoja_firmas.COLUMNAS`). No lleva número de página: las hojas se imprimen en
tandas y se confundirían; las ordena el rango. Las páginas van siempre completas y las filas se reparten todo el alto libre, para que quepan las firmas.
"""

from PySide6.QtCore import QMarginsF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPageLayout, QPageSize, QPainter, QPdfWriter, QPen

from .. import hoja_firmas
from . import theme

RESOLUCION = 300
# Medidas en milímetros. Los márgenes son los mínimos habituales de una impresora.
MARGEN_X, MARGEN_Y = 8, 7
ALTO_TITULO, ALTO_ENCABEZADO = 7.5, 6
ANCHO_NUMERO = 42


def generar(ruta, hojas, codigos):
    """Escribe el PDF con las páginas de `hoja_firmas.paginas` y sus `hoja_firmas.codigos`. Lanza OSError si no puede."""
    pdf = QPdfWriter(ruta)
    pdf.setResolution(RESOLUCION)
    pdf.setPageLayout(QPageLayout(QPageSize(QPageSize.Letter), QPageLayout.Portrait, QMarginsF(0, 0, 0, 0)))
    pdf.setTitle(f"Hoja de firmas: boletas {hojas[0][0]} a {hojas[-1][-1]}")
    pintor = QPainter()
    if not pintor.begin(pdf):
        raise OSError(f"no se pudo escribir '{ruta}'. Si ese PDF está abierto, ciérrelo y vuelva a intentarlo")
    try:
        for indice, boletas in enumerate(hojas):
            if indice:
                pdf.newPage()
            _dibujar_pagina(pintor, pdf, boletas, codigos)
    finally:
        pintor.end()


def _dibujar_pagina(pintor, pdf, boletas, codigos):
    mm = RESOLUCION / 25.4
    ancho, alto = pdf.width() / mm, pdf.height() / mm

    def zona(x, y, w, h):
        return QRectF(x * mm, y * mm, w * mm, h * mm)

    def escribir(rect, contenido, tamano, negrita=False, alineacion=Qt.AlignCenter):
        fuente = QFont(theme.FONT_FAMILY)
        fuente.setPointSizeF(tamano)
        fuente.setBold(negrita)
        pintor.setFont(fuente)
        pintor.drawText(rect, int(alineacion | Qt.AlignVCenter), contenido)

    izquierda, ancho_tabla = MARGEN_X, ancho - 2 * MARGEN_X
    ancho_firma = (ancho_tabla - ANCHO_NUMERO) / 2
    anchos = (ANCHO_NUMERO, ancho_firma, ancho_firma)
    tope = MARGEN_Y + ALTO_TITULO
    alto_fila = (alto - MARGEN_Y - tope - ALTO_ENCABEZADO) / len(boletas)

    pintor.setPen(QColor("black"))
    titulo = zona(izquierda, MARGEN_Y, ancho_tabla, ALTO_TITULO - 1.5)
    escribir(titulo, "LAIMI · Hoja de firmas", 13, True, Qt.AlignLeft)
    escribir(titulo, f"Boletas {boletas[0]} a {boletas[-1]}", 11, True, Qt.AlignRight)

    pintor.fillRect(zona(izquierda, tope, ancho_tabla, ALTO_ENCABEZADO), QColor("#E3E7EC"))
    filas = [(hoja_firmas.COLUMNAS, tope, ALTO_ENCABEZADO, 10)]
    filas += [((codigos[boleta], "", ""), tope + ALTO_ENCABEZADO + i * alto_fila, alto_fila, 10.5)
              for i, boleta in enumerate(boletas)]
    pintor.setPen(QPen(QColor("black"), 0.2 * mm))
    for textos, y, alto_celda, tamano in filas:
        x = izquierda
        for contenido, ancho_celda in zip(textos, anchos):
            celda = zona(x, y, ancho_celda, alto_celda)
            pintor.drawRect(celda)
            if contenido:
                escribir(celda, contenido, tamano, True)
            x += ancho_celda
