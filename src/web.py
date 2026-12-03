"""Punto de entrada del portal web de seguimiento para estudiantes (solo lectura).

Ejecuta:  python web.py            (opciones: python web.py --help)

Los estudiantes abren la dirección que se muestra al arrancar, escriben su
carné y ven el estado y el historial de sus impresiones. Solo necesita Python
(sin PySide6): puede correr en la Jetson o en cualquier equipo con acceso a la
base de datos.
"""

import sys

from boletas.web.servidor import ejecutar


def main():
    sys.exit(ejecutar())


if __name__ == "__main__":
    main()
