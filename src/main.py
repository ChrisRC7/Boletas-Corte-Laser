"""Punto de entrada de la aplicación de Control de Impresiones (Boletas Láser).

Ejecuta:  python main.py
Empaquetar:  python -m PyInstaller --onefile --windowed --noupx main.py
"""

import sys

from boletas.ui.main_window import ejecutar


def main():
    sys.exit(ejecutar())


if __name__ == "__main__":
    main()
