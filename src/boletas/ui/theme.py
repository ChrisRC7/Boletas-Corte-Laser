"""Colores, fuentes y hoja de estilos (QSS) de la interfaz (imitan la boleta impresa del LAIMI).

Único lugar con la apariencia visual: para cambiar el color de una fase, la
fuente o el aspecto de los botones basta con editar este archivo.

Toda la aplicación usa UNA sola hoja de estilos (`setup()` la aplica a la
QApplication). Los widgets no llevan estilos propios: se marcan con
propiedades (`variante`, `color`, `chip`...) y la hoja de estilos decide cómo
se ven. Así se dibujan rápido y se ven iguales en todas las ventanas. Para
cambiar una propiedad después de mostrar el widget se usa `repintar()`.
"""

import atexit
import os
import shutil
import sys
import tempfile

from PySide6.QtCore import QLibraryInfo, QLocale, Qt, QTranslator
from PySide6.QtGui import QColor, QFont, QIcon, QPalette
from PySide6.QtWidgets import QApplication, QStyleFactory

# Color de la barra de cada fase, en el mismo orden que config.FASES.
# Las fases 1-5 copian los colores de la boleta en papel.
PHASE_COLORS = [
    "#3E73B9",  # 1. Recepción             (azul)
    "#3D9BDA",  # 2. Revisión y Preparación (celeste)
    "#76B041",  # 3. Impresión             (verde)
    "#2E9B7B",  # 4. Despegado de Piezas   (verde azulado)
    "#B73A3A",  # 5. Entrega de Piezas     (rojo)
    "#7A7A7A",  # 6. Cancelación           (gris)
]

BG = "#EEF1F5"         # Fondo de la ventana (la "mesa" bajo la hoja)
PAPER = "#FFFFFF"      # Fondo de las secciones (la hoja)
TEXT = "#1F2937"       # Texto principal
HINT = "#6B7280"       # Texto de ayuda (gris)
ACCENT_RED = "#C0392B" # Textos en rojo de la boleta
SEPARATOR = "#E1E5EB"  # Líneas entre filas
SUCCESS = "#2E9B47"    # Botón de guardar / añadir
DANGER = "#C0392B"     # Acciones delicadas (p. ej. regresar a Impresión)
NEUTRAL = "#6B7280"    # Filtro "Todos" y acentos grises
INK = "#1F3B63"        # Azul tinta: selección de la tabla y acción principal de un área
BORDER = "#C9D0DA"     # Borde de los campos y de los botones secundarios
FILA_ALTERNA = "#F5F7FA"  # Fondo de las filas pares de las tablas

FONT_FAMILY = "Segoe UI"
FONT_SIZE = 10  # Puntos (Qt ya escala según el zoom de Windows).

# Nombres de color que se pueden usar en la propiedad `color` de los widgets.
COLORES = {
    "exito": SUCCESS,
    "tinta": INK,
    "peligro": DANGER,
    "neutro": NEUTRAL,
    **{f"fase{i}": color for i, color in enumerate(PHASE_COLORS)},
}


def color_fase(index):
    """Nombre del color de la fase `index` para la propiedad `color` (p. ej. "fase2")."""
    return f"fase{index}"


# --- Utilidades de color --------------------------------------------------------
def _mix(hex_color, other, amount):
    hex_color, other = hex_color.lstrip("#"), other.lstrip("#")
    channels = (
        round(int(hex_color[i:i + 2], 16) * (1 - amount) + int(other[i:i + 2], 16) * amount)
        for i in (0, 2, 4)
    )
    return "#" + "".join(f"{c:02X}" for c in channels)


def darken(hex_color, amount=0.18):
    """Color más oscuro (para el estado 'hover' de los botones)."""
    return _mix(hex_color, "#000000", amount)


def lighten(hex_color, amount=0.85):
    """Color más claro (tinte de fondo para las filas de la tabla)."""
    return _mix(hex_color, "#FFFFFF", amount)


def qcolor(hex_color):
    return QColor(hex_color)


def font(size=FONT_SIZE, bold=False):
    """Fuente de la aplicación (tamaño en puntos)."""
    fuente = QFont(FONT_FAMILY, size)
    fuente.setBold(bold)
    return fuente


# --- Propiedades de estilo --------------------------------------------------------
def marcar(widget, **propiedades):
    """Pone propiedades de estilo (p. ej. variante="primario", color="tinta") y repinta."""
    for nombre, valor in propiedades.items():
        widget.setProperty(nombre, valor)
    # Un widget que todavía no se ha mostrado toma el estilo al mostrarse.
    if widget.testAttribute(Qt.WA_WState_Polished):
        repintar(widget)
    return widget


def repintar(widget):
    """Vuelve a aplicar la hoja de estilos tras cambiar una propiedad del widget."""
    estilo = widget.style()
    estilo.unpolish(widget)
    estilo.polish(widget)
    widget.update()


# --- Configuración de la aplicación ---------------------------------------------
def setup(app):
    """Estilo Fusion, paleta clara, fuente, traducción al español y hoja de estilos."""
    app.setStyle(QStyleFactory.create("Fusion"))
    app.setFont(font())

    paleta = QPalette()
    for rol, color in ((QPalette.Window, BG), (QPalette.Base, PAPER), (QPalette.AlternateBase, FILA_ALTERNA),
                       (QPalette.Text, TEXT), (QPalette.WindowText, TEXT), (QPalette.Button, PAPER),
                       (QPalette.ButtonText, TEXT), (QPalette.Highlight, INK),
                       (QPalette.HighlightedText, "#FFFFFF"), (QPalette.ToolTipBase, PAPER),
                       (QPalette.ToolTipText, TEXT), (QPalette.PlaceholderText, "#9CA3AF")):
        paleta.setColor(rol, QColor(color))
    paleta.setColor(QPalette.Disabled, QPalette.Text, QColor(HINT))
    paleta.setColor(QPalette.Disabled, QPalette.WindowText, QColor(HINT))
    paleta.setColor(QPalette.Disabled, QPalette.ButtonText, QColor("#9CA3AF"))
    app.setPalette(paleta)

    _traducir(app)
    app.setStyleSheet(hoja_estilos(_crear_iconos()))
    _poner_icono(app)


# --- Icono de la aplicación ------------------------------------------------------
# Icono de las ventanas y de la barra de tareas. El mismo archivo se le da a
# PyInstaller (`--icon`) para el icono del .exe y de los accesos directos, y se
# empaqueta dentro del .exe (`--add-data`) para poder cargarlo aquí.
ARCHIVO_ICONO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "recursos", "icono.ico")
# Identificador para que Windows agrupe la app en la barra de tareas con su
# propio icono (si no, al ejecutarla con python.exe muestra el de Python).
ID_APP_WINDOWS = "LAIMI.ControlImpresiones"


def _poner_icono(app):
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(ID_APP_WINDOWS)
        except (AttributeError, OSError):
            pass
    if os.path.exists(ARCHIVO_ICONO):
        app.setWindowIcon(QIcon(ARCHIVO_ICONO))


def _traducir(app):
    """Textos propios de Qt (menú de copiar/pegar, diálogos) en español, si están disponibles."""
    QLocale.setDefault(QLocale(QLocale.Spanish, QLocale.CostaRica))
    traductor = QTranslator(app)
    if traductor.load(QLocale(QLocale.Spanish), "qtbase", "_",
                      QLibraryInfo.path(QLibraryInfo.TranslationsPath)):
        app.installTranslator(traductor)


def _crear_iconos():
    """Escribe los iconos SVG de la hoja de estilos (marca y flecha) en una carpeta temporal.

    La hoja de estilos solo acepta archivos como imagen; así no hace falta
    empaquetar archivos aparte en el ejecutable.
    """
    carpeta = tempfile.mkdtemp(prefix="laimi_estilo_")
    atexit.register(shutil.rmtree, carpeta, ignore_errors=True)  # Se borra al cerrar la aplicación.
    iconos = {
        "marca": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16"><path d="M3.5 8.5l3 3 6-7" '
                 'fill="none" stroke="#FFFFFF" stroke-width="2.2" stroke-linecap="round" '
                 'stroke-linejoin="round"/></svg>',
        "flecha": f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 12 12"><path d="M2.5 4.5l3.5 3.5 '
                  f'3.5-3.5" fill="none" stroke="{HINT}" stroke-width="1.6" stroke-linecap="round" '
                  'stroke-linejoin="round"/></svg>',
        "flecha_blanca": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 12 12"><path d="M2.5 4.5l3.5 '
                         '3.5 3.5-3.5" fill="none" stroke="#FFFFFF" stroke-width="1.8" '
                         'stroke-linecap="round" stroke-linejoin="round"/></svg>',
    }
    rutas = {}
    for nombre, svg in iconos.items():
        ruta = os.path.join(carpeta, f"{nombre}.svg")
        with open(ruta, "w", encoding="utf-8") as archivo:
            archivo.write(svg)
        rutas[nombre] = ruta.replace("\\", "/")
    return rutas


# --- Hoja de estilos ------------------------------------------------------------------
# Jerarquía de botones: en cada zona hay UN botón primario (relleno de color);
# el resto son secundarios (fondo blanco con borde), para que se vea de
# inmediato qué hacer. Los "delicados" (deshacen trabajo) son rojos sin relleno.
#   theme.marcar(boton, variante="primario", color="exito")
def hoja_estilos(iconos):
    reglas = [f"""
QWidget {{ color: {TEXT}; }}
QToolTip {{ background: {PAPER}; color: {TEXT}; border: 1px solid {BORDER}; padding: 4px 6px; }}

/* --- Botones ------------------------------------------------------------------ */
QPushButton {{
    background: {PAPER}; color: {TEXT}; border: 1px solid {BORDER}; border-radius: 7px;
    padding: 6px 14px; min-height: 20px;
}}
QPushButton:hover {{ background: {lighten(INK, 0.92)}; border-color: {lighten(INK, 0.55)}; }}
QPushButton:pressed {{ background: {lighten(INK, 0.84)}; }}
QPushButton:disabled {{ color: #A0A7B1; background: #F7F8FA; border-color: {SEPARATOR}; }}
QPushButton:focus {{ outline: none; }}
QPushButton[variante="delicado"] {{ color: {DANGER}; border-color: {DANGER}; }}
QPushButton[variante="delicado"]:disabled {{ color: #A0A7B1; border-color: {SEPARATOR}; }}
QPushButton[variante="delicado"]:hover {{ background: {lighten(DANGER, 0.9)}; }}
QPushButton[variante="primario"] {{ font-weight: bold; }}
QPushButton[compacto="true"] {{ padding: 4px 6px; }}
QPushButton[seccion="true"] {{
    text-align: left; font-weight: bold; background: #F1F4F8; border-color: {SEPARATOR};
}}
QPushButton[seccion="true"]:hover {{ background: #E7EBF1; }}
QPushButton::menu-indicator {{ image: none; width: 0; }}

/* --- Campos ------------------------------------------------------------------- */
QLineEdit, QPlainTextEdit, QComboBox {{
    background: {PAPER}; border: 1px solid {BORDER}; border-radius: 6px; padding: 4px 8px;
    selection-background-color: {INK}; selection-color: white;
}}
QLineEdit, QComboBox {{ min-height: 20px; }}
QLineEdit:focus, QPlainTextEdit:focus, QComboBox:focus {{ border: 1px solid {INK}; }}
QLineEdit:disabled, QPlainTextEdit:disabled, QComboBox:disabled {{
    background: {BG}; color: {HINT}; border-color: {SEPARATOR};
}}
QLineEdit[readOnly="true"] {{ background: #F7F8FA; color: {TEXT}; }}
QComboBox::drop-down {{ border: none; width: 24px; }}
QComboBox::down-arrow {{ image: url({iconos["flecha"]}); width: 12px; height: 12px; }}
QComboBox QAbstractItemView, QListView#listaDesplegable {{
    background: {PAPER}; border: 1px solid {BORDER}; selection-background-color: {INK};
    selection-color: white; outline: none; padding: 4px;
}}
QComboBox[selector="true"] {{ color: white; font-weight: bold; border: none; padding: 5px 10px; }}
QComboBox[selector="true"]::down-arrow {{ image: url({iconos["flecha_blanca"]}); }}

/* --- Casillas y opciones ---------------------------------------------------- */
QRadioButton, QCheckBox {{ spacing: 7px; padding: 2px 0; background: transparent; }}
QRadioButton::indicator {{
    width: 12px; height: 12px; border-radius: 8px; border: 2px solid #9AA3AF; background: {PAPER};
}}
QRadioButton::indicator:hover, QCheckBox::indicator:hover {{ border-color: {INK}; }}
QCheckBox::indicator {{
    width: 14px; height: 14px; border-radius: 4px; border: 2px solid #9AA3AF; background: {PAPER};
}}
QRadioButton::indicator:checked {{ border: 4px solid {INK}; width: 8px; height: 8px; }}
QCheckBox::indicator:checked {{ image: url({iconos["marca"]}); background: {INK}; border-color: {INK}; }}
QRadioButton::indicator:disabled, QCheckBox::indicator:disabled {{ border-color: #D5DAE1; background: {BG}; }}
QRadioButton:disabled, QCheckBox:disabled {{ color: #A0A7B1; }}

/* --- Tablas y listas ------------------------------------------------------- */
QTableView {{
    background: {PAPER}; border: none; gridline-color: transparent; outline: none;
    alternate-background-color: {FILA_ALTERNA};
    selection-background-color: {INK}; selection-color: white;
}}
QTableView::item {{ padding: 0 8px; border: none; }}
QTableView::item:selected {{ background: {INK}; color: white; }}
QHeaderView::section {{
    background: #F1F4F8; color: {TEXT}; font-weight: bold; border: none;
    border-bottom: 1px solid {SEPARATOR}; padding: 7px 8px;
}}
QHeaderView::section:hover {{ background: #E7EBF1; }}
QTableCornerButton::section {{ background: #F1F4F8; border: none; }}
QListWidget {{
    background: {PAPER}; border: 1px solid {SEPARATOR}; border-radius: 6px; padding: 2px; outline: none;
}}
QListWidget::item {{ padding: 4px 6px; border-radius: 4px; }}
QListWidget::item:selected {{ background: {lighten(INK, 0.85)}; color: {TEXT}; }}

/* --- Barras de desplazamiento (finas, como en las apps modernas) ------------- */
QScrollBar:vertical {{ background: transparent; width: 12px; margin: 2px; }}
QScrollBar:horizontal {{ background: transparent; height: 12px; margin: 2px; }}
QScrollBar::handle {{ background: #C5CCD6; border-radius: 4px; }}
QScrollBar::handle:vertical {{ min-height: 32px; }}
QScrollBar::handle:horizontal {{ min-width: 32px; }}
QScrollBar::handle:hover {{ background: #9AA3AF; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: none; }}

/* --- Menús ------------------------------------------------------------------- */
QMenu {{ background: {PAPER}; border: 1px solid {BORDER}; border-radius: 8px; padding: 6px; }}
QMenu::item {{ padding: 7px 26px 7px 14px; border-radius: 5px; }}
QMenu::item:selected {{ background: {INK}; color: white; }}
QMenu::separator {{ height: 1px; background: {SEPARATOR}; margin: 5px 8px; }}

/* --- Pestañas ---------------------------------------------------------------- */
QTabWidget::pane {{ border: 1px solid {SEPARATOR}; background: {PAPER}; border-radius: 10px; top: -1px; }}
QTabBar::tab {{
    background: transparent; color: {HINT}; padding: 8px 18px; margin-right: 2px;
    border: none; border-bottom: 3px solid transparent; font-weight: bold;
}}
QTabBar::tab:hover {{ color: {TEXT}; }}
QTabBar::tab:selected {{ color: {TEXT}; }}

/* --- Zonas de las ventanas --------------------------------------------------- */
QFrame#banner {{ background: {PAPER}; border-bottom: 1px solid {SEPARATOR}; }}
QFrame#franjaConexion {{ background: {lighten(ACCENT_RED, 0.9)}; border-bottom: 1px solid {SEPARATOR}; }}
QFrame#franjaConexion QLabel {{ background: transparent; }}
QFrame#barra {{ background: {PAPER}; border-top: 1px solid {SEPARATOR}; }}
QFrame#barraControles {{ background: {PAPER}; border-bottom: 1px solid {SEPARATOR}; }}
QFrame[tarjeta="true"] {{ background: {PAPER}; border: 1px solid {SEPARATOR}; border-radius: 10px; }}
QFrame#separadorVertical {{ background: {SEPARATOR}; }}
QFrame#lineaFila {{ background: {SEPARATOR}; }}
QWidget#fondo, QScrollArea#areaFases {{ background: {BG}; border: none; }}
QWidget#pagina {{ background: {PAPER}; }}
QFrame#encabezadoVentana QLabel {{ color: white; background: transparent; }}

/* --- Textos ------------------------------------------------------------------ */
QLabel#logo {{ font-size: 17pt; font-weight: bold; }}
QLabel#tituloApp {{ font-size: 15pt; color: {TEXT}; }}
QLabel#tituloBoleta {{ font-size: 15pt; font-weight: bold; }}
QLabel#tituloVentana {{ font-size: 12pt; font-weight: bold; }}
QLabel#etiquetaCampo {{ font-weight: bold; }}
QLabel#ayuda {{ color: {HINT}; font-size: 8pt; }}
QLabel#nota {{ color: {HINT}; }}
QLabel#alerta {{ color: {ACCENT_RED}; }}
QLabel#listo {{ color: {SUCCESS}; font-weight: bold; }}
QLabel#destacado {{ color: {ACCENT_RED}; font-size: 11pt; font-weight: bold; }}
QLabel#avisoVacio {{ color: {HINT}; font-size: 11pt; background: transparent; }}
QCheckBox#alerta {{ color: {ACCENT_RED}; }}

/* --- Secciones de las fases -------------------------------------------------- */
QFrame#encabezadoFase {{ border-radius: 8px; }}
QFrame#encabezadoFase[abierta="true"] {{ border-bottom-left-radius: 0; border-bottom-right-radius: 0; }}
QFrame#encabezadoFase QLabel {{ color: white; background: transparent; }}
QFrame#encabezadoFase QLabel#tituloFase {{ font-size: 11pt; font-weight: bold; }}
QFrame#encabezadoFase QLabel#insignia {{
    background: rgba(255, 255, 255, 0.22); border-radius: 9px; padding: 2px 10px; font-weight: bold;
}}
QFrame#cuerpoFase {{
    background: {PAPER}; border-top: none;
    border-bottom-left-radius: 8px; border-bottom-right-radius: 8px;
}}
"""]

    # Reglas que dependen de un color con nombre (botones, pastillas, fases...).
    for nombre, c in COLORES.items():
        reglas.append(f"""
QPushButton[variante="primario"][color="{nombre}"] {{ background: {c}; color: white; border: 1px solid {c}; }}
QPushButton[variante="primario"][color="{nombre}"]:hover {{ background: {darken(c, 0.12)}; border-color: {darken(c, 0.12)}; }}
QPushButton[variante="primario"][color="{nombre}"]:pressed {{ background: {darken(c, 0.24)}; }}
QPushButton[variante="primario"][color="{nombre}"]:disabled {{
    background: {lighten(c, 0.65)}; border-color: {lighten(c, 0.65)}; color: {lighten(c, 0.92)};
}}
QPushButton[chip="true"][color="{nombre}"] {{
    background: {lighten(c, 0.86)}; border: 1px solid {lighten(c, 0.6)}; border-radius: 15px;
    padding: 4px 14px; color: {TEXT};
}}
QPushButton[chip="true"][color="{nombre}"]:hover {{ background: {lighten(c, 0.72)}; }}
QPushButton[chip="true"][color="{nombre}"][activo="true"] {{
    background: {c}; border-color: {c}; color: white; font-weight: bold;
}}
QComboBox[selector="true"][color="{nombre}"] {{ background: {c}; }}
QComboBox[selector="true"][color="{nombre}"]:hover {{ background: {darken(c, 0.1)}; }}
QRadioButton[color="{nombre}"]::indicator:checked {{ border: 4px solid {c}; width: 8px; height: 8px; }}
QCheckBox[color="{nombre}"]::indicator:checked {{ background: {c}; border-color: {c}; }}
QFrame#encabezadoVentana[color="{nombre}"] {{ background: {c}; }}
QTabWidget[color="{nombre}"] QTabBar::tab:selected {{ border-bottom-color: {c}; }}
QFrame#encabezadoFase[color="{nombre}"] {{ background: {c}; }}
QFrame#encabezadoFase[color="{nombre}"]:hover {{ background: {darken(c, 0.1)}; }}
QFrame#encabezadoFase[color="{nombre}"][bloqueada="true"] {{ background: {lighten(c, 0.5)}; }}
QFrame#cuerpoFase[color="{nombre}"] {{ border: 2px solid {c}; border-top: none; }}
QListWidget[color="{nombre}"]::item:selected {{ background: {lighten(c, 0.75)}; }}
""")
    return "".join(reglas)
