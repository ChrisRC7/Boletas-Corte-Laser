"""Descarga los planes de estudio públicos del TEC y regenera `src/boletas/cursos_tec.py`.

El Active Directory solo dice la carrera de cada estudiante, no los cursos. La
lista de cursos por carrera sale de https://www.tec.ac.cr/carreras (páginas
públicas, sin iniciar sesión). Ejecutarlo cuando cambien los planes:

    python herramientas/actualizar_cursos.py

No forma parte de la aplicación: solo reescribe el módulo de datos, que luego
se revisa con `git diff` y se publica con la siguiente versión. Solo usa la
biblioteca estándar.
"""

import datetime
import html
import os
import re
import sys
import urllib.request

SITIO = "https://www.tec.ac.cr"
DESTINO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src", "boletas", "cursos_tec.py")
# Si salen menos, la página cambió de formato: mejor no pisar la lista buena.
MINIMO_CARRERAS, MINIMO_CURSOS = 20, 500

_CURSO = re.compile(r'class="code">([^<]*)</span>\s*-\s*<span class="name">([^<]*)')
_ENLACE = re.compile(r"""<a[^>]*href=["'](/[^"'?#]+)["']""")


def descargar(ruta):
    peticion = urllib.request.Request(SITIO + ruta, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(peticion, timeout=60) as respuesta:
        return respuesta.read().decode("utf-8")


# --- Textos ---------------------------------------------------------------------------
def limpiar(texto):
    return re.sub(r"\s+", " ", html.unescape(texto)).strip()


def nombre_curso(texto):
    """'física general i' -> 'Física general I'."""
    texto = re.sub(r"\b(i|ii|iii|iv|v|vi)$", lambda m: m.group().upper(), limpiar(texto))
    return texto[:1].upper() + texto[1:]


def nombre_carrera(titulo):
    """Quita el grado y la sede: 'Bachillerato en Producción Industrial,  Limón' -> 'Producción Industrial'."""
    titulo = re.sub(r"^(Bachillerato|Licenciatura)\s+(en\s+)?", "", limpiar(titulo))
    return re.sub(r",\s*Limón$", "", titulo)


# --- Recorrido del sitio ---------------------------------------------------------------
def listar_carreras():
    """{ruta: título} de todas las páginas de la lista de carreras."""
    carreras, pagina = {}, 0
    while True:
        contenido = descargar(f"/carreras?page={pagina}")
        nuevas = {ruta: titulo for ruta, titulo in re.findall(r'<a href="(/[^"]+)"[^>]*hreflang="es">([^<]+)', contenido)
                  if limpiar(titulo) != "Ver más" and ruta not in carreras}
        if not nuevas:
            return carreras
        carreras.update(nuevas)
        pagina += 1


def cursos_de(ruta, comunes):
    """[(código, nombre)] de una carrera: los de su plan o, si tiene varios énfasis, los de todos."""
    contenido = descargar(ruta)
    planes = dict.fromkeys(re.findall(r"""href=["'](/[^"']+)["'][^>]*>\s*Plan de estudios""", contenido))
    cursos = []
    for plan in planes:
        pagina = descargar(plan)
        propios = _CURSO.findall(pagina)
        if not propios:
            # Página índice: cada énfasis (o modalidad) tiene su propio plan.
            for enlace in dict.fromkeys(_ENLACE.findall(pagina)):
                if enlace not in comunes and enlace != ruta and re.match(r"/(licenciatura|bachillerato)-", enlace):
                    propios += _CURSO.findall(descargar(enlace))
        cursos += propios
    return cursos


def main():
    comunes = set(_ENLACE.findall(descargar("/carreras")))
    cursos, carreras = {}, {}
    for ruta, titulo in listar_carreras().items():
        codigos = carreras.setdefault(nombre_carrera(titulo), {})
        for codigo, nombre in cursos_de(ruta, comunes):
            codigo = limpiar(codigo).replace("-", "")
            cursos.setdefault(codigo, nombre_curso(nombre))
            codigos[codigo] = None
        print(f"{len(codigos):4}  {nombre_carrera(titulo)}")
    vacias = [carrera for carrera, codigos in carreras.items() if not codigos]
    if vacias or len(carreras) < MINIMO_CARRERAS or len(cursos) < MINIMO_CURSOS:
        sys.exit(f"No se cambió nada: {len(carreras)} carreras, {len(cursos)} cursos, sin cursos: {vacias}")

    lineas = ['"""Cursos de cada carrera del TEC, según los planes de estudio públicos (solo datos).', "",
              "Generado por `herramientas/actualizar_cursos.py` a partir de",
              f"{SITIO}/carreras el {datetime.date.today():%d/%m/%Y}. No editar a mano.",
              "Las búsquedas sobre estos datos están en `cursos.py`.", '"""', "", "# Código -> nombre del curso.",
              "CURSOS = {"]
    lineas += [f"    {codigo!r}: {nombre!r}," for codigo, nombre in sorted(cursos.items())]
    lineas += ["}", "", "# Carrera -> códigos de sus cursos (los de todos sus énfasis).", "CARRERAS = {"]
    for carrera, codigos in sorted(carreras.items()):
        lineas.append(f"    {carrera!r}: (")
        orden = sorted(codigos)
        lineas += [f"        {' '.join(orden[i:i + 14]) + ' '!r}" for i in range(0, len(orden), 14)]
        lineas.append("    ).split(),")
    lineas.append("}")
    with open(DESTINO, "w", encoding="utf-8", newline="\n") as archivo:
        archivo.write("\n".join(lineas) + "\n")
    print(f"{len(carreras)} carreras y {len(cursos)} cursos en {os.path.normpath(DESTINO)}")


if __name__ == "__main__":
    main()
