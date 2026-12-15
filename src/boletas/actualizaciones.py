"""Actualizaciones de la aplicación desde los releases de GitHub (sin UI).

Nunca se busca nada por sí solo: la interfaz llama a estas funciones solo
cuando el operador pulsa «Buscar actualizaciones…» en la Configuración.

- `buscar()` consulta el último release publicado de `config.GITHUB_REPO`
  (los borradores y las pre-versiones no cuentan) y devuelve un `Release`.
- `es_mas_nueva(release)` lo compara con `config.VERSION_APP`.
- `descargar(release, ...)` baja el `.exe` adjunto junto al ejecutable actual
  (mismo disco, para poder moverlo) y comprueba su tamaño y su SHA-256 (si
  GitHub no lo indica, no se instala).
- `instalar(ruta_nueva)` cambia el ejecutable: Windows no deja sobrescribir un
  `.exe` en uso, pero sí renombrarlo, así que el actual pasa a `.old` y el
  nuevo ocupa su lugar. `relanzar()` abre la versión nueva y
  `limpiar_restos()` (al arrancar) borra el `.old` que quedó.

Solo funciona con la aplicación empaquetada (`.exe` de PyInstaller); desde el
código fuente `puede_instalarse()` es False y la UI ofrece la página del
release. Los errores se lanzan como `ErrorActualizacion` con un mensaje
legible.
"""

import hashlib
import json
import os
import re
import socket
import subprocess
import sys
from collections import namedtuple
from urllib import error as urlerror
from urllib import request

from . import config

_API = "https://api.github.com/repos/{repo}/releases/latest"
_USER_AGENT = "BoletasLAIMI-actualizador"
_BLOQUE = 64 * 1024

# Último release publicado. `url_exe`/`tamano`/`sha256` son del .exe adjunto
# (None si el release no trae ninguno).
Release = namedtuple("Release", "etiqueta nombre notas url_pagina url_exe tamano sha256")


class ErrorActualizacion(Exception):
    """Falla al buscar, descargar o instalar una actualización (mensaje legible)."""


class Cancelado(ErrorActualizacion):
    """El operador canceló la descarga."""


# --- Versiones ----------------------------------------------------------------
def numeros_version(texto):
    """'v1.2.10' -> (1, 2, 10). Ignora la 'v' y cualquier sufijo no numérico."""
    return tuple(int(n) for n in re.findall(r"\d+", str(texto or "").split("-")[0]))


def comparar(a, b):
    """-1, 0 o 1 según la versión `a` sea menor, igual o mayor que `b`."""
    na, nb = numeros_version(a), numeros_version(b)
    largo = max(len(na), len(nb))
    na, nb = na + (0,) * (largo - len(na)), nb + (0,) * (largo - len(nb))
    return (na > nb) - (na < nb)


def es_mas_nueva(release):
    return comparar(release.etiqueta, config.VERSION_APP) > 0


# --- Consulta -----------------------------------------------------------------
def _abrir(url, aceptar="application/vnd.github+json"):
    peticion = request.Request(url, headers={"User-Agent": _USER_AGENT, "Accept": aceptar})
    return request.urlopen(peticion, timeout=config.ACTUALIZACION_TIMEOUT_SEGUNDOS)


def buscar():
    """Último release de GitHub, o None si todavía no hay ninguno publicado."""
    url = _API.format(repo=config.GITHUB_REPO)
    try:
        with _abrir(url) as respuesta:
            datos = json.loads(respuesta.read().decode("utf-8"))
    except urlerror.HTTPError as error:
        if error.code == 404:
            return None  # Repositorio sin releases publicados.
        if error.code == 403:
            raise ErrorActualizacion("GitHub rechazó la consulta (posible límite de consultas por "
                                     "hora). Intente de nuevo más tarde.") from None
        raise ErrorActualizacion(f"GitHub respondió un error ({error.code}).") from None
    except (urlerror.URLError, socket.timeout, ConnectionError) as error:
        raise ErrorActualizacion("No se pudo conectar con GitHub para buscar actualizaciones: "
                                 f"{getattr(error, 'reason', error)}.\nRevise la conexión a Internet.") from None
    except ValueError:
        raise ErrorActualizacion("GitHub respondió algo que no se pudo leer.") from None

    exe = next((a for a in datos.get("assets") or []
                if str(a.get("name", "")).lower().endswith(".exe")), None)
    digest = str((exe or {}).get("digest") or "")
    return Release(
        etiqueta=str(datos.get("tag_name") or ""),
        nombre=str(datos.get("name") or datos.get("tag_name") or ""),
        notas=str(datos.get("body") or "").strip(),
        url_pagina=str(datos.get("html_url") or ""),
        url_exe=exe.get("browser_download_url") if exe else None,
        tamano=int(exe.get("size") or 0) if exe else 0,
        sha256=digest[len("sha256:"):].lower() if digest.startswith("sha256:") else None,
    )


# --- Instalación ----------------------------------------------------------------
def puede_instalarse():
    """True si corre como .exe empaquetado (desde el código fuente no se reemplaza nada)."""
    return bool(getattr(sys, "frozen", False))


def _ejecutable():
    return os.path.abspath(sys.executable)


def descargar(release, progreso=None, cancelado=None):
    """Baja el .exe del release junto al actual y devuelve su ruta.

    `progreso(bytes_leidos)` se llama durante la descarga; si `cancelado()`
    devuelve True, se detiene y lanza `Cancelado`.
    """
    if not release.url_exe:
        raise ErrorActualizacion("El release no trae un archivo .exe para descargar.")
    if not release.sha256:
        raise ErrorActualizacion("GitHub no indica el SHA-256 del archivo, así que no se puede comprobar que "
                                 "sea el original; no se instaló. Intente más tarde.")
    destino = _ejecutable() + ".nuevo"
    suma = hashlib.sha256()
    leidos = 0
    try:
        with _abrir(release.url_exe, "application/octet-stream") as respuesta, open(destino, "wb") as archivo:
            while True:
                if cancelado and cancelado():
                    raise Cancelado("Descarga cancelada.")
                bloque = respuesta.read(_BLOQUE)
                if not bloque:
                    break
                archivo.write(bloque)
                suma.update(bloque)
                leidos += len(bloque)
                if progreso:
                    progreso(leidos)
    except ErrorActualizacion:
        _borrar(destino)
        raise
    except PermissionError:
        _borrar(destino)
        raise ErrorActualizacion(f"No hay permiso para escribir en la carpeta de la aplicación "
                                 f"({os.path.dirname(destino)}).") from None
    except (urlerror.URLError, socket.timeout, ConnectionError, OSError) as error:
        _borrar(destino)
        raise ErrorActualizacion(f"No se pudo descargar la actualización: "
                                 f"{getattr(error, 'reason', error)}.") from None

    if release.tamano and leidos != release.tamano:
        _borrar(destino)
        raise ErrorActualizacion("La descarga quedó incompleta; intente de nuevo.")
    if suma.hexdigest() != release.sha256:
        _borrar(destino)
        raise ErrorActualizacion("El archivo descargado no coincide con el publicado (SHA-256); "
                                 "no se instaló.")
    return destino


def instalar(ruta_nueva):
    """Pone `ruta_nueva` en lugar del ejecutable actual (el actual queda como .old)."""
    actual = _ejecutable()
    viejo = actual + ".old"
    try:
        _borrar(viejo)
        os.replace(actual, viejo)
    except OSError as error:
        _borrar(ruta_nueva)
        raise ErrorActualizacion(f"No se pudo reemplazar la aplicación: {error}") from None
    try:
        os.replace(ruta_nueva, actual)
    except OSError as error:
        os.replace(viejo, actual)  # Deja todo como estaba.
        _borrar(ruta_nueva)
        raise ErrorActualizacion(f"No se pudo instalar la versión nueva: {error}") from None


def relanzar():
    """Abre el ejecutable (ya actualizado) en la misma carpeta de trabajo."""
    entorno = dict(os.environ)
    # Un .exe de PyInstaller abierto desde otro no debe heredar su carpeta temporal.
    entorno["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    subprocess.Popen([_ejecutable()], cwd=os.getcwd(), env=entorno, close_fds=True)


def limpiar_restos():
    """Al arrancar: borra el ejecutable anterior y descargas a medias que hayan quedado."""
    if puede_instalarse():
        for sufijo in (".old", ".nuevo"):
            _borrar(_ejecutable() + sufijo)


def _borrar(ruta):
    try:
        os.remove(ruta)
    except OSError:
        pass
