"""Configuración compartida entre todas las PCs, guardada en el servidor (sin UI).

Las opciones del laboratorio (precio, materiales, colores, impresoras, usos...)
deben ser las mismas en todas las PCs, así que con servidor se guardan en la
Jetson, junto a la base de datos. Lo propio de cada PC (dirección y clave del
servidor, rutas de archivos y de PrusaSlicer, tiempos de espera) sigue en el
`configuracion.json` de cada PC (ver `ajustes.py`).

Para cambiar la configuración compartida se pide una **contraseña de la
configuración**, distinta de la clave del servidor (esa la tiene guardada cada
PC y se envía sola, así que no protege nada aquí). En la Jetson solo se guarda
un hash con sal (PBKDF2-SHA256), nunca la contraseña. La primera vez, la PC
que guarde la configuración compartida define la contraseña; si se olvida, se
cambia en la Jetson con:

    python3 -m boletas.servidor --db <base de datos> --definir-contrasena-config

La misma contraseña protege el cierre del semestre
(`repository.BoletaRepository.cerrar_semestre`), también sin servidor: en ese
caso el hash queda junto a la base de datos de la PC.

Compatible con Python 3.6 (lo importa el servidor de la Jetson).
"""

import binascii
import hashlib
import hmac
import json
import os

# Ajustes de `config` que se comparten entre todas las PCs. El resto de
# `ajustes.EDITABLES` es propio de cada PC.
COMPARTIDOS = [
    'AD_DOMINIO_CORREO', 'PRECIO_POR_GRAMO', 'GRAMOS_POR_ROLLO', 'DENSIDAD_FILAMENTO',
    'USOS', 'PRIORIDAD_POR_DEFECTO',
    'MATERIAL_OPTIONS', 'COLORES_POR_MATERIAL',
    'RESOLUCION_OPTIONS', 'RESOLUCION_DEFAULT', 'RELLENO_OPTIONS', 'RELLENO_DEFAULT',
    'CONFIRMACION_OPTIONS', 'MOTIVOS_REIMPRESION',
    'USAR_TIPO_IMPRESORA', 'TIPOS_IMPRESORA', 'DIMENSIONES_IMPRESORA', 'IMPRESORAS',
]

# Archivos que se guardan en la carpeta de la base de datos del servidor.
ARCHIVO_VALORES = "configuracion_compartida.json"
ARCHIVO_CONTRASENA = "contrasena_configuracion"

LARGO_MINIMO_CONTRASENA = 4
_ITERACIONES = 120000
_ALGORITMO = "pbkdf2_sha256"


class ErrorConfiguracion(Exception):
    """No se pudo leer o cambiar la configuración compartida. El mensaje es apto para mostrarse."""


class ContrasenaIncorrecta(ErrorConfiguracion):
    """La contraseña de la configuración no coincide (o falta)."""


# --- Contraseña ----------------------------------------------------------------------
def hash_contrasena(contrasena, sal=None, iteraciones=_ITERACIONES):
    """Devuelve 'pbkdf2_sha256$iteraciones$sal$hash' (hexadecimal) para guardar."""
    sal = sal or os.urandom(16)
    resumen = hashlib.pbkdf2_hmac("sha256", contrasena.encode("utf-8"), sal, iteraciones)
    return "%s$%d$%s$%s" % (_ALGORITMO, iteraciones, binascii.hexlify(sal).decode("ascii"),
                            binascii.hexlify(resumen).decode("ascii"))


def contrasena_coincide(contrasena, guardado):
    """True si `contrasena` corresponde al hash `guardado`."""
    try:
        algoritmo, iteraciones, sal, resumen = guardado.strip().split("$")
        if algoritmo != _ALGORITMO:
            return False
        calculado = hash_contrasena(contrasena or "", binascii.unhexlify(sal), int(iteraciones))
    except (ValueError, TypeError, binascii.Error):
        return False
    return hmac.compare_digest(calculado.split("$")[3].encode("ascii"), resumen.encode("ascii"))


def revisar_contrasena_nueva(contrasena):
    """Lanza ErrorConfiguracion si la contraseña nueva no sirve."""
    if len(contrasena or "") < LARGO_MINIMO_CONTRASENA:
        raise ErrorConfiguracion("La contraseña de la configuración debe tener al menos %d caracteres."
                                 % LARGO_MINIMO_CONTRASENA)


# --- Almacén (en el servidor) ---------------------------------------------------------
class AlmacenConfiguracion:
    """Guarda la configuración compartida y el hash de su contraseña en `carpeta`."""

    def __init__(self, carpeta):
        self.ruta_valores = os.path.join(carpeta, ARCHIVO_VALORES)
        self.ruta_contrasena = os.path.join(carpeta, ARCHIVO_CONTRASENA)

    def leer(self):
        """Valores compartidos guardados ({} si todavía no se ha guardado ninguno)."""
        if not os.path.exists(self.ruta_valores):
            return {}
        try:
            with open(self.ruta_valores, encoding="utf-8") as archivo:
                valores = json.load(archivo)
        except (OSError, ValueError) as error:
            raise ErrorConfiguracion("No se pudo leer la configuración compartida: %s" % error)
        if not isinstance(valores, dict):
            return {}
        return {nombre: valor for nombre, valor in valores.items() if nombre in COMPARTIDOS}

    def tiene_contrasena(self):
        return bool(self._hash_guardado())

    def _hash_guardado(self):
        if not os.path.exists(self.ruta_contrasena):
            return ""
        with open(self.ruta_contrasena, encoding="utf-8") as archivo:
            return archivo.read().strip()

    def definir_contrasena(self, nueva):
        """Guarda la contraseña nueva sin comprobar la anterior (ver `comprobar_contrasena`)."""
        revisar_contrasena_nueva(nueva)
        self._escribir(self.ruta_contrasena, hash_contrasena(nueva) + "\n")

    def comprobar_contrasena(self, contrasena, contrasena_nueva=None):
        """Lanza `ContrasenaIncorrecta` si no se puede hacer un cambio protegido (no escribe nada).

        Si todavía no hay contraseña, hace falta `contrasena_nueva` para definirla.
        """
        guardado = self._hash_guardado()
        if guardado:
            if not contrasena_coincide(contrasena, guardado):
                raise ContrasenaIncorrecta("La contraseña de la configuración no es correcta.")
        elif not contrasena_nueva:
            raise ContrasenaIncorrecta("Todavía no hay contraseña de la configuración: defina una.")
        if contrasena_nueva:
            revisar_contrasena_nueva(contrasena_nueva)

    def guardar(self, valores, contrasena, contrasena_nueva=None):
        """Guarda `valores` (solo los compartidos) y/o cambia la contraseña.

        Si todavía no hay contraseña, `contrasena_nueva` es obligatoria y la
        define. Si ya hay, `contrasena` debe coincidir (si no, lanza
        `ContrasenaIncorrecta`). `valores` puede ser None para solo cambiar la
        contraseña. Devuelve los valores guardados.
        """
        self.comprobar_contrasena(contrasena, contrasena_nueva)
        actuales = self.leer()
        if valores is not None:
            if not isinstance(valores, dict):
                raise ErrorConfiguracion("La configuración enviada no tiene el formato esperado.")
            desconocidos = sorted(nombre for nombre in valores if nombre not in COMPARTIDOS)
            if desconocidos:
                raise ErrorConfiguracion("Estos ajustes no se comparten: %s." % ", ".join(desconocidos))
            actuales.update(valores)
            self._escribir(self.ruta_valores, json.dumps(actuales, ensure_ascii=False, indent=2))
        if contrasena_nueva:
            self.definir_contrasena(contrasena_nueva)
        return actuales

    @staticmethod
    def _escribir(ruta, contenido):
        """Escribe en un temporal y lo reemplaza (si falla, el archivo anterior queda intacto)."""
        temporal = ruta + ".tmp"
        try:
            with open(temporal, "w", encoding="utf-8") as archivo:
                archivo.write(contenido)
            os.replace(temporal, ruta)
        except OSError as error:
            raise ErrorConfiguracion("No se pudo guardar la configuración compartida: %s" % error)
        finally:
            if os.path.exists(temporal):
                os.remove(temporal)
